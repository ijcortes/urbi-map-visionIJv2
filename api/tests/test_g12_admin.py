"""G12 — operación del admin: bandeja, negocio, rechazo evento/tienda, zona cancelada con rastro, audit inmutable."""
import pytest

pytestmark = [pytest.mark.require_db, pytest.mark.asyncio]

ADMIN = "g12-admin@example.com"
UA = {"User-Agent": "Mozilla/5.0"}


@pytest.fixture(autouse=True)
def _admin_email(monkeypatch):
    import api.routers.admin as admin_mod
    monkeypatch.setattr(admin_mod, "ADMIN_EMAIL", ADMIN)
    monkeypatch.setenv("ADMIN_EMAIL", ADMIN)


async def _headers(email=ADMIN):
    from api.db import get_pool
    from api.routers.auth import _make_token
    pool = get_pool()
    uid = await pool.fetchval("SELECT id FROM usuarios WHERE email=$1", email)
    if not uid:
        uid = await pool.fetchval("INSERT INTO usuarios (email, password_hash, email_verificado) VALUES ($1,'x',TRUE) RETURNING id", email)
    return {**UA, "Authorization": f"Bearer {_make_token(uid)}"}


async def test_bandeja_cuenta_colas_y_exige_admin(client):
    h = await _headers()
    r = await client.get("/api/v1/admin/bandeja", headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    claves = {c["clave"] for c in d["colas"]}
    assert {"agentes_pendientes", "posts", "eventos", "tiendas", "pagos_huerfanos", "fallos_ghl", "leads_sin_agente"} <= claves
    assert all(c["error"] is None for c in d["colas"])
    assert d["total"] == sum(c["pendientes"] for c in d["colas"])
    otro = await _headers("g12-otro@example.com")
    assert (await client.get("/api/v1/admin/bandeja", headers=otro)).status_code == 403
    assert (await client.get("/api/v1/admin/negocio", headers=otro)).status_code == 403


async def test_rechazar_evento_y_tienda_sale_de_la_cola(client):
    from api.db import get_pool
    pool = get_pool()
    h = await _headers()
    uid = await pool.fetchval("SELECT id FROM usuarios WHERE email=$1", ADMIN)
    eid = await pool.fetchval("INSERT INTO eventos (titulo, fecha_inicio, activo, subido_por) VALUES ('G12 evento', now(), false, $1) RETURNING id", uid)
    tid = await pool.fetchval("INSERT INTO tiendas (nombre, activo, subido_por) VALUES ('G12 tienda', false, $1) RETURNING id", uid)
    try:
        assert any(e["id"] == eid for e in (await client.get("/api/v1/admin/eventos/pendientes", headers=h)).json())
        assert (await client.post(f"/api/v1/admin/eventos/{eid}/rechazar", headers=h, json={"motivo": "x"})).status_code == 422
        assert (await client.post(f"/api/v1/admin/eventos/{eid}/rechazar", headers=h, json={"motivo": "Sin fecha clara"})).status_code == 200
        assert (await client.post(f"/api/v1/admin/eventos/{eid}/rechazar", headers=h, json={"motivo": "Sin fecha clara"})).status_code == 404
        assert not any(e["id"] == eid for e in (await client.get("/api/v1/admin/eventos/pendientes", headers=h)).json())
        assert (await client.post(f"/api/v1/admin/eventos/{eid}/aprobar", headers=h)).status_code == 404   # rechazado no se aprueba
        assert (await client.post(f"/api/v1/admin/tiendas/{tid}/rechazar", headers=h, json={"motivo": "Datos incompletos"})).status_code == 200
        assert await pool.fetchval("SELECT motivo_rechazo FROM tiendas WHERE id=$1", tid) == "Datos incompletos"
        assert not any(t["id"] == tid for t in (await client.get("/api/v1/admin/tiendas/pendientes", headers=h)).json())
    finally:
        await pool.execute("DELETE FROM eventos WHERE id=$1", eid)
        await pool.execute("DELETE FROM tiendas WHERE id=$1", tid)


async def test_quitar_zona_cancela_con_rastro_y_negocio_refleja_mrr(client):
    from api.db import get_pool
    pool = get_pool()
    h = await _headers()
    ag = await pool.fetchval("SELECT id FROM agency LIMIT 1")
    sid = await pool.fetchval(
        "INSERT INTO sponsorship (agency_id, zona_nivel, zona_codigo, precio_mensual, fecha_inicio, fecha_fin, estado) "
        "VALUES ($1,'comuna','G12',123456,CURRENT_DATE,CURRENT_DATE+5,'activa') RETURNING id::text", ag)
    try:
        n0 = (await client.get("/api/v1/admin/negocio", headers=h)).json()
        assert any(v["id"] == sid for v in n0["vencen_30d"]) and n0["zonas"]["vence_7d"] >= 1
        assert (await client.delete(f"/api/v1/admin/sponsorship/{sid}", headers=h)).status_code == 204
        row = await pool.fetchrow("SELECT estado::text, cancelled_by FROM sponsorship WHERE id=$1::uuid", sid)   # sigue existiendo
        assert row["estado"] == "cancelada" and row["cancelled_by"] == ADMIN
        det = await pool.fetchval("SELECT detalle FROM admin_audit_log WHERE entidad_id=$1 AND accion='quitar_zona'", sid)
        assert "123456" in str(det) and "G12" in str(det)                      # el audit guarda qué se quitó
        n1 = (await client.get("/api/v1/admin/negocio", headers=h)).json()
        assert abs((n0["zonas"]["mrr"] - n1["zonas"]["mrr"]) - 123456) < 1
        assert (await client.delete(f"/api/v1/admin/sponsorship/{sid}", headers=h)).status_code == 404
    finally:
        await pool.execute("DELETE FROM sponsorship WHERE id=$1::uuid", sid)


async def test_audit_log_es_append_only(client):
    import asyncpg
    from api.db import get_pool
    pool = get_pool()
    await pool.execute("INSERT INTO admin_audit_log (admin_email, accion, entidad) VALUES ('g12','test','t')")
    with pytest.raises(asyncpg.PostgresError):
        await pool.execute("DELETE FROM admin_audit_log WHERE admin_email='g12'")
    with pytest.raises(asyncpg.PostgresError):
        await pool.execute("UPDATE admin_audit_log SET accion='x' WHERE admin_email='g12'")


async def test_nivel_zona_sin_tabla_dbt_no_revienta(client):
    from api.db import get_pool
    from api.services.zona_sponsor_service import get_nivel_zona
    async with get_pool().acquire() as conn:
        assert await get_nivel_zona(conn, "barrio", "no-existe") in ("A", "B", "C", "D")
