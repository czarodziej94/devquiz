"""Access to locked categories (SPEC.md, section 4 and the stage 5 decisions).

A category is locked when ``is_locked_by_default`` is set. A user gets in through an
``entitlements`` row. Rows with ``source='points'`` are granted once the user's permanent points
reach the category's ``unlock_points``; permanent points are a threshold, never spent. Other
sources (``purchase``, ``promo``) are written by other code paths, and the check here treats all
sources alike, which is the point of keeping the source in the row.
"""

import uuid
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Category, Entitlement, User
from app.models.enums import EntitlementResource, EntitlementSource
from app.services.game.errors import CategoryLocked


def owned_category_ids(user_id: UUID | None):  # noqa: ANN201
    """Subquery of category ids the user is entitled to (empty for anonymous players)."""
    if user_id is None:
        return select(Entitlement.resource_id).where(False)  # noqa: FBT003
    return select(Entitlement.resource_id).where(
        Entitlement.user_id == user_id,
        Entitlement.resource_type == EntitlementResource.CATEGORY,
    )


async def sync_points_entitlements(session: AsyncSession, user_id: UUID) -> None:
    """Grant every locked category whose threshold the user's permanent points have reached.

    Idempotent (``ON CONFLICT DO NOTHING``), so it is safe to call whenever the answer to
    "may this user enter?" matters: after a ladder ends, before a start, when listing the
    catalog. That also covers an admin lowering a threshold later.
    """
    points = await session.scalar(select(User.permanent_points).where(User.id == user_id))
    if points is None:
        return
    reachable = await session.scalars(
        select(Category.id).where(
            Category.is_locked_by_default.is_(True),
            Category.unlock_points.is_not(None),
            Category.unlock_points <= points,
        )
    )
    rows = [
        {
            "id": uuid.uuid4(),
            "user_id": user_id,
            "resource_type": EntitlementResource.CATEGORY,
            "resource_id": category_id,
            "source": EntitlementSource.POINTS,
        }
        for category_id in reachable
    ]
    if rows:
        await session.execute(
            insert(Entitlement)
            .values(rows)
            .on_conflict_do_nothing(index_elements=["user_id", "resource_type", "resource_id"])
        )


async def has_category_access(
    session: AsyncSession, user_id: UUID | None, category: Category
) -> bool:
    if not category.is_locked_by_default:
        return True
    if user_id is None:
        return False
    owned = await session.scalar(
        select(Entitlement.id).where(
            Entitlement.user_id == user_id,
            Entitlement.resource_type == EntitlementResource.CATEGORY,
            Entitlement.resource_id == category.id,
        )
    )
    return owned is not None


async def require_category_access(
    session: AsyncSession, user_id: UUID | None, category: Category
) -> None:
    """Raise ``CategoryLocked`` unless the user may play in this category."""
    if user_id is not None and category.is_locked_by_default:
        await sync_points_entitlements(session, user_id)
    if not await has_category_access(session, user_id, category):
        raise CategoryLocked(category.unlock_points)
