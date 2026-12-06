"""G10 — comprador/arrendatario: registro con email existente, 500 con CORS, barrio sin mercado."""
import pytest

pytestmark = [pytest.mark.require_db, pytest.mark.asyncio]

EMAIL = "g10-existente@example.com"


async def test_registro_con_email_existente_manda_enlace_y_responde_igual(client):
    from api.db import get_pool
    pool = get_pool()
    await pool.execute("DELETE FROM magic_link_tokens WHERE email=$1", EMAIL)
    await pool.execute("DELETE FROM public.throttle_hits WHERE key LIKE '%g10-%'")
    await pool.execute("DELETE FROM usuarios WHERE email=$1", EMAIL)
    await pool.execute("INSERT INTO usuarios (email, password_hash, email_verificado) VALUES ($1,'x',TRUE)", EMAIL)
    body = {"email": EMAIL, "password": "Clave-segura-123", "habeas_data": True}
    r_exist = await client.post("/api/v1/auth/register", json=body)
    nuevo = dict(body, email="g10-nuevo@example.com")
    await pool.execute("DELETE FROM usuarios WHERE email=$1", nuevo["email"])
    r_nuevo = await client.post("/api/v1/auth/register", json=nuevo)
    assert r_exist.status_code == r_nuevo.status_code == 201
    assert r_exist.json() == r_nuevo.json()          # sin oráculo de cuentas
    n = await pool.fetchval("SELECT COUNT(*) FROM magic_link_tokens WHERE email=$1", EMAIL)
    assert n == 1                                      # el dueño recibe su enlace de acceso
    await pool.execute("DELETE FROM usuarios WHERE email LIKE 'g10-%'")
    await pool.execute("DELETE FROM magic_link_tokens WHERE email LIKE 'g10-%'")


async def test_500_lleva_cabeceras_cors(client):
    from api.main import app

    async def _boom():
        raise RuntimeError("boom")

    app.add_api_route("/__g10_boom", _boom, methods=["GET"])
    app.router.routes.insert(0, app.router.routes.pop())  # antes de cualquier catch-all (SPA)

    r = await client.get("/__g10_boom", headers={"Origin": "http://localhost:8082", "User-Agent": "Mozilla/5.0"})
    assert r.status_code == 500
    assert r.json()["detail"]
    assert r.headers.get("access-control-allow-origin") == "http://localhost:8082"


async def test_barrio_listings_sin_fila_de_mercado_igual_lista(client):
    from api.db import get_pool
    pool = get_pool()
    row = await pool.fetchrow(
        "SELECT l.barrio_id FROM staging.stg_listings_unificado l "
        "JOIN analytics.listings_georef g ON g.url=l.url WHERE l.fuente='propio' AND l.barrio_id IS NOT NULL LIMIT 1")
    if row is None:
        pytest.skip("sin listing propio georreferenciado en esta DB")
    bid = row["barrio_id"]
    r = await client.get(f"/api/v1/barrios/{bid}/listings", headers={"User-Agent": "Mozilla/5.0"})
    assert r.status_code == 200
    j = r.json()
    assert j["total"] >= 1 and len(j["listings"]) >= 1
