"""G6 — webhook GHL→sitio `realtor_slot` de punta a punta (HTTP real, DB real).

El workflow de GHL «Payment approved → activate slot» llama a este endpoint; aquí se
prueba el contrato que ese prompt le exige a GHL: secreto, pago_ref único, idempotencia,
404/409 → cola de pagos huérfanos (tarea humana)."""
import uuid

import pytest
import pytest_asyncio

pytestmark = [pytest.mark.require_db, pytest.mark.asyncio]

SECRET = "g6-test-secret"
URL = "/api/v1/webhook/ghl"
H = {"X-Webhook-Secret": SECRET, "User-Agent": "Mozilla/5.0"}
ZONA = ("barrio", "2")


@pytest.fixture(autouse=True)
def _secret(monkeypatch):
    monkeypatch.setenv("GHL_WEBHOOK_SECRET", SECRET)
    # el sync a GHL es best-effort y aquí no se debe tocar GHL real
    from api.utils import ghl_client
    monkeypatch.setattr(ghl_client, "spawn", lambda coro: coro.close())


@pytest_asyncio.fixture(autouse=True)
async def _limpieza(client):
    yield
    from api.db import get_pool
    pool = get_pool()
    ids = [r["id"] for r in await pool.fetch("SELECT id FROM agent WHERE email LIKE 'g6-%@example.com'")]
    await pool.execute("DELETE FROM realtor_pago_huerfano WHERE pago_ref LIKE 'g6-%'")
    if ids:
        await pool.execute("DELETE FROM realtor_preferido_pago WHERE agent_id = ANY($1::uuid[])", ids)
        await pool.execute("DELETE FROM realtor_preferido_slot WHERE agent_id = ANY($1::uuid[])", ids)
        await pool.execute("DELETE FROM agent WHERE id = ANY($1::uuid[])", ids)
    await pool.execute("DELETE FROM usuarios WHERE email LIKE 'g6-%@example.com'")


async def _agente(estado="activo"):
    from api.db import get_pool
    pool = get_pool()
    email = f"g6-{uuid.uuid4().hex[:8]}@example.com"
    uid = await pool.fetchval(
        "INSERT INTO usuarios (email, password_hash, email_verificado) VALUES ($1,'x',TRUE) RETURNING id", email)
    aid = await pool.fetchval(
        "INSERT INTO agent (email, nombre, telefono, estado, usuario_id, ciudad_id) "
        "VALUES ($1,'G6 Agente','3000000000',$2::agent_estado,$3,(SELECT ciudad_id FROM agent LIMIT 1)) RETURNING id::text",
        email, estado, uid)
    return aid, email


def _body(email, ref, **kw):
    return {"object_type": "realtor_slot", "agent_email": email, "zona_nivel": ZONA[0],
            "zona_codigo": ZONA[1], "meses": 1, "pago_ref": ref, **kw}


async def test_secreto_y_contrato(client):
    assert (await client.post(URL, json=_body("x@x.co", "r"), headers={"User-Agent": "Mozilla/5.0"})).status_code == 401
    r = await client.post(URL, json=_body("x@x.co", ""), headers=H)
    assert r.status_code == 400  # pago_ref vacío: sin idempotencia no se activa
    r = await client.post(URL, json=_body("x@x.co", "{{order.id}}", zona_codigo=""), headers=H)
    assert r.status_code == 400  # plantilla GHL sin resolver / zona vacía


async def test_pago_activa_slot_es_idempotente_y_no_duplica(client):
    from api.db import get_pool
    pool = get_pool()
    aid, email = await _agente()
    ref = f"g6-ord-{uuid.uuid4().hex[:8]}"
    r = await client.post(URL, json=_body(email.upper(), ref), headers=H)
    assert r.status_code == 200, r.text
    fin1 = await pool.fetchval(
        "SELECT fecha_fin FROM realtor_preferido_slot WHERE agent_id=$1 AND estado='activo' AND zona_nivel=$2 AND zona_codigo=$3",
        aid, *ZONA)
    assert fin1 is not None
    tipo, pref = await pool.fetchrow("SELECT tipo, pago_ref FROM realtor_preferido_slot WHERE agent_id=$1 AND estado='activo'", aid)
    assert (tipo, pref) == ("pago", ref)
    # reenvío del mismo pago (GHL reintenta): 200 y la fecha NO se extiende
    assert (await client.post(URL, json=_body(email, ref), headers=H)).status_code == 200
    fin2 = await pool.fetchval(
        "SELECT fecha_fin FROM realtor_preferido_slot WHERE agent_id=$1 AND estado='activo' AND zona_nivel=$2 AND zona_codigo=$3",
        aid, *ZONA)
    assert fin2 == fin1
    assert await pool.fetchval("SELECT count(*) FROM realtor_preferido_pago WHERE pago_ref=$1", ref) == 1
    # pago nuevo (renovación) sí extiende
    assert (await client.post(URL, json=_body(email, ref + "-b"), headers=H)).status_code == 200
    fin3 = await pool.fetchval(
        "SELECT fecha_fin FROM realtor_preferido_slot WHERE agent_id=$1 AND estado='activo' AND zona_nivel=$2 AND zona_codigo=$3",
        aid, *ZONA)
    assert fin3 > fin1


async def test_agente_inexistente_va_a_pagos_huerfanos(client):
    from api.db import get_pool
    ref = f"g6-huerf-{uuid.uuid4().hex[:8]}"
    r = await client.post(URL, json=_body("nadie-g6@example.com", ref), headers=H)
    assert r.status_code == 404
    row = await get_pool().fetchrow("SELECT motivo, estado FROM realtor_pago_huerfano WHERE pago_ref=$1", ref)
    assert row and "no encontrado" in row["motivo"]


async def test_agente_pendiente_no_recibe_slot(client):
    from api.db import get_pool
    aid, email = await _agente(estado="pendiente")
    ref = f"g6-pend-{uuid.uuid4().hex[:8]}"
    assert (await client.post(URL, json=_body(email, ref), headers=H)).status_code == 404
    assert await get_pool().fetchval("SELECT count(*) FROM realtor_preferido_slot WHERE agent_id=$1", aid) == 0
    assert await get_pool().fetchval("SELECT count(*) FROM realtor_pago_huerfano WHERE pago_ref=$1", ref) == 1
