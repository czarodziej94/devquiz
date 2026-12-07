from collections import Counter
from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Category
from app.schemas.me import MeReviewsOut, ReviewCategoryOut
from app.services.game.engine import DEFAULT_LOCALE, utcnow
from app.services.game.pool import QuestionPool


async def overview(
    session: AsyncSession, user_id: UUID, clock: Callable[[], datetime] = utcnow
) -> MeReviewsOut:
    """Summarize the user's Leitner state. Only still-playable (approved) questions count."""
    now = clock()
    rows = await QuestionPool(session, DEFAULT_LOCALE).review_overview(user_id)
    due = [(category_id, due_at) for _, category_id, _, due_at in rows if due_at <= now]
    upcoming = [due_at for _, _, _, due_at in rows if due_at > now]

    per_category = Counter(category_id for category_id, _ in due)
    names = {}
    if per_category:
        categories = await session.scalars(select(Category).where(Category.id.in_(per_category)))
        names = {c.id: c for c in categories}
    return MeReviewsOut(
        due_count=len(due),
        scheduled_count=len(upcoming),
        next_due_at=min(upcoming) if upcoming else None,
        categories=[
            ReviewCategoryOut(
                category_slug=names[cid].slug, category_name=names[cid].name, due_count=n
            )
            for cid, n in sorted(per_category.items(), key=lambda kv: -kv[1])
        ],
    )
