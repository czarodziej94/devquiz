from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.admin import setup_admin
from app.config import Settings, get_settings

SECRET = "s" * 32
DB_URL = "postgresql+asyncpg://devquiz:devquiz@localhost:5432/devquiz"


def settings(**kwargs: str | None) -> Settings:
    return Settings(database_url=get_settings().database_url, **kwargs)  # type: ignore[arg-type]


def test_admin_settings_must_be_set_together() -> None:
    with pytest.raises(ValidationError):
        settings(admin_password="pw-only")
    with pytest.raises(ValidationError):
        settings(session_secret=SECRET)


def test_empty_admin_settings_mean_not_configured() -> None:
    cfg = settings(admin_password="", session_secret="")
    assert cfg.admin_password is None and cfg.session_secret is None


def test_session_secret_must_be_long_enough() -> None:
    with pytest.raises(ValidationError):
        settings(admin_password="pw", session_secret="short")


def test_admin_is_not_mounted_without_configuration() -> None:
    app = FastAPI()
    assert setup_admin(app, create_async_engine(DB_URL), settings()) is None
    assert app.routes == [] or all("sqladmin" not in str(r.path) for r in app.routes)


@pytest.fixture
async def admin_client() -> AsyncIterator[AsyncClient]:
    app = FastAPI()
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    setup_admin(app, engine, settings(admin_password="correct-horse", session_secret=SECRET))
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", follow_redirects=False
    ) as c:
        yield c
    await engine.dispose()


async def test_admin_requires_login(admin_client: AsyncClient) -> None:
    for path in ("/api/sqladmin/", "/api/sqladmin/question/list"):
        resp = await admin_client.get(path)
        assert resp.status_code in (302, 303, 307)
        assert resp.headers["location"].endswith("/api/sqladmin/login")


async def test_wrong_password_is_rejected(admin_client: AsyncClient) -> None:
    resp = await admin_client.post(
        "/api/sqladmin/login", data={"username": "admin", "password": "wrong"}
    )
    assert resp.status_code == 400
    assert (await admin_client.get("/api/sqladmin/question/list")).status_code in (302, 303, 307)


@pytest.mark.db
async def test_correct_password_gives_access_to_questions(admin_client: AsyncClient) -> None:
    resp = await admin_client.post(
        "/api/sqladmin/login", data={"username": "admin", "password": "correct-horse"}
    )
    assert resp.status_code in (302, 303)
    listing = await admin_client.get("/api/sqladmin/question/list")
    assert listing.status_code == 200
    assert "Questions" in listing.text


async def test_redirects_use_the_public_host_from_x_forwarded_host(
    admin_client: AsyncClient,
) -> None:
    resp = await admin_client.get(
        "/api/sqladmin/", headers={"Host": "internal:8000", "X-Forwarded-Host": "quiz.example.com"}
    )
    assert resp.headers["location"] == "http://quiz.example.com/api/sqladmin/login"


async def test_malformed_forwarded_host_is_ignored(admin_client: AsyncClient) -> None:
    resp = await admin_client.get(
        "/api/sqladmin/",
        headers={"Host": "internal:8000", "X-Forwarded-Host": "evil.com/path?x=1"},
    )
    assert resp.headers["location"].startswith("http://internal:8000/")


async def test_prod_builds_https_links_behind_tls_termination() -> None:
    app = FastAPI()
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    setup_admin(app, engine, settings(admin_password="pw", session_secret=SECRET, env="prod"))
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", follow_redirects=False
    ) as c:
        resp = await c.get("/api/sqladmin/", headers={"X-Forwarded-Host": "quiz.example.com"})
    await engine.dispose()
    assert resp.headers["location"] == "https://quiz.example.com/api/sqladmin/login"


async def test_bare_admin_path_does_not_redirect_to_a_slash(admin_client: AsyncClient) -> None:
    # A redirect to "/api/sqladmin/" loops behind the Next.js proxy, which strips the slash.
    resp = await admin_client.get("/api/sqladmin")
    assert resp.headers["location"].endswith("/api/sqladmin/login")
