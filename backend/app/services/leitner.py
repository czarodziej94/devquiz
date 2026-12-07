"""Leitner spaced repetition: which questions a user should see again, and when.

A state row exists only after a first mistake. Rules (SPEC.md, stage 5 decisions):

- A mistake (or a timeout) always moves the question to box 1, due in 1 day.
- A correct answer moves a question up one box only if it was already due. Answering correctly
  an hour after a mistake proves nothing about long-term memory, so it must not skip the wait.
- Box 5 is the last one: a correct answer keeps it there and schedules 30 days ahead.
- A correct answer to a question without state creates nothing.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import UserQuestionState

# Days until the next review, by the box the question is in after the answer.
INTERVAL_DAYS: dict[int, int] = {1: 1, 2: 3, 3: 7, 4: 14, 5: 30}
MAX_BOX = max(INTERVAL_DAYS)


@dataclass(frozen=True)
class ReviewState:
    box: int
    due_at: datetime


def next_state(current: ReviewState | None, is_correct: bool, now: datetime) -> ReviewState | None:
    """Pure rule: the state after an answer, or ``None`` when nothing should be stored."""
    if not is_correct:
        return ReviewState(box=1, due_at=now + timedelta(days=INTERVAL_DAYS[1]))
    if current is None or current.due_at > now:
        return current  # nothing to learn from a correct answer outside the schedule
    box = min(current.box + 1, MAX_BOX)
    return ReviewState(box=box, due_at=now + timedelta(days=INTERVAL_DAYS[box]))


async def record_answer(
    session: AsyncSession, user_id: UUID, question_id: UUID, is_correct: bool, now: datetime
) -> None:
    """Apply an answer to the user's Leitner state, inside the caller's transaction."""
    if not is_correct:
        # Upsert: two games answering the same question in parallel must not fail on the
        # unique (user_id, question_id) constraint. The wrong-answer result does not depend on
        # the previous state, so "last write wins" is correct.
        new = next_state(None, False, now)
        assert new is not None
        stmt = insert(UserQuestionState).values(
            user_id=user_id, question_id=question_id, box=new.box, due_at=new.due_at
        )
        await session.execute(
            stmt.on_conflict_do_update(
                index_elements=["user_id", "question_id"],
                set_={"box": new.box, "due_at": new.due_at},
            )
        )
        return

    row = await session.scalar(
        select(UserQuestionState)
        .where(UserQuestionState.user_id == user_id, UserQuestionState.question_id == question_id)
        .with_for_update()
    )
    if row is None:
        return
    new = next_state(ReviewState(row.box, row.due_at), True, now)
    assert new is not None
    row.box, row.due_at = new.box, new.due_at
