"""Usage: python -m app.cli.dev_login <email> [--admin] [--points N] [--nick NICK]

LOCAL DEVELOPMENT ONLY. Local setups usually have no OAuth apps, so there is no way to log in;
this creates (or reuses) an account and prints a session token for the ``dq_session`` cookie.
It refuses to run unless ENV=local and the database is on this machine, so it cannot be pointed
at production by accident. There is deliberately no HTTP endpoint for this: a CLI adds no
attack surface to the deployed app.
"""

import argparse
import asyncio
import secrets
import sys
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db import get_engine, get_sessionmaker
from app.models import User
from app.services import auth

LOCAL_DB_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "postgres"})


class NotLocal(Exception):
    """The environment is not a local development one."""


def assert_local(settings: Settings) -> None:
    if settings.env != "local":
        raise NotLocal(f"ENV is {settings.env!r}, this command only runs with ENV=local")
    host = urlparse(settings.database_url).hostname
    if host not in LOCAL_DB_HOSTS:
        raise NotLocal(f"database host {host!r} is not on this machine")


async def provision(
    session: AsyncSession,
    email: str,
    *,
    admin: bool = False,
    points: int | None = None,
    nick: str | None = None,
) -> str:
    """Get or create the account, apply the options, and return a fresh session token."""
    email = email.strip().lower()
    user = await session.scalar(select(User).where(func.lower(User.email) == email))
    if user is None:
        user = User(email=email)
        session.add(user)
        await session.flush()
    if user.display_name is None or nick is not None:
        await auth.set_display_name(session, user, nick or f"dev{secrets.token_hex(3)}")
    if admin:
        user.is_admin = True
    if points is not None:
        user.permanent_points = points
    return await auth.create_session(session, user)


async def run(args: argparse.Namespace) -> int:
    try:
        assert_local(get_settings())
        async with get_sessionmaker()() as session, session.begin():
            token = await provision(
                session, args.email, admin=args.admin, points=args.points, nick=args.nick
            )
    except NotLocal as exc:
        print(f"Refusing to run: {exc}.", file=sys.stderr)
        return 2
    except auth.InvalidNickname:
        print("Invalid nick: 3-20 characters, letters, digits, _ and -.", file=sys.stderr)
        return 1
    except auth.NicknameTaken:
        print("That nick is already taken.", file=sys.stderr)
        return 1
    finally:
        await get_engine().dispose()
    print(token)
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument("--admin", action="store_true", help="grant the admin flag")
    parser.add_argument("--points", type=int, help="set permanent points (to test unlocks)")
    parser.add_argument("--nick", help="set the public nick (random if the account has none)")
    args = parser.parse_args()
    if args.points is not None and args.points < 0:
        parser.error("--points must not be negative")
    sys.exit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
