"""G9 — propietario: validación al publicar, moderación visible, cierre que propaga,
reclamos con teléfono válido / sin intakes duplicados / resolubles por el admin."""
import uuid

import pytest

pytestmark = [pytest.mark.require_db, pytest.mark.asyncio]

ADMIN = "g9-admin@example.com"
U1 = "g9-owner1@example.com"
U2 = "g9-owner2@example.com"
U3 = "g9-owner3@example.com"
URL = "/api/v1/listings-propios/"


@pytest.fixture(autouse=True)
def _admin_email(monkeypatch):
    import api.routers.admin as admin_mod
    monkeypatch.setattr(admin_mod, "ADMIN_EMAIL", ADMIN)
    monkeypatch.setenv("ADMIN_EMAIL", ADMIN)


def _h(uid):
    from api.routers.auth import _make_token
    return {"Authorization": f"Bearer {_make_token(uid)}"}


async def _setup():
    from api.db import get_pool
    pool = get_pool()
    await pool.execute("DELETE FROM listing_reclamo WHERE nombre_contacto LIKE 'G9 %'")
    await pool.execute("DELETE FROM intake WHERE owner_id IN (SELECT id FROM owner WHERE email LIKE 'g9-%')")
    await pool.execute("DELETE FROM listing_moderacion WHERE listing_id IN (SELECT id FROM listing WHERE owner_id IN (SELECT id FROM owner WHERE email LIKE 'g9-%'))")
    await pool.execute("DELETE FROM listing WHERE owner_id IN (SELECT id FROM owner WHERE email LIKE 'g9-%')")
    await pool.execute("DELETE FROM owner WHERE email LIKE 'g9-%'")
    await pool.execute("DELETE FROM usuarios WHERE email LIKE 'g9-%'")
    uids = {}
    for e in (ADMIN, U1, U2, U3):
        uids[e] = await pool.fetchval(
            "INSERT INTO usuarios (email, password_hash, email_verificado) VALUES ($1,'x',TRUE) RETURNING id", e)
    return pool, uids


async def _owner_verificado(pool, uid, email):
    oid = await pool.fetchval(
        "INSERT INTO owner (usuario_id, nombre, email, telefono, telefono_verificado) "
        "VALUES ($1,'G9',$2,'3001234567',TRUE) RETURNING id::text", uid, email)
    return oid


async def _listing(pool, owner_id, estado="en_revision", matricula=None, verificado=False):
    lid = str(uuid.uuid4())
    await pool.execute(
        "INSERT INTO listing (id, slug, owner_id, estado, verificado, geom, operacion, precio, moneda, tipo_inmueble, "
        "matricula_inmobiliaria, direccion_aprox, created_at, updated_at) VALUES "
        "($1,$2,$3::uuid,$4::listing_estado,$5,ST_SetSRID(ST_MakePoint(-75.57,6.2),4326),'venta',300000000,'COP',"
        "'apartamento',$6,'Calle 1 #2-3',NOW(),NOW())",
        lid, "g9-" + lid[:8], owner_id, estado, verificado, matricula)
    return lid


def _form(**over):
    base = {"tipo_operacion": "arriendo", "tipo_inmueble": "apartamento", "precio_cop": "1500000",
            "direccion": "Carrera 35 #10A-25", "lat": "6.2", "lon": "-75.57",
            "acepta_terminos": "true", "acepta_propietario": "true"}
    base.update(over)
    return {k: v for k, v in base.items() if v is not None}


async def test_publicar_valida_precio_coords_telefono_matricula_y_tope(client):
    pool, u = await _setup()
    oid = await _owner_verificado(pool, u[U1], U1)
    h = _h(u[U1])
    for over, frag in [
        ({"precio_cop": "1"}, "Precio"),
        ({"precio_cop": "1e18"}, "Precio"),
        ({"lat": "0", "lon": "0"}, "Valle de Aburrá"),
        ({"telefono": "abcdefg"}, "Teléfono"),
    ]:
        r = await client.post(URL, data=_form(**over), headers=h)
        assert r.status_code == 422 and frag in r.text, (over, r.status_code, r.text)
    fotos = [("fotos", (f"f{i}.jpg", b"\xff\xd8\xff" + b"0" * 50, "image/jpeg")) for i in range(21)]
    r = await client.post(URL, data=_form(), files=fotos, headers=h)
    assert r.status_code == 400 and "20" in r.text, r.text
    # barrio inexistente
    r = await client.post(URL, data=_form(barrio_id="99999999"), headers=h)
    assert r.status_code == 422, r.text
    # matrícula duplicada (normalizada) contra una publicación viva de OTRO dueño
    o2 = await _owner_verificado(pool, u[U2], U2)
    await _listing(pool, o2, matricula="001-ABC 123")
    decl = '{"en_propiedad_horizontal": false, "al_dia_predial": true, "tiene_hipoteca": false, "tiene_escritura": true, "servicios_al_dia": true}'
    r = await client.post(URL, data=_form(tipo_operacion="venta", matricula_inmobiliaria="001abc123", declaraciones=decl), headers=h)
    assert r.status_code == 409, r.text
    # tope de publicaciones vivas
    for _ in range(10):
        await _listing(pool, oid)
    r = await client.post(URL, data=_form(), headers=h)
    assert r.status_code == 429, r.text


async def test_moderacion_visible_y_cierre_propaga(client):
    from api.services.moderacion_service import rechazar
    from types import SimpleNamespace
    pool, u = await _setup()
    oid = await _owner_verificado(pool, u[U1], U1)
    h = _h(u[U1])
    lid = await _listing(pool, oid)
    await rechazar(SimpleNamespace(id=lid, estado="en_revision", published_at=None), ADMIN, "Fotos borrosas", pool)
    mine = {x["id"]: x for x in (await client.get(URL + "mis-listings", headers=h)).json()}[lid]
    assert mine["estado"] == "rechazado" and mine["motivo_rechazo"] == "Fotos borrosas"
    assert mine["verificacion_label"] == "No aprobada"
    # dueño baja un listing con intake vivo → intake descartado
    l2 = await _listing(pool, oid, estado="publicado", verificado=True)
    iid = str(uuid.uuid4())
    await pool.execute(
        "INSERT INTO intake (id, owner_id, listing_id, estado, operacion, tipo_inmueble, geom, zona_nivel, zona_codigo) "
        "VALUES ($1,$2::uuid,$3,'asignado','venta','apartamento',ST_SetSRID(ST_MakePoint(-75.57,6.2),4326),'barrio','1')",
        iid, oid, l2)
    r = await client.delete(URL + l2 + "?motivo=vendida", headers=h)
    assert r.status_code == 204
    assert await pool.fetchval("SELECT estado::text FROM intake WHERE id=$1::uuid", iid) == "descartado"
    assert await pool.fetchval("SELECT estado::text FROM listing WHERE id=$1", l2) == "cerrado"


async def test_reclamos_validos_sin_intakes_duplicados_y_admin_resuelve(client):
    pool, u = await _setup()
    row = await pool.fetchrow(
        "SELECT url FROM staging.stg_listings_unificado WHERE fuente <> 'propio' AND lat IS NOT NULL LIMIT 1")
    url = row["url"]
    lid = await pool.fetchval("SELECT ('x'||substr(md5($1),1,8))::bit(32)::int", url)
    await pool.execute("DELETE FROM listing_reclamo WHERE listing_url=$1", url)
    path = f"/api/v1/listings/{lid}/reclamar"
    body = {"nombre": "G9 Uno", "telefono": "abc", "matricula_declarada": "001-1"}
    assert (await client.post(path, json=body, headers=_h(u[U1]))).status_code == 422
    r1 = await client.post(path, json={**body, "telefono": "300 123 4567"}, headers=_h(u[U1]))
    assert r1.status_code == 201 and not r1.json().get("en_disputa"), r1.text
    r2 = await client.post(path, json={**body, "nombre": "G9 Dos", "telefono": "3109998888"}, headers=_h(u[U2]))
    assert r2.status_code == 201 and r2.json()["en_disputa"] is True, r2.text
    recs = await pool.fetch("SELECT usuario_id, intake_id FROM listing_reclamo WHERE listing_url=$1", url)
    assert sum(1 for r in recs if r["intake_id"]) == 1  # un solo lead para el realtor
    # admin: cola + resolver (aprueba al 2.º → rechaza al 1.º y enruta su lead)
    ha = _h(u[ADMIN])
    cola = (await client.get("/api/v1/admin/reclamos", headers=ha)).json()
    mios = [c for c in cola if c["listing_url"] == url]
    assert len(mios) == 2 and mios[0]["reclamantes"] == 2
    seg = next(c for c in mios if c["nombre_contacto"] == "G9 Dos")
    r = await client.post(f"/api/v1/admin/reclamos/{seg['id']}/resolver", json={"decision": "aprobado"}, headers=ha)
    assert r.status_code == 200, r.text
    estados = {x["nombre_contacto"]: x["estado"] for x in await pool.fetch(
        "SELECT nombre_contacto, estado FROM listing_reclamo WHERE listing_url=$1", url)}
    assert estados == {"G9 Uno": "rechazado", "G9 Dos": "aprobado"}
    # resolver otra vez → 409; rechazar sin nota → 422
    assert (await client.post(f"/api/v1/admin/reclamos/{seg['id']}/resolver", json={"decision": "aprobado"}, headers=ha)).status_code == 409
    assert (await client.post(f"/api/v1/admin/reclamos/{seg['id']}/resolver", json={"decision": "rechazado"}, headers=ha)).status_code == 422
