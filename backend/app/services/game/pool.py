from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import GameAnswer, GameSession, Question, QuestionTranslation
from app.models.enums import QuestionStatus


class QuestionPool:
    """The only door through which rules read questions. Serves ``approved`` questions only."""

    def __init__(self, session: AsyncSession, locale: str) -> None:
        self._session = session
        self._locale = locale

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
            stmt = stmt.where(Question.category_id == category_id)
        return stmt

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
