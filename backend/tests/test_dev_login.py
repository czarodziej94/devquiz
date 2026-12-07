"""The local-only login helper: it must work, and it must refuse anywhere but a local setup."""

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.cli.dev_login import NotLocal, assert_local, provision
from app.config import Settings
from app.services import auth

pytestmark = pytest.mark.db

LOCAL_URL = "postgresql+asyncpg://u:p@localhost:5433/devquiz"


def settings(**overrides: str) -> Settings:
    return Settings(database_url=overrides.pop("database_url", LOCAL_URL), **overrides)  # type: ignore[arg-type]


def test_it_runs_for_a_local_setup() -> None:
    assert_local(settings(env="local"))
    assert_local(settings(env="local", database_url="postgresql+asyncpg://u:p@postgres:5432/d"))


@pytest.mark.parametrize("env", ["prod", "test"])
def test_it_refuses_outside_a_local_environment(env: str) -> None:
    extra = {"session_secret": "x" * 40} if env == "prod" else {}
    with pytest.raises(NotLocal, match="ENV"):
        assert_local(settings(env=env, **extra))


def test_it_refuses_a_remote_database_even_with_env_local() -> None:
    remote = "postgresql+asyncpg://u:p@10.1.2.3:5432/devquiz"
    with pytest.raises(NotLocal, match="not on this machine"):
        assert_local(settings(env="local", database_url=remote))


async def test_it_creates_an_account_whose_token_logs_in(db_session: AsyncSession) -> None:
    token = await provision(db_session, "  Dev@Example.com ", admin=True, points=3000)

    user = await auth.user_for_token(db_session, token)
    assert user is not None
    assert (user.email, user.is_admin, user.permanent_points) == ("dev@example.com", True, 3000)
    assert user.display_name is not None and user.display_name.startswith("dev")


async def test_it_reuses_the_account_and_keeps_its_nick(db_session: AsyncSession) -> None:
    nick = f"t{uuid.uuid4().hex[:8]}"  # unique: the local database may hold real nicks
    first = await provision(db_session, "again@example.com", nick=nick)
    second = await provision(db_session, "again@example.com")

    one = await auth.user_for_token(db_session, first)
    two = await auth.user_for_token(db_session, second)
    assert one is not None and two is not None
    assert one.id == two.id
    assert two.display_name == nick
    assert first != second  # every call is a new session


async def test_it_does_not_grant_admin_unless_asked(db_session: AsyncSession) -> None:
    token = await provision(db_session, "plain@example.com")
    user = await auth.user_for_token(db_session, token)
    assert user is not None and user.is_admin is False


async def test_a_bad_nick_is_rejected(db_session: AsyncSession) -> None:
    with pytest.raises(auth.InvalidNickname):
        await provision(db_session, "bad@example.com", nick="x")
