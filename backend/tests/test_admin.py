import uuid
from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.admin import setup_admin
from app.config import Settings, get_settings
from app.models import User, UserSession
from app.services import auth

pytestmark = pytest.mark.db


def settings(**kwargs: str) -> Settings:
    return Settings(database_url=get_settings().database_url, **kwargs)  # type: ignore[arg-type]


@pytest.fixture
async def admin_app() -> AsyncIterator[tuple[FastAPI, async_sessionmaker[AsyncSession]]]:
    app = FastAPI()
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    setup_admin(app, engine, get_settings())
    yield app, async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


async def committed_user(
    maker: async_sessionmaker[AsyncSession], *, is_admin: bool
) -> tuple[uuid.UUID, str]:
    """The panel reads through its own engine, so these rows are really committed."""
    async with maker() as s:
        user = User(email=f"adm-{uuid.uuid4().hex[:10]}@example.com", is_admin=is_admin)
        s.add(user)
        await s.flush()
        token = await auth.create_session(s, user)
        await s.commit()
        return user.id, token


async def cleanup(maker: async_sessionmaker[AsyncSession], user_id: uuid.UUID) -> None:
    async with maker() as s:
        await s.execute(delete(UserSession).where(UserSession.user_id == user_id))
        await s.execute(delete(User).where(User.id == user_id))
        await s.commit()


def client_for(app: FastAPI, token: str | None = None) -> AsyncClient:
    cookies = {"dq_session": token} if token else None
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        follow_redirects=False,
        cookies=cookies,
    )


async def test_anonymous_visitor_is_sent_to_the_site_login(admin_app) -> None:  # noqa: ANN001
    app, _ = admin_app
    async with client_for(app) as c:
        for path in ("/api/sqladmin/", "/api/sqladmin/question/list"):
            resp = await c.get(path)
            assert resp.status_code in (302, 303, 307)
            assert resp.headers["location"] == "/login"


async def test_logged_in_non_admin_is_refused(admin_app) -> None:  # noqa: ANN001
    app, maker = admin_app
    user_id, token = await committed_user(maker, is_admin=False)
    try:
        async with client_for(app, token) as c:
            resp = await c.get("/api/sqladmin/question/list")
        assert resp.status_code in (302, 303, 307)
        assert resp.headers["location"] == "/login"
    finally:
        await cleanup(maker, user_id)


async def test_admin_account_gets_access_to_questions(admin_app) -> None:  # noqa: ANN001
    app, maker = admin_app
    user_id, token = await committed_user(maker, is_admin=True)
    try:
        async with client_for(app, token) as c:
            listing = await c.get("/api/sqladmin/question/list")
        assert listing.status_code == 200
        assert "Questions" in listing.text
    finally:
        await cleanup(maker, user_id)


async def test_the_old_password_login_no_longer_exists(admin_app) -> None:  # noqa: ANN001
    app, _ = admin_app
    async with client_for(app) as c:
        resp = await c.post("/api/sqladmin/login", data={"username": "a", "password": "x"})
        assert resp.status_code == 400
        assert (await c.get("/api/sqladmin/question/list")).headers["location"] == "/login"


async def test_links_use_the_public_host_from_x_forwarded_host(admin_app) -> None:  # noqa: ANN001
    app, maker = admin_app
    user_id, token = await committed_user(maker, is_admin=True)
    try:
        async with client_for(app, token) as c:
            resp = await c.get(
                "/api/sqladmin/question/list",
                headers={"Host": "internal:8000", "X-Forwarded-Host": "quiz.example.com"},
            )
        assert "http://quiz.example.com/api/sqladmin" in resp.text
        assert "internal:8000" not in resp.text
    finally:
        await cleanup(maker, user_id)


async def test_malformed_forwarded_host_is_ignored(admin_app) -> None:  # noqa: ANN001
    app, maker = admin_app
    user_id, token = await committed_user(maker, is_admin=True)
    try:
        async with client_for(app, token) as c:
            resp = await c.get(
                "/api/sqladmin/question/list",
                headers={"Host": "internal:8000", "X-Forwarded-Host": "evil.com/path?x=1"},
            )
        assert "evil.com" not in resp.text
    finally:
        await cleanup(maker, user_id)


async def test_bare_admin_path_does_not_redirect_to_a_slash(admin_app) -> None:  # noqa: ANN001
    # A redirect to "/api/sqladmin/" loops behind the Next.js proxy, which strips the slash.
    app, _ = admin_app
    async with client_for(app) as c:
        resp = await c.get("/api/sqladmin")
    assert resp.headers["location"] == "/login"


async def test_prod_builds_https_links_behind_tls_termination() -> None:
    app = FastAPI()
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    cfg = settings(session_secret="p" * 40, env="prod")
    setup_admin(app, engine, cfg)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    user_id, token = await committed_user(maker, is_admin=True)
    try:
        async with client_for(app, token) as c:
            resp = await c.get(
                "/api/sqladmin/question/list", headers={"X-Forwarded-Host": "quiz.example.com"}
            )
        assert "https://quiz.example.com/api/sqladmin" in resp.text
    finally:
        await cleanup(maker, user_id)
        await engine.dispose()
