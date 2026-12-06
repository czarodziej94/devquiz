"""Usage: python -m app.cli.make_admin <email> [--revoke]

Grants (or revokes) the admin flag for an existing account. The user must have logged in once,
so the account exists; there is deliberately no way to become admin from the web UI.
"""

import argparse
import asyncio
import sys

from sqlalchemy import select

from app.db import get_engine, get_sessionmaker
from app.models import User


async def run(email: str, *, grant: bool) -> int:
    async with get_sessionmaker()() as session, session.begin():
        user = await session.scalar(select(User).where(User.email == email.strip().lower()))
        if user is None:
            print(f"No account with e-mail {email!r}; log in once first.", file=sys.stderr)
            return 1
        user.is_admin = grant
    await get_engine().dispose()
    print(f"is_admin={grant} for {email}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument("--revoke", action="store_true")
    args = parser.parse_args()
    sys.exit(asyncio.run(run(args.email, grant=not args.revoke)))


if __name__ == "__main__":
    main()
