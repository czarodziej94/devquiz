"""Ladder (ranked) mode rules, SPEC.md section 4.

Pure decisions only: no I/O except reading questions through ``QuestionPool``. The engine owns
transactions, locking and the server clock; these rules only receive ``now`` as an argument, so
every time-dependent decision is testable with a fake clock.
"""

import random
from collections.abc import Sequence
from datetime import datetime, timedelta
from uuid import UUID

from app.models.enums import GameMode, SessionStatus
from app.services.game.errors import NotEnoughQuestions
from app.services.game.pool import QuestionPool
from app.services.game.rules import AnsweredTurn, Outcome, PickContext, Turn, Verdict

TOTAL_QUESTIONS = 12
POINTS_PER_STEP = 100
# After answering this many questions correctly the score is guaranteed, even after a mistake.
CHECKPOINTS = (4, 8)
# Network slack on top of ``questions.time_limit_s``; the client never sends a time.
TIME_TOLERANCE = timedelta(seconds=2)
# Questions the player was served within this window are drawn last.
SEEN_WINDOW = timedelta(days=30)
# (last position of the band, target difficulty); positions 1-2 are easy, 11-12 are hardest.
DIFFICULTY_BANDS = ((2, 1), (4, 2), (7, 3), (10, 4), (TOTAL_QUESTIONS, 5))


def score_after(correct_count: int) -> int:
    """Points after answering ``correct_count`` questions correctly: 100 * (1 + 2 + ... + n)."""
    return POINTS_PER_STEP * correct_count * (correct_count + 1) // 2


def guaranteed_score(correct_count: int) -> int:
    """What the player keeps after a mistake: the score at the last checkpoint reached."""
    reached = [c for c in CHECKPOINTS if c <= correct_count]
    return score_after(max(reached)) if reached else 0


def difficulty_for(position: int) -> int:
    for last_position, difficulty in DIFFICULTY_BANDS:
        if position <= last_position:
            return difficulty
    return DIFFICULTY_BANDS[-1][1]


def deadline(turn: Turn) -> datetime:
    """The last moment an answer is still accepted for this served question."""
    return turn.served_at + timedelta(seconds=turn.time_limit_s) + TIME_TOLERANCE


def _correct_run(history: Sequence[AnsweredTurn]) -> int:
    """Number of correct answers before the first mistake."""
    count = 0
    for answered in history:
        if not answered.is_correct:
            break
        count += 1
    return count


class LadderRules:
    mode = GameMode.LADDER
    total_questions = TOTAL_QUESTIONS

    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng or random.Random()

    async def validate_start(self, pool: QuestionPool, category_id: UUID | None) -> None:
        if await pool.count(category_id) < self.total_questions:
            raise NotEnoughQuestions("not enough approved questions for a ladder")

    async def pick_question(self, ctx: PickContext) -> UUID:
        """Closest difficulty to the position's target, never-recently-seen questions first.

        "Recently seen" outranks difficulty: SPEC.md says such questions are drawn last. When the
        band is empty the nearest difficulty is used, so a thin pool never breaks a running game.
        """
        candidates = await ctx.pool.candidates_with_difficulty(ctx.category_id, ctx.used_ids)
        if not candidates:
            raise NotEnoughQuestions("no approved questions left for this game")
        seen: frozenset[UUID] = frozenset()
        if ctx.user_id is not None:
            seen = await ctx.pool.seen_since(ctx.user_id, ctx.now - SEEN_WINDOW)
        target = difficulty_for(ctx.position)

        def rank(candidate: tuple[UUID, int]) -> tuple[bool, int]:
            question_id, difficulty = candidate
            return (question_id in seen, abs(difficulty - target))

        best = min(rank(c) for c in candidates)
        return self._rng.choice([qid for qid, d in candidates if rank((qid, d)) == best])

    def judge(self, turn: Turn, chosen_canonical: int, now: datetime) -> Verdict:
        """Correct only if the right option was chosen in time (``now`` is the server clock)."""
        in_time = now <= deadline(turn)
        return Verdict(is_correct=in_time and chosen_canonical == turn.correct_index)

    def evaluate(self, history: Sequence[AnsweredTurn]) -> Outcome:
        correct = _correct_run(history)
        if len(history) > correct:  # a mistake or a timeout ends the game
            return Outcome(SessionStatus.FINISHED, guaranteed_score(correct))
        if correct >= self.total_questions:
            return Outcome(SessionStatus.FINISHED, score_after(correct))
        return Outcome(SessionStatus.ACTIVE, score_after(correct))

    def resign_score(self, history: Sequence[AnsweredTurn]) -> int:
        """Resigning keeps everything earned so far."""
        return score_after(_correct_run(history))
