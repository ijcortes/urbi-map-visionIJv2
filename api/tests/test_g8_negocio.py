"""G8 — negocio local: validación (422 no 500), sin duplicados, puente lead→tienda,
negocio aprobado con pin y en el directorio, /track sin inflado."""
import pytest

from api.limiter import entity_flood_throttle, event_throttle, impression_throttle, view_throttle

pytestmark = [pytest.mark.require_db, pytest.mark.asyncio]

ADMIN = "g8-admin@example.com"
OWNER = "g8-owner@example.com"
LEAD = "g8-lead@example.com"
NOMBRE = "G8 Café Prueba"


@pytest.fixture(autouse=True)
def _admin_email(monkeypatch):
    import api.routers.admin as admin_mod
    monkeypatch.setattr(admin_mod, "ADMIN_EMAIL", ADMIN)
    monkeypatch.setenv("ADMIN_EMAIL", ADMIN)
    for t in (view_throttle, event_throttle, impression_throttle, entity_flood_throttle):
        t._hits.clear()


async def _setup():
    from api.db import get_pool
    pool = get_pool()
    await pool.execute("DELETE FROM public.throttle_hits")
    await pool.execute("DELETE FROM public.consentimiento_datos WHERE email = ANY($1)", [LEAD, OWNER])
    await pool.execute("DELETE FROM public.leads_negocio WHERE email = $1", LEAD)
    await pool.execute("DELETE FROM public.tiendas WHERE nombre LIKE 'G8 %'")
    await pool.execute("DELETE FROM public.usuarios WHERE email = ANY($1)", [ADMIN, OWNER])
    uids = {}
    for e in (ADMIN, OWNER):
        uids[e] = await pool.fetchval(
            "INSERT INTO usuarios (email, password_hash, email_verificado) VALUES ($1,'x',TRUE) RETURNING id", e)
    return pool, uids


def _h(uid):
    from api.routers.auth import _make_token
    return {"Authorization": f"Bearer {_make_token(uid)}"}


async def _barrio(pool):
    return await pool.fetchval("SELECT id FROM raw.barrios WHERE geometry IS NOT NULL ORDER BY id LIMIT 1")


async def test_aplicar_valida_y_distingue_negocios(client):
    pool, _ = await _setup()
    base = {"nombre_negocio": NOMBRE, "email": LEAD, "habeas_data": True}
    assert (await client.post("/api/v1/business/aplicar", json={**base, "barrio_id": 99999999})).status_code == 422
    assert (await client.post("/api/v1/business/aplicar", json={**base, "plan_tipo": "oro"})).status_code == 422
    assert (await client.post("/api/v1/business/aplicar", json={**base, "nombre_negocio": "<script>x</script>"})).status_code == 422
    a = await client.post("/api/v1/business/aplicar", json=base)
    assert a.status_code == 200
    # misma solicitud → mismo lead; otro negocio con el mismo correo → fila nueva
    assert (await client.post("/api/v1/business/aplicar", json=base)).json()["lead_id"] == a.json()["lead_id"]
    b = await client.post("/api/v1/business/aplicar", json={**base, "nombre_negocio": "G8 Otro Local", "plan_tipo": "hotspot"})
    assert b.json()["lead_id"] != a.json()["lead_id"]


async def test_mi_negocio_422_409_y_mis_negocios(client):
    pool, u = await _setup()
    h = _h(u[OWNER])
    barrio = await _barrio(pool)
    body = {"nombre": NOMBRE, "categoria": "cafes", "barrio_id": barrio}
    assert (await client.post("/api/v1/business/mi-negocio", json={**body, "categoria": "zzz"}, headers=h)).status_code == 422
    assert (await client.post("/api/v1/business/mi-negocio", json={**body, "barrio_id": 99999999}, headers=h)).status_code == 422
    r = await client.post("/api/v1/business/mi-negocio", json=body, headers=h)
    assert r.status_code == 201, r.text
    assert (await client.post("/api/v1/business/mi-negocio", json=body, headers=h)).status_code == 409
    lst = (await client.get("/api/v1/business/mis-negocios", headers=h)).json()
    assert [x["estado"] for x in lst] == ["pendiente"]


async def test_aprobar_geocodifica_y_entra_al_directorio(client):
    pool, u = await _setup()
    barrio = await _barrio(pool)
    r = await client.post("/api/v1/business/mi-negocio", json={"nombre": NOMBRE, "categoria": "cafes", "barrio_id": barrio},
                          headers=_h(u[OWNER]))
    tid = r.json()["id"]
    ap = await client.post(f"/api/v1/admin/tiendas/{tid}/aprobar", headers=_h(u[ADMIN]))
    assert ap.status_code == 200, ap.text
    row = await pool.fetchrow("SELECT lat, lon, activo FROM tiendas WHERE id=$1", tid)
    assert row["activo"] and row["lat"] is not None and row["lon"] is not None
    d = (await client.get("/api/v1/business/directorio", params={"barrio_id": barrio})).json()
    assert any(n["id"] == tid for n in d["negocios"])  # rating NULL ya no lo excluye


async def test_puente_lead_a_tienda(client):
    pool, u = await _setup()
    barrio = await _barrio(pool)
    lead = (await client.post("/api/v1/business/aplicar", json={
        "nombre_negocio": NOMBRE, "email": LEAD, "barrio_id": barrio, "habeas_data": True})).json()["lead_id"]
    # un usuario normal no puede
    assert (await client.post(f"/api/v1/admin/leads-negocio/{lead}/convertir", headers=_h(u[OWNER]))).status_code == 403
    assert (await client.post(f"/api/v1/admin/leads-negocio/{lead}/convertir", json={"categoria": "zzz"}, headers=_h(u[ADMIN]))).status_code == 422
    r = await client.post(f"/api/v1/admin/leads-negocio/{lead}/convertir", json={"categoria": "cafes"}, headers=_h(u[ADMIN]))
    assert r.status_code == 200, r.text
    tid = r.json()["tienda_id"]
    t = await pool.fetchrow("SELECT activo, lat, lon, plan FROM tiendas WHERE id=$1", tid)
    assert t["activo"] and t["lat"] is not None and t["plan"] == "free"
    assert await pool.fetchval("SELECT estado FROM leads_negocio WHERE id=$1", lead) == "convertido"
    assert (await client.post(f"/api/v1/admin/leads-negocio/{lead}/convertir", headers=_h(u[ADMIN]))).status_code == 409


async def test_impressions_sin_inflado(client):
    pool, _ = await _setup()
    ev = {"entity_type": "negocio", "entity_id": "987654"}
    r = await client.post("/api/v1/track/impressions", json={"session_id": "g8", "events": [ev] * 100})
    assert r.json()["n"] == 1  # 100 idénticas → 1
    r = await client.post("/api/v1/track/impressions", json={"session_id": "g8b", "events": [ev]})
    assert r.json()["n"] == 0  # misma IP+entidad dentro de 30 min
    bad = await client.post("/api/v1/track/impressions",
                            json={"session_id": "g8", "events": [{"entity_type": "negocio", "entity_id": "1<script>"}]})
    assert bad.status_code == 422


async def test_track_tope_global_por_entidad(client):
    await _setup()
    entity_flood_throttle._hits.clear()
    ok = 0
    for i in range(130):  # simula IPs distintas (limpia el throttle por IP): el tope es por entidad
        event_throttle._hits.clear()
        r = await client.post("/api/v1/track", headers={"X-Forwarded-For": f"10.0.0.{i}"},
                              json={"session_id": f"s{i}", "event_type": "negocio_wa_click",
                                    "entity_type": "negocio", "entity_id": "987655"})
        assert r.status_code == 200
    from api.db import get_pool
    n = await get_pool().fetchval("SELECT COUNT(*) FROM user_events WHERE entity_id='987655'")
    assert 100 <= n <= 120
    await get_pool().execute("DELETE FROM user_events WHERE entity_id IN ('987654','987655')")
