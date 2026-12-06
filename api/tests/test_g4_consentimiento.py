"""G4 — habeas data obligatorio en formularios sin cuenta (Ley 1581)."""
import pytest

pytestmark = [pytest.mark.require_db, pytest.mark.asyncio]

EMAIL = "g4_consent@example.com"


async def _limpia():
    from api.db import get_pool
    pool = get_pool()
    await pool.execute("DELETE FROM public.throttle_hits")
    await pool.execute("DELETE FROM public.consentimiento_datos WHERE email LIKE 'g4_%' OR email LIKE 'tel:%'")
    await pool.execute("DELETE FROM public.aplicacion_referidor WHERE email = $1", EMAIL)
    await pool.execute("DELETE FROM public.aplicaciones_pasantia WHERE email = $1", EMAIL)
    await pool.execute("DELETE FROM public.leads_negocio WHERE email = $1", EMAIL)
    await pool.execute("DELETE FROM public.comunidad_post WHERE autor_email = $1", EMAIL)
    await pool.execute("DELETE FROM public.magic_link_tokens WHERE email = $1", EMAIL)
    await pool.execute("DELETE FROM public.usuarios WHERE email = $1", EMAIL)
    return pool


CASOS = [
    ("/api/v1/afiliados/aplicar", {"nombre": "G4", "email": EMAIL}, "afiliado"),
    ("/api/v1/embajadores/aplicar", {"nombre": "G4", "email": EMAIL}, "embajador"),
    ("/api/v1/pasantias/aplicar", {"nombre": "G4", "email": EMAIL, "programa_semestre": "x", "ruta_interes": "media"}, "pasantia"),
    ("/api/v1/business/aplicar", {"nombre_negocio": "G4", "email": EMAIL}, "negocio"),
    ("/api/v1/comunidad/posts", {"autor_nombre": "G4", "autor_email": EMAIL, "titulo": "Hola g4", "cuerpo": "cuerpo largo de prueba"}, "post"),
    ("/api/v1/visitas", {"listing_url": "https://no-existe.example/g4", "telefono": "3001234567", "sin_agente": True}, "visita"),
]


@pytest.mark.parametrize("url,body,origen", CASOS)
async def test_sin_consentimiento_es_422_y_con_consentimiento_queda_prueba(client, url, body, origen):
    pool = await _limpia()
    r = await client.post(url, json=body)
    assert r.status_code == 422, r.text
    assert await pool.fetchval("SELECT count(*) FROM public.consentimiento_datos WHERE origen=$1", origen) == 0
    r = await client.post(url, json={**body, "habeas_data": True})
    assert r.status_code != 422, r.text  # visita: 404 (inmueble inventado) pero ya pasó el consentimiento
    assert await pool.fetchval("SELECT count(*) FROM public.consentimiento_datos WHERE origen=$1", origen) == 1
    await _limpia()


async def test_magic_link_exige_consentimiento_y_lo_sella_en_la_cuenta_nueva(client, monkeypatch):
    pool = await _limpia()
    r = await client.post("/api/v1/auth/magic-link", json={"email": EMAIL})
    assert r.status_code == 422
    r = await client.post("/api/v1/auth/magic-link", json={"email": EMAIL, "habeas_data": True})
    assert r.status_code == 200
    assert await pool.fetchval("SELECT count(*) FROM public.consentimiento_datos WHERE origen='magic_link'") == 1
    from api.routers.auth import _hash_token
    await pool.execute("UPDATE public.magic_link_tokens SET token=$2 WHERE email=$1", EMAIL, _hash_token("tok-g4"))
    r = await client.post("/api/v1/auth/magic-link/verificar", json={"token": "tok-g4"})
    assert r.status_code == 200, r.text
    row = await pool.fetchrow("SELECT habeas_data_aceptado, habeas_data_version FROM public.usuarios WHERE email=$1", EMAIL)
    assert row["habeas_data_aceptado"] is True and row["habeas_data_version"]
    await _limpia()
