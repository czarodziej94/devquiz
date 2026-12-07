"""Shared FastAPI dependencies: the current user and the Origin check."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import User
from app.services import auth, user_session
from app.services.game.engine import utcnow


async def optional_user(
    request: Request, session: Annotated[AsyncSession, Depends(get_session)]
) -> User | None:
    token = user_session.token_from_request(request)
    if token is None:
        return None
    return await auth.user_for_token(session, token)


async def current_user(user: Annotated[User | None, Depends(optional_user)]) -> User:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="NotAuthenticated")
    return user


async def admin_user(user: Annotated[User, Depends(current_user)]) -> User:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="NotAdmin")
    return user


def get_clock() -> Callable[[], datetime]:
    """The server clock as a dependency, so tests can replace it."""
    return utcnow


Clock = Annotated[Callable[[], datetime], Depends(get_clock)]
CurrentUser = Annotated[User, Depends(current_user)]
OptionalUser = Annotated[User | None, Depends(optional_user)]
