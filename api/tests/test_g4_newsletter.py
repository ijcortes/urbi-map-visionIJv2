"""G4 — newsletter con doble opt-in y baja (Ley 1581)."""
import pytest

from api.routers.usuario import _news_confirm_url, _news_token, newsletter_baja_url

pytestmark = pytest.mark.asyncio


def test_tokens_son_por_proposito_y_por_email():
    assert _news_token("baja", "a@x.co") != _news_token("confirmar", "a@x.co")
    assert _news_token("baja", "A@x.co ") == _news_token("baja", "a@x.co")
    assert "t=" in newsletter_baja_url("a@x.co") and "confirmar" in _news_confirm_url("a@x.co")


@pytest.mark.require_db
async def test_doble_opt_in_y_baja(client):
    from api.db import get_pool
    pool = get_pool()
    email = "g4_news@example.com"
    await pool.execute("DELETE FROM public.usuarios WHERE email=$1", email)
    r = await client.post("/api/v1/usuario/suscribirse", json={"nombre": "G4", "email": email, "habeas_data": True})
    assert r.status_code == 200
    assert await pool.fetchval("SELECT newsletter_activo FROM public.usuarios WHERE email=$1", email) is False
    # token malo → 400 y sigue inactivo
    assert (await client.get(f"/api/v1/usuario/newsletter/confirmar?e={email}&t=malo")).status_code == 400
    url = _news_confirm_url(email).split("/api/v1")[1]
    assert (await client.get("/api/v1" + url)).status_code == 200
    row = await pool.fetchrow("SELECT newsletter_activo, habeas_data_aceptado FROM public.usuarios WHERE email=$1", email)
    assert row["newsletter_activo"] and row["habeas_data_aceptado"]
    assert (await client.get("/api/v1" + newsletter_baja_url(email).split("/api/v1")[1])).status_code == 200
    assert await pool.fetchval("SELECT newsletter_activo FROM public.usuarios WHERE email=$1", email) is False
    await pool.execute("DELETE FROM public.usuarios WHERE email=$1", email)
