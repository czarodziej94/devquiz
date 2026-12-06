"""Game rules interface (strategy). One implementation per game mode.

The engine (``engine.py``) does all I/O and transactions. Rules are pure decisions: they get
plain data and return plain data, and reach the database only through ``QuestionPool``.
That is what lets ``LadderRules`` (stage 4) be added without touching the engine's
question/answer flow.

Known extension point, intentionally NOT designed yet: lifelines and resign are actions
outside "answer a question". They will be added in stage 4 as an additive method on this
protocol plus new engine entry points; the answer flow stays unchanged.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.models.enums import GameMode, SessionStatus
from app.services.game.pool import QuestionPool


@dataclass(frozen=True)
class PickContext:
    position: int
    category_id: UUID | None
    used_ids: frozenset[UUID]
    user_id: UUID | None
    pool: QuestionPool
    now: datetime


@dataclass(frozen=True)
class Turn:
    """A served question. Internal only: carries ``correct_index``, never serialize it."""

    position: int
    difficulty: int
    time_limit_s: int
    served_at: datetime
    correct_index: int


@dataclass(frozen=True)
class Verdict:
    is_correct: bool


@dataclass(frozen=True)
class AnsweredTurn:
    turn: Turn
    answered_at: datetime
    is_correct: bool


@dataclass(frozen=True)
class Outcome:
    status: SessionStatus
    score: int


class GameRules(Protocol):
    mode: GameMode
    total_questions: int

    async def validate_start(self, pool: QuestionPool, category_id: UUID | None) -> None:
        """Raise a ``GameError`` if a game cannot be started with this pool."""
        ...

    async def pick_question(self, ctx: PickContext) -> UUID:
        """Choose the question id for ``ctx.position``."""
        ...

    def judge(self, turn: Turn, chosen_canonical: int, now: datetime) -> Verdict:
        """Decide correctness. ``now`` comes from the server clock (ladder: time limit)."""
        ...

    def evaluate(self, history: Sequence[AnsweredTurn]) -> Outcome:
        """Session status and score as a pure function of the whole answered history."""
        ...
