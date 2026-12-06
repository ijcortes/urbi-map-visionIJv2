"""G11 — comunidad y crecimiento: aplicaciones revisables, códigos, posts validados y avisados."""
import pytest

pytestmark = [pytest.mark.require_db, pytest.mark.asyncio]

ADMIN = "g11-admin@example.com"
UA = {"User-Agent": "Mozilla/5.0"}


@pytest.fixture(autouse=True)
def _admin_email(monkeypatch):
    import api.routers.admin as admin_mod
    monkeypatch.setattr(admin_mod, "ADMIN_EMAIL", ADMIN)
    monkeypatch.setenv("ADMIN_EMAIL", ADMIN)


async def _admin_headers():
    from api.db import get_pool
    from api.routers.auth import _make_token
    pool = get_pool()
    uid = await pool.fetchval("SELECT id FROM usuarios WHERE email=$1", ADMIN)
    if not uid:
        uid = await pool.fetchval("INSERT INTO usuarios (email, password_hash, email_verificado) VALUES ($1,'x',TRUE) RETURNING id", ADMIN)
    return {**UA, "Authorization": f"Bearer {_make_token(uid)}"}


async def _limpiar(pool):
    await pool.execute("DELETE FROM public.aplicacion_referidor WHERE email LIKE 'g11-%'")
    await pool.execute("DELETE FROM public.aplicaciones_pasantia WHERE email LIKE 'g11-%'")
    await pool.execute("DELETE FROM public.comunidad_post WHERE autor_email LIKE 'g11-%'")
    await pool.execute("DELETE FROM public.afiliados WHERE usuario_id IN (SELECT id FROM usuarios WHERE email LIKE 'g11-%')")
    await pool.execute("DELETE FROM usuarios WHERE email LIKE 'g11-%' AND email<>$1", ADMIN)


async def test_aplicacion_referidor_se_aprueba_con_codigo_y_es_idempotente(client):
    from api.db import get_pool
    pool = get_pool()
    await _limpiar(pool)
    h = await _admin_headers()
    await pool.execute("INSERT INTO usuarios (email, password_hash, email_verificado) VALUES ('g11-afi@example.com','x',TRUE)")
    r = await client.post("/api/v1/afiliados/aplicar", headers=UA, json={
        "nombre": "G11 Afi", "email": "g11-afi@example.com", "canal": "instagram", "habeas_data": True})
    assert r.status_code == 200, r.text
    aid = r.json()["aplicacion_id"]
    cola = (await client.get("/api/v1/admin/aplicaciones?tipo=afiliado&estado=nuevo", headers=h)).json()
    assert any(a["id"] == aid and a["fuente"] == "referidor" for a in cola["aplicaciones"])
    a1 = await client.post(f"/api/v1/admin/aplicaciones/referidor/{aid}/aprobar", headers=h)
    assert a1.status_code == 200 and a1.json()["codigo"].startswith("AFI-")
    a2 = await client.post(f"/api/v1/admin/aplicaciones/referidor/{aid}/aprobar", headers=h)
    assert a2.json()["codigo"] == a1.json()["codigo"]                      # no regenera
    assert await pool.fetchval("SELECT count(*) FROM afiliados WHERE codigo_referido=$1", a1.json()["codigo"]) == 1
    rech = await client.post(f"/api/v1/admin/aplicaciones/referidor/{aid}/rechazar", headers=h, json={"motivo": "ya aprobado"})
    assert rech.status_code == 409
    await _limpiar(pool)


async def test_rechazo_y_pasantia(client):
    from api.db import get_pool
    pool = get_pool()
    await _limpiar(pool)
    h = await _admin_headers()
    r = await client.post("/api/v1/embajadores/aplicar", headers=UA, json={
        "nombre": "G11 Emb", "email": "g11-emb@example.com", "habeas_data": True})
    rid = r.json()["aplicacion_id"]
    assert (await client.post(f"/api/v1/admin/aplicaciones/referidor/{rid}/rechazar", headers=h, json={"motivo": "perfil incompleto"})).json()["estado"] == "rechazado"
    assert await pool.fetchval("SELECT motivo FROM aplicacion_referidor WHERE id=$1", rid) == "perfil incompleto"
    p = await client.post("/api/v1/pasantias/aplicar", headers=UA, json={
        "nombre": "G11 Pas", "email": "g11-pas@example.com", "programa_semestre": "Ing 6", "ruta_interes": "growth", "habeas_data": True})
    pid = p.json()["aplicacion_id"]
    assert (await client.post(f"/api/v1/admin/aplicaciones/pasantia/{pid}/aprobar", headers=h)).json()["estado"] == "aprobado"
    assert await pool.fetchval("SELECT estado FROM aplicaciones_pasantia WHERE id=$1", pid) == "aprobado"
    assert (await client.get("/api/v1/admin/aplicaciones")).status_code in (401, 403)
    await _limpiar(pool)


async def test_formularios_validan_barrio_email_y_texto(client):
    from api.db import get_pool
    pool = get_pool()
    await _limpiar(pool)
    emb = await client.post("/api/v1/embajadores/aplicar", headers=UA, json={
        "nombre": "X", "email": "g11-x@example.com", "barrio_id": 99999999, "habeas_data": True})
    assert emb.status_code == 422
    af = await client.post("/api/v1/afiliados/aplicar", headers=UA, json={
        "nombre": "X", "email": "g11-x@example.com", "canal": "<script>alert(1)</script>", "habeas_data": True})
    assert af.status_code == 422
    base = {"autor_nombre": "Autor G11", "titulo": "Un buen post", "cuerpo": "Cuerpo suficientemente largo", "habeas_data": True}
    assert (await client.post("/api/v1/comunidad/posts", headers=UA, json={**base, "autor_email": "no-es-email"})).status_code == 422
    assert (await client.post("/api/v1/comunidad/posts", headers=UA, json={**base, "autor_email": "g11-p@example.com", "barrio_id": 99999999})).status_code == 422
    assert (await client.post("/api/v1/comunidad/posts", headers=UA, json={**base, "autor_email": "g11-p@example.com", "enlace_url": "http://127.0.0.1:8011/admin"})).status_code == 422
    ok = await client.post("/api/v1/comunidad/posts", headers=UA, json={**base, "autor_email": "g11-p@example.com"})
    assert ok.status_code == 201
    dup = await client.post("/api/v1/comunidad/posts", headers=UA, json={**base, "autor_email": "G11-P@example.com"})
    assert dup.json()["id"] == ok.json()["id"]                              # dedup
    for i in range(2):
        await client.post("/api/v1/comunidad/posts", headers=UA, json={**base, "titulo": f"Otro post {i}", "autor_email": "g11-p@example.com"})
    tope = await client.post("/api/v1/comunidad/posts", headers=UA, json={**base, "titulo": "Cuarto post", "autor_email": "g11-p@example.com"})
    assert tope.status_code == 429
    await _limpiar(pool)


async def test_moderar_post_guarda_motivo_y_avisa(client, monkeypatch):
    from api.db import get_pool
    from api.utils import email as email_mod
    enviados = []

    async def _fake(to, subject, html):
        enviados.append((to, subject))
    monkeypatch.setattr(email_mod, "send_email", _fake)
    pool = get_pool()
    await _limpiar(pool)
    h = await _admin_headers()
    pid = await pool.fetchval(
        "INSERT INTO comunidad_post (autor_nombre, autor_email, titulo, cuerpo, estado) "
        "VALUES ('A','g11-a@example.com','T1','cuerpo cuerpo cuerpo','pendiente') RETURNING id")
    r = await client.post(f"/api/v1/admin/posts/{pid}/rechazar", headers=h, json={"motivo": "Contiene publicidad"})
    assert r.status_code == 200
    assert await pool.fetchval("SELECT motivo_rechazo FROM comunidad_post WHERE id=$1", pid) == "Contiene publicidad"
    import asyncio
    await asyncio.sleep(0.2)
    assert any(t == "g11-a@example.com" for t, _ in enviados)
    await _limpiar(pool)
