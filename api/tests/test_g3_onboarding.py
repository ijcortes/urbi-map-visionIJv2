"""G3: reactivación de agentes y no-exposición del email en endpoints públicos."""
from types import SimpleNamespace

import pytest

from api.routers.listings import AgenteDirectorio, ListingAgente
from api.services import agent_service as svc


class _Conn:
    def __init__(self, log):
        self.log = log

    async def execute(self, sql, *a):
        self.log.append(a)


class _Pool:
    def __init__(self):
        self.log = []

    def acquire(self):
        pool = self

        class _Ctx:
            async def __aenter__(self_):
                return _Conn(pool.log)

            async def __aexit__(self_, *e):
                return False
        return _Ctx()


async def test_reactivar_suspendido_vuelve_activo():
    p, a = _Pool(), SimpleNamespace(id="x", estado="inactivo", usuario_id=3)
    assert await svc.reactivar_agente(a, "adm", p) == "activo"
    assert p.log[0][1] == "activo" and a.estado == "activo"


async def test_reactivar_rechazado_vuelve_a_la_cola():
    p, a = _Pool(), SimpleNamespace(id="x", estado="rechazado", usuario_id=None)
    assert await svc.reactivar_agente(a, "adm", p) == "pendiente"


@pytest.mark.parametrize("estado", ["activo", "pendiente"])
async def test_reactivar_rechaza_estados_invalidos(estado):
    with pytest.raises(svc.AgentError):
        await svc.reactivar_agente(SimpleNamespace(id="x", estado=estado, usuario_id=1), "adm", _Pool())


async def test_reactivar_inactivo_sin_cuenta_falla():
    with pytest.raises(svc.AgentError):
        await svc.reactivar_agente(SimpleNamespace(id="x", estado="inactivo", usuario_id=None), "adm", _Pool())


def test_modelos_publicos_no_exponen_email():
    assert "email" not in AgenteDirectorio.model_fields
    assert "email" not in ListingAgente.model_fields
