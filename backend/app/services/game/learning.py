import random
from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from app.models.enums import GameMode, SessionStatus
from app.services.game.errors import NotEnoughQuestions
from app.services.game.pool import QuestionPool
from app.services.game.rules import AnsweredTurn, Outcome, PickContext, Turn, Verdict


class LearningRules:
    """Learning mode: 10 random questions, no time limit, mistakes never end the game, no points."""

    mode = GameMode.LEARNING
    total_questions = 10

    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng or random.Random()

    async def validate_start(self, pool: QuestionPool, category_id: UUID | None) -> None:
        if category_id is None:
            raise NotEnoughQuestions("learning mode requires a category")
        if await pool.count(category_id) < self.total_questions:
            raise NotEnoughQuestions("not enough approved questions in this category")

    async def pick_question(self, ctx: PickContext) -> UUID:
        candidates = await ctx.pool.candidates(ctx.category_id, ctx.used_ids)
        if not candidates:
            raise NotEnoughQuestions("no approved questions left for this game")
        return self._rng.choice(candidates)

    def judge(self, turn: Turn, chosen_canonical: int, now: datetime) -> Verdict:
        return Verdict(is_correct=chosen_canonical == turn.correct_index)

    def evaluate(self, history: Sequence[AnsweredTurn]) -> Outcome:
        finished = len(history) >= self.total_questions
        return Outcome(
            status=SessionStatus.FINISHED if finished else SessionStatus.ACTIVE,
            score=0,
        )
