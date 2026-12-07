from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Category, Question, QuestionTranslation, Track
from app.models.enums import QuestionStatus
from app.schemas.catalog import CategoryOut, TrackOut
from app.services import entitlements
from app.services.game.engine import DEFAULT_LOCALE
from app.services.game.errors import CategoryNotFound
from app.services.game.learning import LearningRules


async def list_tracks(session: AsyncSession) -> list[TrackOut]:
    tracks = await session.scalars(select(Track).order_by(Track.name))
    return [TrackOut(slug=t.slug, name=t.name) for t in tracks]


async def list_categories(
    session: AsyncSession, track_slug: str, user_id: UUID | None = None
) -> list[CategoryOut]:
    track = await session.scalar(select(Track).where(Track.slug == track_slug))
    if track is None:
        raise CategoryNotFound(track_slug)

    rows = await session.execute(
        select(Question.category_id, func.count())
        .join(QuestionTranslation, QuestionTranslation.question_id == Question.id)
        .where(
            Question.status == QuestionStatus.APPROVED,
            QuestionTranslation.locale == DEFAULT_LOCALE,
        )
        .group_by(Question.category_id)
    )
    counts = {category_id: n for category_id, n in rows}
    categories = await session.scalars(
        select(Category).where(Category.track_id == track.id).order_by(Category.name)
    )
    if user_id is not None:
        # Idempotent; makes a threshold lowered by an admin visible without waiting for a game.
        await entitlements.sync_points_entitlements(session, user_id)
        await session.commit()
    owned = set(await session.scalars(entitlements.owned_category_ids(user_id)))
    needed = LearningRules.total_questions
    result = []
    for c in categories:
        locked = c.is_locked_by_default and c.id not in owned
        result.append(
            CategoryOut(
                slug=c.slug,
                name=c.name,
                question_count=counts.get(c.id, 0),
                locked=locked,
                unlock_points=c.unlock_points if c.is_locked_by_default else None,
                playable=not locked and counts.get(c.id, 0) >= needed,
            )
        )

    # Available categories first, then ones still waiting for questions, then locked ones, the
    # nearest to unlock first (a category points cannot unlock goes last). The sort is stable,
    # so categories that tie keep the alphabetical order from the query.
    def order(c: CategoryOut) -> tuple[bool, bool, float]:
        threshold = float("inf") if c.unlock_points is None else float(c.unlock_points)
        return (c.locked, not c.playable, threshold if c.locked else 0.0)

    result.sort(key=order)
    return result
