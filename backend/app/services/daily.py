"""Question of the day: one question per calendar day (Warsaw time) for everyone, no login.

Stateless on purpose (no table, no migration): the question is the approved one with the
smallest ``md5(date || id)`` among open categories, and the option order is shuffled from a seed
made of the same date and id. So ``GET`` and the later answer check agree without storing
anything. Why not ``hash(date) mod N``: it would pick a different question mid-day whenever a
question is approved or retired; with the minimum-hash rule an approval changes today's pick only
if the new question happens to hash lower (about 1 in N).

Invariant (CLAUDE.md): the correct option leaves the server only in the answer response.
"""

import random
from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import Text, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Category, Question, QuestionTranslation
from app.models.enums import QuestionStatus
from app.services.game.engine import DEFAULT_LOCALE
from app.services.game.options import arrange, shuffled_order, to_canonical, to_displayed

TIMEZONE = ZoneInfo("Europe/Warsaw")


class NoDailyQuestion(Exception):
    """The bank has no approved question in an open category."""


class DailyQuestionExpired(Exception):
    """The answered question is not today's (the day rolled over while the page was open)."""


@dataclass(frozen=True)
class DailyQuestion:
    day: date
    question_id: UUID
    category_name: str
    difficulty: int
    body_md: str
    options: list[str]  # displayed order
    # Private to the server: never put these in a response before the answer.
    _order: list[int]
    _correct_index: int
    _explanation_md: str


@dataclass(frozen=True)
class DailyAnswer:
    is_correct: bool
    correct_index: int  # displayed order
    explanation_md: str


def today(now: datetime) -> date:
    return now.astimezone(TIMEZONE).date()


async def pick(session: AsyncSession, now: datetime) -> DailyQuestion:
    day = today(now)
    row = (
        await session.execute(
            select(Question, QuestionTranslation, Category.name)
            .join(QuestionTranslation, QuestionTranslation.question_id == Question.id)
            .join(Category, Category.id == Question.category_id)
            .where(
                Question.status == QuestionStatus.APPROVED,
                QuestionTranslation.locale == DEFAULT_LOCALE,
                Category.is_locked_by_default.is_(False),
            )
            .order_by(func.md5(func.concat(day.isoformat(), cast(Question.id, Text))))
            .limit(1)
        )
    ).first()
    if row is None:
        raise NoDailyQuestion()
    question, translation, category_name = row
    order = shuffled_order(random.Random(f"{day.isoformat()}:{question.id}"))
    return DailyQuestion(
        day=day,
        question_id=question.id,
        category_name=category_name,
        difficulty=question.difficulty,
        body_md=translation.body_md,
        options=arrange(translation.options, order),
        _order=order,
        _correct_index=question.correct_index,
        _explanation_md=translation.explanation_md,
    )


async def check(
    session: AsyncSession, now: datetime, question_id: UUID, chosen_index: int
) -> DailyAnswer:
    daily = await pick(session, now)
    if daily.question_id != question_id:
        raise DailyQuestionExpired()
    return DailyAnswer(
        is_correct=to_canonical(daily._order, chosen_index) == daily._correct_index,
        correct_index=to_displayed(daily._order, daily._correct_index),
        explanation_md=daily._explanation_md,
    )
