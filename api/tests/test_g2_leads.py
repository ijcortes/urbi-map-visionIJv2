"""G2 — los leads llegan a quien paga: zona pagada gana al slot gratis, visitas válidas, recordatorio 12 h."""
import pytest

import api.services.asignador_service as asig
import api.services.realtor_preferido_service as rps
from api.tests.test_asignador_service import FakeConn, FakePool, _intake


@pytest.mark.asyncio
async def test_zona_pagada_gana_al_slot_gratis(monkeypatch):
    async def fake_pat(nivel, codigo, pool, hoy=None):
        return ["ag-pago"]

    async def fake_owner(agency_id, pool):
        return "owner-pago"

    async def fake_slot(conn, nivel, codigo):  # el slot gratis de la casa NO debe consultarse primero
        raise AssertionError("el slot se consultó antes que el patrocinio")

    monkeypatch.setattr(asig, "patrocinadores_vigentes", fake_pat)
    monkeypatch.setattr(asig, "_owner_activo_de_agency", fake_owner)
    monkeypatch.setattr(rps, "siguiente_realtor", fake_slot)
    res = await asig.asignar_intake(_intake(), FakePool(FakeConn()))
    assert res["agent_id"] == "owner-pago" and res.get("via") != "realtor_preferido"


@pytest.mark.asyncio
async def test_sin_patrocinio_cae_al_slot(monkeypatch):
    async def fake_pat(nivel, codigo, pool, hoy=None):
        return []

    async def fake_slot(conn, nivel, codigo):
        return {"id": "agent-slot"}

    monkeypatch.setattr(asig, "patrocinadores_vigentes", fake_pat)
    monkeypatch.setattr(rps, "siguiente_realtor", fake_slot)
    res = await asig.asignar_intake(_intake(), FakePool(FakeConn()))
    assert res["agent_id"] == "agent-slot" and res["via"] == "realtor_preferido"


@pytest.mark.asyncio
async def test_recordatorio_12h_marca_una_sola_vez(monkeypatch):
    enviados = []

    class C(FakeConn):
        async def fetch(self, sql, *args):
            self.executed.append((sql, args))
            return [{"id": "i1", "agent_id": "a1"}]

    async def fake_notif(agent_id, intake_id, pool, recordatorio=False):
        enviados.append((agent_id, intake_id, recordatorio))

    monkeypatch.setattr(asig, "_notificar_lead_asignado", fake_notif)
    conn = C()
    n = await asig.recordar_asignados_pendientes(FakePool(conn))
    assert n == 1 and enviados == [("a1", "i1", True)]
    sql = conn.executed[0][0]
    assert "recordatorio_at IS NULL" in sql and conn.executed[0][1] == (asig.RECORDATORIO_HORAS,)


pytestmark_db = [pytest.mark.require_db, pytest.mark.asyncio]


@pytest.mark.require_db
@pytest.mark.asyncio
async def test_visita_fecha_pasada_o_sin_contacto_se_rechaza(client):
    from api.db import get_pool
    url = await get_pool().fetchval("SELECT url FROM staging.stg_listings_unificado LIMIT 1")
    r = await client.post("/api/v1/visitas", json={"listing_url": url, "telefono": "3001234567",
                                                    "fecha_visita": "2020-01-01T10:00:00-05:00"})
    assert r.status_code == 400
    r = await client.post("/api/v1/visitas", json={"listing_url": url, "nombre": "Sin Contacto"})
    assert r.status_code == 422


@pytest.mark.require_db
@pytest.mark.asyncio
async def test_visita_en_listing_propio_crea_fila_con_agente(client):
    from api.db import get_pool
    pool = get_pool()
    lid, agent = await pool.fetchrow(
        "SELECT id::text, agent_id FROM listing WHERE agent_id IS NOT NULL AND estado='publicado' LIMIT 1")
    await pool.execute("DELETE FROM visita_solicitud WHERE telefono='3009998877'")
    r = await client.post("/api/v1/visitas", json={"listing_url": lid, "nombre": "Comprador G2", "telefono": "3009998877",
                                                    "fecha_visita": "2099-01-01T10:00:00-05:00"})
    assert r.status_code == 201
    row = await pool.fetchrow("SELECT agent_id, fecha_visita FROM visita_solicitud WHERE id=$1::uuid", r.json()["id"])
    assert row["agent_id"] == agent and row["fecha_visita"].year == 2099
    await pool.execute("DELETE FROM visita_solicitud WHERE telefono='3009998877'")
