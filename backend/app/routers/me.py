from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import Clock, CurrentUser
from app.ratelimit import limit
from app.schemas.me import MeOut, MePatch, MeReviewsOut, MeStatsOut
from app.services import account, auth, reviews, stats, user_session

router = APIRouter(prefix="/api/me", tags=["me"])

Db = Annotated[AsyncSession, Depends(get_session)]


def me_out(user) -> MeOut:  # noqa: ANN001
    return MeOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        is_admin=user.is_admin,
        permanent_points=user.permanent_points,
    )


@router.get("")
async def get_me(user: CurrentUser) -> MeOut:
    return me_out(user)


@router.patch("", dependencies=[Depends(limit("profile_write"))])
async def patch_me(body: MePatch, user: CurrentUser, session: Db) -> MeOut:
    try:
        await auth.set_display_name(session, user, body.display_name)
    except auth.InvalidNickname as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail="InvalidNickname"
        ) from exc
    except auth.NicknameNotAllowed as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail="NicknameNotAllowed"
        ) from exc
    except auth.NicknameTaken as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="NicknameTaken") from exc
    await session.commit()
    return me_out(user)


@router.get("/stats")
async def get_stats(user: CurrentUser, session: Db) -> MeStatsOut:
    return await stats.user_stats(session, user.id)


@router.get("/reviews")
async def get_reviews(user: CurrentUser, session: Db, clock: Clock) -> MeReviewsOut:
    return await reviews.overview(session, user.id, clock)


@router.delete(
    "", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(limit("profile_write"))]
)
async def delete_me(user: CurrentUser, session: Db) -> Response:
    """Erase the account (anonymize it, see ``services.account``). Irreversible."""
    await account.anonymize_user(session, user)
    await session.commit()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    user_session.clear_cookie(response)
    return response
