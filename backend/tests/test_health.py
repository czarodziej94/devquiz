from collections.abc import AsyncIterator

import pytest
from httpx import AsyncClient
from sqlalchemy.exc import OperationalError

from app.db import get_engine, get_session, get_sessionmaker
from app.main import app


class FakeSession:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error

    async def execute(self, *_args: object, **_kwargs: object) -> None:
        if self.error:
            raise self.error


def use_session(session: FakeSession) -> None:
    app.dependency_overrides[get_session] = lambda: session


async def test_health_ok_with_working_session(client: AsyncClient) -> None:
    use_session(FakeSession())
    resp = await client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "db": "ok"}


@pytest.mark.parametrize(
    "error",
    [
        OperationalError("SELECT 1", {}, Exception("secret-detail")),
        ConnectionRefusedError("secret-detail"),
        TimeoutError("secret-detail"),
    ],
)
async def test_health_reports_db_error(client: AsyncClient, error: Exception) -> None:
    use_session(FakeSession(error))
    resp = await client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "db": "error"}
    assert "secret-detail" not in resp.text


@pytest.fixture
async def fresh_engine() -> AsyncIterator[None]:
    yield
    await get_engine().dispose()
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()


@pytest.mark.db
async def test_health_ok_with_real_db(client: AsyncClient, fresh_engine: None) -> None:
    resp = await client.get("/api/health")
    assert resp.json() == {"status": "ok", "db": "ok"}
