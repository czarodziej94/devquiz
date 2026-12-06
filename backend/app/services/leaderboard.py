"""Ranking read model: each player's best finished ladder game, season or all-time.

One query over ``game_sessions`` (no cache, no separate table; SPEC.md section 3). Ordering is
total and stable so pages never overlap or skip: score descending, then who reached it first,
then user id as a last tiebreaker.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import Select, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import GameSession, User
from app.models.enums import GameMode, SessionStatus

# Seasons are calendar months in the players' time zone: a game finished at 00:30 on the 1st
# belongs to the new month, not to the previous one as it would by UTC.
SEASON_TZ = ZoneInfo("Europe/Warsaw")


class Scope(StrEnum):
    SEASON = "season"
    ALL_TIME = "all_time"


@dataclass(frozen=True)
class LeaderboardRow:
    rank: int
    display_name: str
    score: int
    finished_at: datetime


def season_bounds(now: datetime) -> tuple[datetime, datetime]:
    """Half-open UTC range ``[start, end)`` of the calendar month that contains ``now``."""
    local = now.astimezone(SEASON_TZ)
    start = datetime(local.year, local.month, 1, tzinfo=SEASON_TZ)
    next_year, next_month = (
        (local.year + 1, 1) if local.month == 12 else (local.year, local.month + 1)
    )
    end = datetime(next_year, next_month, 1, tzinfo=SEASON_TZ)
    return start.astimezone(UTC), end.astimezone(UTC)


def season_label(now: datetime) -> str:
    local = now.astimezone(SEASON_TZ)
    return f"{local.year}-{local.month:02d}"


def leaderboard_query(
    *, scope: Scope, now: datetime, category_id: UUID | None, limit: int, offset: int
) -> Select:  # type: ignore[type-arg]
    """The ranking query; ``limit + 1`` rows are requested to learn whether a next page exists."""
    # A range on the raw column (never ``date_trunc(finished_at)``) keeps the index usable.
    conditions = [
        GameSession.mode == GameMode.LADDER,
        GameSession.status == SessionStatus.FINISHED,
        GameSession.score > 0,
        User.deleted_at.is_(None),
        User.display_name.is_not(None),
    ]
    if scope == Scope.SEASON:
        start, end = season_bounds(now)
        conditions += [GameSession.finished_at >= start, GameSession.finished_at < end]
    if category_id is not None:
        conditions.append(GameSession.category_id == category_id)

    best = (
        select(
            GameSession.user_id.label("user_id"),
            GameSession.score.label("score"),
            GameSession.finished_at.label("finished_at"),
        )
        .join(User, User.id == GameSession.user_id)
        .where(*conditions)
        .ext(distinct_on(GameSession.user_id))
        .order_by(GameSession.user_id, GameSession.score.desc(), GameSession.finished_at)
        .subquery("best")
    )
    return (
        select(User.display_name, best.c.score, best.c.finished_at)
        .join(User, User.id == best.c.user_id)
        .order_by(best.c.score.desc(), best.c.finished_at, best.c.user_id)
        .limit(limit + 1)
        .offset(offset)
    )


async def leaderboard(
    session: AsyncSession,
    *,
    scope: Scope,
    now: datetime,
    category_id: UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[LeaderboardRow], bool]:
    """Return the requested page and whether more rows follow it."""
    stmt = leaderboard_query(
        scope=scope, now=now, category_id=category_id, limit=limit, offset=offset
    )
    rows = (await session.execute(stmt)).all()
    page = rows[:limit]
    return (
        [
            LeaderboardRow(offset + i + 1, name, score, finished_at)
            for i, (name, score, finished_at) in enumerate(page)
        ],
        len(rows) > limit,
    )
