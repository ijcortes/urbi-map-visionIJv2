"""P0: zona con lock por zona; webhook GHL de slot exige pago_ref real."""
import pytest
from unittest.mock import AsyncMock, MagicMock

from api.routers import ghl_webhook as g
from api.services import zona_sponsor_service as z


@pytest.mark.asyncio
@pytest.mark.parametrize("ref", [None, "", "  ", "simulado"])
async def test_slot_webhook_sin_pago_ref_real_da_400(ref):
    payload = {"agent_id": "a", "zona_nivel": "barrio", "zona_codigo": "1", "pago_ref": ref}
    with pytest.raises(g.HTTPException) as ei:
        await g._activar_slot_realtor_preferido(payload)
    assert ei.value.status_code == 400


@pytest.mark.asyncio
async def test_asignar_zona_toma_advisory_lock_antes_de_chequear(monkeypatch):
    calls = []
    conn = MagicMock()
    async def execute(sql, *a): calls.append(sql)
    conn.execute = execute
    monkeypatch.setattr(z, "get_or_create_agency", AsyncMock(side_effect=lambda *a: calls.append("agency") or "ag"))
    monkeypatch.setattr(z, "zona_ocupada_por_otro", AsyncMock(return_value=True))
    with pytest.raises(z.ZonaOcupadaError):
        await z.asignar_zona(conn, "x", "barrio", "5")
    assert "pg_advisory_xact_lock" in calls[0] and calls[1] == "agency"


def test_ghl_urls_inseguras_se_descartan():
    ev = g._evento_payload_to_row({"external_url": "javascript:alert(1)", "photo_url": "https://x.com/a.jpg", "event_title": "t"})
    assert "url_externo" not in ev and ev["foto_url"] == "https://x.com/a.jpg"
    tn = g._tienda_payload_to_row({"website": "data:text/html,<script>", "name": "n"})
    assert "website" not in tn and tn["nombre"] == "n"


# ── Gate G1 ──────────────────────────────────────────────────────────────────
from api.services import realtor_preferido_service as svc  # noqa: E402


class _ConnSuspendido:
    """Pos 1 ocupada por un agente suspendido (oculto en slots_activos, vivo en el índice único)."""
    def __init__(self):
        self.inserts = []
    async def execute(self, q, *a): return "UPDATE 0"
    async def fetchval(self, q, *a):
        if "INSERT INTO realtor_preferido_slot" in q:
            self.inserts.append(a); return "id"
        return 200000
    async def fetchrow(self, q, *a): return None
    async def fetch(self, q, *a):
        if "JOIN agent" in q:  # slots_activos: filtra por agente activo → no ve pos 1
            return []
        return [{"id": "s1", "posicion": 1, "agent_id": "susp", "tipo": "pago", "fecha_fin": None}]


@pytest.mark.asyncio
async def test_agente_suspendido_no_provoca_posicion_duplicada():
    c = _ConnSuspendido()
    r = await svc.asignar_slot(c, "nuevo", "barrio", "1")
    assert r["posicion"] == 2 and c.inserts[0][2] == 2


def test_zonacreate_rechaza_meses_y_precio_no_positivos():
    from pydantic import ValidationError
    from api.routers.admin_agentes import ZonaCreate
    for bad in ({"meses": 0}, {"meses": -3}, {"meses": 99}, {"precio_mensual": 0}, {"precio_mensual": -5}):
        with pytest.raises(ValidationError):
            ZonaCreate(zona_nivel="barrio", zona_codigo="1", **bad)
    assert ZonaCreate(zona_nivel="barrio", zona_codigo="1", meses=3, precio_mensual=100).meses == 3


@pytest.mark.asyncio
async def test_pago_sin_slot_queda_en_cola_humana(monkeypatch):
    calls = []
    class C:
        async def execute(self, q, *a): calls.append((q, a))
        async def fetchval(self, q, *a): return "agent-1"
    class Acq:
        async def __aenter__(self): return C()
        async def __aexit__(self, *a): return False
    pool = MagicMock(); pool.acquire = lambda: Acq()
    monkeypatch.setattr(g, "get_pool", lambda: pool)
    async def boom(*a, **k): raise svc.SlotError("La zona no tiene slots disponibles")
    monkeypatch.setattr(svc, "procesar_pago_slot", boom)
    payload = {"agent_id": "agent-1", "zona_nivel": "barrio", "zona_codigo": "1", "pago_ref": "ord_1"}
    with pytest.raises(g.HTTPException) as ei:
        await g._activar_slot_realtor_preferido(payload)
    assert ei.value.status_code == 409
    assert any("realtor_pago_huerfano" in q and a[0] == "ord_1" for q, a in calls)
