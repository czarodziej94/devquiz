"""Question reports submitted by players. Handling them (admin) lives in a later task."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import GameAnswer, GameSession, QuestionReport
from app.models.enums import ReportReason, ReportStatus


class ReportError(Exception):
    """Base class for report errors; the router maps them to HTTP statuses."""


class QuestionNotReportable(ReportError):
    """Unknown question, or one this user was never served (deliberately indistinguishable)."""


class ReportAlreadyOpen(ReportError):
    """The user already has an open report for this question."""


async def create_report(
    session: AsyncSession,
    user_id: UUID,
    question_id: UUID,
    reason: ReportReason,
    comment: str | None,
) -> QuestionReport:
    """Store a report. Only questions the user was served can be reported, in any game status.

    A retired question stays reportable by whoever saw it: the report may be why it was retired.
    """
    seen = await session.scalar(
        select(GameAnswer.id)
        .join(GameSession, GameSession.id == GameAnswer.session_id)
        .where(GameSession.user_id == user_id, GameAnswer.question_id == question_id)
        .limit(1)
    )
    if seen is None:
        raise QuestionNotReportable()

    report = QuestionReport(
        question_id=question_id,
        user_id=user_id,
        reason=reason,
        comment=comment,
        status=ReportStatus.OPEN,
    )
    try:
        # The partial unique index (one open report per user and question) is the real guard
        # against double clicks and parallel requests; a savepoint keeps the session usable.
        async with session.begin_nested():
            session.add(report)
            await session.flush()
    except IntegrityError:
        raise ReportAlreadyOpen() from None
    await session.commit()
    return report
