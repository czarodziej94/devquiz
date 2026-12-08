import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://devquiz:devquiz@localhost:5432/devquiz")

from collections.abc import AsyncIterator  # noqa: E402

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import get_session  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    """A session inside an outer transaction that is rolled back after the test.

    ``commit()`` calls in the code under test only release a savepoint, so tests never leave
    data behind. Requires the schema to be migrated (``alembic upgrade head``).
    """
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    async with engine.connect() as conn:
        outer = await conn.begin()
        session = AsyncSession(
            bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        try:
            yield session
        finally:
            await session.close()
            await outer.rollback()
    await engine.dispose()


@pytest.fixture
async def api(client: AsyncClient, db_session: AsyncSession) -> AsyncClient:
    """The HTTP client wired to the test transaction instead of the global engine."""
    app.dependency_overrides[get_session] = lambda: db_session
    return client


@pytest.fixture(autouse=True)
def _fresh_rate_limits() -> None:
    """Every test starts with empty counters, so tests never throttle each other."""
    from app.ratelimit import limiter

    limiter.reset()
