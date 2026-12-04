"""G2: la visita exige fecha futura y contacto antes de tocar la DB."""
import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from api.routers.visitas import VisitaRequest, crear_visita, _VISITA_SLOT_AGENT_SQL


class _Boom:
    def acquire(self):
        raise AssertionError("no debía llegar a la DB")


def _call(**kw):
    req = VisitaRequest(listing_url="x", **kw)
    return asyncio.run(crear_visita.__wrapped__(None, req, None, _Boom())
                       if hasattr(crear_visita, "__wrapped__") else None)


def _iso(delta):
    return (datetime.now(timezone.utc) + delta).isoformat()


@pytest.mark.parametrize("kw,status", [
    (dict(telefono="3001234567", fecha_visita=_iso(timedelta(days=-1))), 422),   # pasada
    (dict(telefono="3001234567", fecha_visita=_iso(timedelta(days=800))), 422),  # lejana
    (dict(telefono="12", fecha_visita=_iso(timedelta(days=2))), 422),            # sin contacto
    (dict(fecha_visita=_iso(timedelta(days=2))), 422),
])
def test_rechaza_antes_de_db(kw, status):
    with pytest.raises(HTTPException) as e:
        _call(**kw)
    assert e.value.status_code == status


def test_slot_se_valida_por_zona_del_inmueble():
    assert "lz.barrio_id" in _VISITA_SLOT_AGENT_SQL and "lz.cd_comuna" in _VISITA_SLOT_AGENT_SQL
