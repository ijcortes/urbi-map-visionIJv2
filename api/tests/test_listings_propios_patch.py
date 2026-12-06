"""Guards de PATCH /listings-propios/{id}: sin DB (pool falso).

P0-1: el dueño no se auto-publica saltando moderación. P0-2: precio válido y
re-moderación de edits sobre un publicado.
"""
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from api.dependencies import get_current_user
from api.main import app
from api.routers import listings_propios as LP

URL = "/api/v1/listings-propios/abc"


class FakePool:
    def __init__(self, estado, verificado):
        self.row = {"estado": estado, "verificado": verificado}
        self.executed = []

    async def fetchrow(self, sql, *a):
        if "usuario_id" in sql:
            return {"usuario_id": 1}
        return self.row

    async def execute(self, sql, *a):
        self.executed.append(sql)


@pytest_asyncio.fixture
async def client():
    app.dependency_overrides[get_current_user] = lambda: {"id": 1, "nombre": "T"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t",
                           headers={"User-Agent": "Mozilla/5.0"}) as c:
        yield c
    app.dependency_overrides.pop(get_current_user, None)


def _setup(monkeypatch, estado, verificado):
    pool = FakePool(estado, verificado)
    monkeypatch.setattr(LP, "get_pool", lambda: pool)
    monkeypatch.setattr(LP.ghl_client, "spawn", lambda *_: None)
    monkeypatch.setattr(LP.ghl_client, "sync_listing", lambda *_: None)
    return pool


@pytest.mark.asyncio
@pytest.mark.parametrize("estado", ["en_revision", "rechazado", "cerrado", "borrador"])
async def test_no_publica_desde_estados_no_permitidos(client, monkeypatch, estado):
    pool = _setup(monkeypatch, estado, False)
    r = await client.patch(URL, data={"estado": "publicado"})
    assert r.status_code == 409
    assert not pool.executed


@pytest.mark.asyncio
async def test_reanudar_exige_verificado(client, monkeypatch):
    pool = _setup(monkeypatch, "pausado", False)
    assert (await client.patch(URL, data={"estado": "publicado"})).status_code == 409
    assert not pool.executed


@pytest.mark.asyncio
async def test_pausar_y_reanudar_verificado(client, monkeypatch):
    pool = _setup(monkeypatch, "publicado", True)
    assert (await client.patch(URL, data={"estado": "pausado"})).status_code == 200
    pool = _setup(monkeypatch, "pausado", True)
    assert (await client.patch(URL, data={"estado": "publicado"})).status_code == 200


@pytest.mark.asyncio
@pytest.mark.parametrize("precio", ["-500", "0", "1e18"])
async def test_precio_invalido(client, monkeypatch, precio):
    pool = _setup(monkeypatch, "en_revision", False)
    assert (await client.patch(URL, data={"precio_cop": precio})).status_code == 422
    assert not pool.executed


@pytest.mark.asyncio
async def test_edit_de_publicado_vuelve_a_revision(client, monkeypatch):
    pool = _setup(monkeypatch, "publicado", True)
    r = await client.patch(URL, data={"precio_cop": "400000000"})
    assert r.status_code == 200
    assert "en_revision" in pool.executed[0] and "verificado = FALSE" in pool.executed[0]
