"""Accounts and login sessions: user lookup/creation from an OAuth profile, sessions, nicks.

Security rules (SPEC.md, section 7 and stage 3 decisions):
- an OAuth identity is matched by (provider, provider_user_id) first;
- an existing account is linked by e-mail only when the provider verified that address;
- an account is never created from an unverified address.
"""

import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import GameSession, OAuthAccount, User, UserSession
from app.services import nicknames

SESSION_TTL = timedelta(days=30)
NICK_RE = re.compile(r"^[\w-]{3,20}$")


class AuthError(Exception):
    """Base class; the router maps subclasses to stable error codes."""


class EmailNotVerified(AuthError):
    pass


class AccountDeleted(AuthError):
    pass


class InvalidNickname(AuthError):
    pass


class NicknameTaken(AuthError):
    pass


class NicknameNotAllowed(AuthError):
    pass


@dataclass(frozen=True)
class ProviderProfile:
    provider: str
    provider_user_id: str
    email: str | None
    email_verified: bool


def utcnow() -> datetime:
    return datetime.now(UTC)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def login_or_create(session: AsyncSession, profile: ProviderProfile) -> User:
    account = await session.scalar(
        select(OAuthAccount).where(
            OAuthAccount.provider == profile.provider,
            OAuthAccount.provider_user_id == profile.provider_user_id,
        )
    )
    if account is not None:
        user = await session.get_one(User, account.user_id)
        if user.deleted_at is not None:
            raise AccountDeleted()
        return user

    # A new identity: it needs a verified address before it may create or join an account.
    if not profile.email or not profile.email_verified:
        raise EmailNotVerified()
    email = profile.email.strip().lower()

    user = await session.scalar(select(User).where(User.email == email))
    if user is not None and user.deleted_at is not None:
        raise AccountDeleted()
    if user is None:
        user = User(email=email)
        session.add(user)
        await session.flush()
    session.add(
        OAuthAccount(
            user_id=user.id,
            provider=profile.provider,
            provider_user_id=profile.provider_user_id,
        )
    )
    await session.flush()
    return user


async def create_session(session: AsyncSession, user: User) -> str:
    """Create a login session and return the raw token for the cookie (only its hash is kept)."""
    token = secrets.token_urlsafe(32)
    session.add(
        UserSession(
            user_id=user.id, token_hash=hash_token(token), expires_at=utcnow() + SESSION_TTL
        )
    )
    await session.flush()
    return token


async def user_for_token(session: AsyncSession, token: str) -> User | None:
    return await session.scalar(
        select(User)
        .join(UserSession, UserSession.user_id == User.id)
        .where(
            UserSession.token_hash == hash_token(token),
            UserSession.expires_at > utcnow(),
            User.deleted_at.is_(None),
        )
    )


async def revoke_session(session: AsyncSession, token: str) -> None:
    row = await session.scalar(
        select(UserSession).where(UserSession.token_hash == hash_token(token))
    )
    if row is not None:
        await session.delete(row)
        await session.flush()


async def claim_anonymous_games(session: AsyncSession, user: User, anon_token: str) -> int:
    """Attach the games of an anonymous browser to the account; returns how many moved."""
    result = await session.execute(
        update(GameSession)
        .where(
            GameSession.owner_token_hash == hash_token(anon_token),
            GameSession.user_id.is_(None),
        )
        .values(user_id=user.id, owner_token_hash=None)
    )
    return result.rowcount  # type: ignore[attr-defined, no-any-return]


async def set_display_name(session: AsyncSession, user: User, nick: str) -> User:
    nick = nick.strip()
    if not NICK_RE.fullmatch(nick):
        raise InvalidNickname()
    if not nicknames.is_allowed(nick):
        raise NicknameNotAllowed()
    taken = await session.scalar(
        select(User.id).where(func.lower(User.display_name) == nick.lower(), User.id != user.id)
    )
    if taken is not None:
        raise NicknameTaken()
    user.display_name = nick
    try:
        await session.flush()
    except IntegrityError as exc:  # lost a race against the unique index
        await session.rollback()
        raise NicknameTaken() from exc
    return user
