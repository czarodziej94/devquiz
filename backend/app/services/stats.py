"""Per-user statistics: accuracy per category and recent game history."""

from uuid import UUID

from sqlalchemy import Integer, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Category, GameAnswer, GameSession, Question
from app.models.enums import GameMode
from app.schemas.me import CategoryStatOut, GameHistoryItemOut, MeStatsOut

HISTORY_LIMIT = 50


def _correct_sum():  # noqa: ANN202
    return func.coalesce(func.sum(case((GameAnswer.is_correct.is_(True), 1), else_=0)), 0)


async def user_stats(session: AsyncSession, user_id: UUID) -> MeStatsOut:
    rows = await session.execute(
        select(
            Category.slug,
            Category.name,
            func.count(GameAnswer.id),
            _correct_sum().cast(Integer),
        )
        .select_from(GameAnswer)
        .join(GameSession, GameSession.id == GameAnswer.session_id)
        .join(Question, Question.id == GameAnswer.question_id)
        .join(Category, Category.id == Question.category_id)
        .where(GameSession.user_id == user_id, GameAnswer.answered_at.is_not(None))
        .group_by(Category.slug, Category.name)
        .order_by(Category.name)
    )
    categories = [
        CategoryStatOut(
            category_slug=slug,
            category_name=name,
            answered=answered,
            correct=correct,
            accuracy=round(correct / answered, 4) if answered else 0.0,
        )
        for slug, name, answered, correct in rows
    ]

    games = await session.execute(
        select(
            GameSession,
            Category.name,
            func.count(GameAnswer.id).filter(GameAnswer.answered_at.is_not(None)),
            _correct_sum().cast(Integer),
        )
        .outerjoin(Category, Category.id == GameSession.category_id)
        .outerjoin(GameAnswer, GameAnswer.session_id == GameSession.id)
        .where(GameSession.user_id == user_id)
        .group_by(GameSession.id, Category.name)
        .order_by(GameSession.created_at.desc())
        .limit(HISTORY_LIMIT)
    )
    history = [
        GameHistoryItemOut(
            id=g.id,
            mode=GameMode(g.mode),
            status=g.status,  # type: ignore[arg-type]
            category_name=category_name,
            answered=answered,
            correct=correct,
            score=g.score if g.mode == GameMode.LADDER else None,
            created_at=g.created_at,
            finished_at=g.finished_at,
        )
        for g, category_name, answered, correct in games
    ]
    return MeStatsOut(categories=categories, games=history)
