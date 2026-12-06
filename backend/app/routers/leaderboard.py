from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Category, Track
from app.schemas.leaderboard import LeaderboardEntryOut, LeaderboardOut
from app.services import leaderboard as service
from app.services.game.errors import CategoryNotFound

router = APIRouter(prefix="/api", tags=["leaderboard"])

Session = Annotated[AsyncSession, Depends(get_session)]


@router.get("/leaderboard")
async def get_leaderboard(
    session: Session,
    scope: service.Scope = service.Scope.SEASON,
    # A category slug is unique only within a track, so both are needed to filter.
    track_slug: str | None = None,
    category_slug: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> LeaderboardOut:
    if (track_slug is None) != (category_slug is None):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "track_slug and category_slug go together"
        )
    category_id = None
    if track_slug is not None and category_slug is not None:
        category_id = await session.scalar(
            select(Category.id)
            .join(Track, Track.id == Category.track_id)
            .where(Track.slug == track_slug, Category.slug == category_slug)
        )
        if category_id is None:
            raise CategoryNotFound(f"{track_slug}/{category_slug}")

    now = datetime.now(UTC)
    rows, has_more = await service.leaderboard(
        session, scope=scope, now=now, category_id=category_id, limit=limit, offset=offset
    )
    return LeaderboardOut(
        scope=scope.value,
        season=service.season_label(now) if scope == service.Scope.SEASON else None,
        entries=[
            LeaderboardEntryOut(
                rank=r.rank, display_name=r.display_name, score=r.score, finished_at=r.finished_at
            )
            for r in rows
        ],
        has_more=has_more,
        limit=limit,
        offset=offset,
    )
