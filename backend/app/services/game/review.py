from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from app.models.enums import GameMode, SessionStatus
from app.services.game.errors import NotEnoughQuestions
from app.services.game.pool import QuestionPool
from app.services.game.rules import AnsweredTurn, Outcome, PickContext, Turn, Verdict

MAX_REVIEW_QUESTIONS = 10


class ReviewRules:
    """Review mode: the questions that are due, oldest first. No time limit, no points.

    The size is not a constant (a player with 3 due questions reviews 3), so an instance is
    built per game with the size stored at start in ``game_sessions.total_questions``.
    """

    mode = GameMode.REVIEW

    def __init__(self, total_questions: int) -> None:
        self.total_questions = total_questions

    async def validate_start(self, pool: QuestionPool, category_id: UUID | None) -> None:
        # Starting needs the user and the clock, so the engine plans a review itself
        # (``plan_size``); nothing to validate here.
        return None

    @staticmethod
    async def plan_size(pool: QuestionPool, user_id: UUID, now: datetime) -> int:
        """How many questions a review started now would contain (0 = nothing is due)."""
        due = await pool.due_for_review(user_id, now, limit=MAX_REVIEW_QUESTIONS)
        return len(due)

    async def pick_question(self, ctx: PickContext) -> UUID:
        assert ctx.user_id is not None
        due = await ctx.pool.due_for_review(ctx.user_id, ctx.now, ctx.used_ids)
        if not due:
            # e.g. a question was retired in the middle of the review
            raise NotEnoughQuestions("no due questions left for this review")
        return due[0]

    def judge(self, turn: Turn, chosen_canonical: int, now: datetime) -> Verdict:
        return Verdict(is_correct=chosen_canonical == turn.correct_index)

    def evaluate(self, history: Sequence[AnsweredTurn]) -> Outcome:
        finished = len(history) >= self.total_questions
        return Outcome(status=SessionStatus.FINISHED if finished else SessionStatus.ACTIVE, score=0)
