from datetime import datetime
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Category,
    GameAnswer,
    GameSession,
    Question,
    QuestionTranslation,
    UserQuestionState,
)
from app.models.enums import QuestionStatus
from app.services.entitlements import owned_category_ids


class QuestionPool:
    """The only door through which rules read questions. Serves ``approved`` questions only."""

    def __init__(self, session: AsyncSession, locale: str, user_id: UUID | None = None) -> None:
        self._session = session
        self._locale = locale
        self._user_id = user_id

    def for_user(self, user_id: UUID | None) -> "QuestionPool":
        """A pool that serves only what this user may play. Rules always get a user-bound pool."""
        return QuestionPool(self._session, self._locale, user_id)

    def _base(self, category_id: UUID | None):  # noqa: ANN202
        stmt = (
            select(Question.id)
            .join(QuestionTranslation, QuestionTranslation.question_id == Question.id)
            .where(
                Question.status == QuestionStatus.APPROVED,
                QuestionTranslation.locale == self._locale,
            )
        )
        if category_id is not None:
            # Access to one explicit category is checked when the game starts.
            return stmt.where(Question.category_id == category_id)
        # Mixed games draw from every category the player may enter: locked ones only with an
        # entitlement (anonymous players have none).
        return stmt.join(Category, Category.id == Question.category_id).where(
            or_(
                Category.is_locked_by_default.is_(False),
                Category.id.in_(owned_category_ids(self._user_id)),
            )
        )

    async def count(self, category_id: UUID | None) -> int:
        stmt = select(func.count()).select_from(self._base(category_id).subquery())
        return await self._session.scalar(stmt) or 0

    async def candidates(self, category_id: UUID | None, exclude: frozenset[UUID]) -> list[UUID]:
        stmt = self._base(category_id)
        if exclude:
            stmt = stmt.where(Question.id.not_in(exclude))
        return list(await self._session.scalars(stmt))

    async def candidates_with_difficulty(
        self, category_id: UUID | None, exclude: frozenset[UUID]
    ) -> list[tuple[UUID, int]]:
        """Approved questions as ``(id, difficulty)``, for modes that pick by difficulty."""
        stmt = self._base(category_id).add_columns(Question.difficulty)
        if exclude:
            stmt = stmt.where(Question.id.not_in(exclude))
        return [(row.id, row.difficulty) for row in await self._session.execute(stmt)]

    async def seen_since(self, user_id: UUID, since: datetime) -> frozenset[UUID]:
        """Questions served to this user (in any game, answered or not) since ``since``."""
        stmt = (
            select(GameAnswer.question_id)
            .join(GameSession, GameSession.id == GameAnswer.session_id)
            .where(GameSession.user_id == user_id, GameAnswer.served_at >= since)
        )
        return frozenset(await self._session.scalars(stmt))

    def _tracked(self, user_id: UUID):  # noqa: ANN202
        """The user's Leitner rows restricted to questions that are still playable."""
        return (
            select(UserQuestionState)
            .join(Question, Question.id == UserQuestionState.question_id)
            .join(QuestionTranslation, QuestionTranslation.question_id == Question.id)
            .where(
                UserQuestionState.user_id == user_id,
                Question.status == QuestionStatus.APPROVED,
                QuestionTranslation.locale == self._locale,
            )
        )

    async def due_for_review(
        self, user_id: UUID, now: datetime, exclude: frozenset[UUID] = frozenset(), limit: int = 1
    ) -> list[UUID]:
        """Question ids due for review, oldest due date first. Retired questions never appear."""
        stmt = (
            self._tracked(user_id)
            .where(UserQuestionState.due_at <= now)
            .order_by(UserQuestionState.due_at, UserQuestionState.question_id)
            .limit(limit)
        )
        if exclude:
            stmt = stmt.where(UserQuestionState.question_id.not_in(exclude))
        return [row.question_id for row in await self._session.scalars(stmt)]

    async def review_overview(self, user_id: UUID) -> list[tuple[UUID, UUID, int, datetime]]:
        """``(question_id, category_id, box, due_at)`` for all of the user's tracked questions."""
        stmt = self._tracked(user_id).add_columns(Question.category_id)
        rows = await self._session.execute(stmt)
        return [(r[0].question_id, r.category_id, r[0].box, r[0].due_at) for r in rows]
