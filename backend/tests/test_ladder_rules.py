import random
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from app.models.enums import SessionStatus
from app.services.game.errors import NotEnoughQuestions
from app.services.game.ladder import (
    LadderRules,
    deadline,
    difficulty_for,
    guaranteed_score,
    score_after,
)
from app.services.game.rules import AnsweredTurn, PickContext, Turn

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
USER = uuid4()


def turn(position: int = 1, *, time_limit_s: int = 30, correct_index: int = 2) -> Turn:
    return Turn(
        position=position,
        difficulty=1,
        time_limit_s=time_limit_s,
        served_at=NOW,
        correct_index=correct_index,
    )


def history(correct: int, *, then_wrong: bool = False) -> list[AnsweredTurn]:
    rows = [AnsweredTurn(turn(i), NOW, True) for i in range(1, correct + 1)]
    if then_wrong:
        rows.append(AnsweredTurn(turn(correct + 1), NOW, False))
    return rows


# --- scoring -------------------------------------------------------------------------------


def test_full_ladder_is_7800_points() -> None:
    assert score_after(12) == 7800 == sum(100 * n for n in range(1, 13))


@pytest.mark.parametrize(("correct", "score"), [(0, 0), (1, 100), (2, 300), (4, 1000), (8, 3600)])
def test_score_is_the_sum_of_100_times_n(correct: int, score: int) -> None:
    assert score_after(correct) == score


@pytest.mark.parametrize(
    ("correct", "kept"),
    [(0, 0), (3, 0), (4, 1000), (7, 1000), (8, 3600), (11, 3600)],
)
def test_a_mistake_drops_the_score_to_the_last_checkpoint(correct: int, kept: int) -> None:
    assert guaranteed_score(correct) == kept
    outcome = LadderRules().evaluate(history(correct, then_wrong=True))
    assert outcome.status == SessionStatus.FINISHED
    assert outcome.score == kept


def test_resigning_keeps_everything_earned() -> None:
    assert LadderRules().resign_score(history(7)) == 2800
    assert LadderRules().resign_score([]) == 0


# --- game end ------------------------------------------------------------------------------


def test_game_stays_active_while_answers_are_correct() -> None:
    outcome = LadderRules().evaluate(history(11))
    assert outcome.status == SessionStatus.ACTIVE
    assert outcome.score == score_after(11)


def test_twelve_correct_answers_finish_with_the_full_score() -> None:
    outcome = LadderRules().evaluate(history(12))
    assert outcome.status == SessionStatus.FINISHED
    assert outcome.score == 7800


def test_a_new_game_has_no_points() -> None:
    outcome = LadderRules().evaluate([])
    assert outcome.status == SessionStatus.ACTIVE
    assert outcome.score == 0


# --- time limit ----------------------------------------------------------------------------


def test_deadline_is_limit_plus_two_seconds_tolerance() -> None:
    assert deadline(turn(time_limit_s=45)) == NOW + timedelta(seconds=47)


def test_answer_exactly_at_the_deadline_still_counts() -> None:
    t = turn(time_limit_s=30, correct_index=1)
    assert LadderRules().judge(t, 1, NOW + timedelta(seconds=32)).is_correct


def test_correct_answer_a_moment_after_the_deadline_is_wrong() -> None:
    t = turn(time_limit_s=30, correct_index=1)
    late = NOW + timedelta(seconds=32, microseconds=1)
    assert not LadderRules().judge(t, 1, late).is_correct


def test_a_manipulated_client_cannot_extend_time_only_the_server_clock_counts() -> None:
    # judge() has no time argument that comes from the client: ``now`` is the server clock.
    t = turn(time_limit_s=30, correct_index=0)
    assert not LadderRules().judge(t, 0, NOW + timedelta(hours=1)).is_correct


def test_wrong_option_in_time_is_wrong() -> None:
    assert not LadderRules().judge(turn(correct_index=1), 3, NOW).is_correct


def test_timeout_ends_the_game_like_a_mistake() -> None:
    t = turn(1)
    late = NOW + timedelta(minutes=5)
    verdict = LadderRules().judge(t, t.correct_index, late)
    outcome = LadderRules().evaluate([*history(5), AnsweredTurn(turn(6), late, verdict.is_correct)])
    assert outcome.status == SessionStatus.FINISHED
    assert outcome.score == 1000


# --- difficulty ramp -----------------------------------------------------------------------


def test_difficulty_rises_with_the_position() -> None:
    assert [difficulty_for(p) for p in range(1, 13)] == [1, 1, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5]


# --- question picking ----------------------------------------------------------------------


class FakePool:
    """Stands in for QuestionPool: no database, just the two methods the ladder uses."""

    def __init__(self, questions: dict[UUID, int], seen: frozenset[UUID] = frozenset()) -> None:
        self._questions = questions
        self._seen = seen
        self.seen_calls: list[tuple[UUID, datetime]] = []

    async def count(self, category_id: UUID | None) -> int:
        return len(self._questions)

    async def candidates_with_difficulty(
        self, category_id: UUID | None, exclude: frozenset[UUID]
    ) -> list[tuple[UUID, int]]:
        return [(q, d) for q, d in self._questions.items() if q not in exclude]

    async def seen_since(self, user_id: UUID, since: datetime) -> frozenset[UUID]:
        self.seen_calls.append((user_id, since))
        return self._seen


def ctx(
    pool: FakePool,
    position: int,
    *,
    used: frozenset[UUID] = frozenset(),
    user_id: UUID | None = USER,
) -> PickContext:
    return PickContext(
        position=position,
        category_id=None,
        used_ids=used,
        user_id=user_id,
        pool=pool,  # type: ignore[arg-type]
        now=NOW,
    )


def qs(*difficulties: int) -> dict[UUID, int]:
    return {uuid4(): d for d in difficulties}


async def test_picks_a_question_of_the_target_difficulty() -> None:
    questions = qs(1, 2, 3, 4, 5, 5)
    pool = FakePool(questions)
    for position in (1, 4, 6, 9, 12):
        picked = await LadderRules(random.Random(1)).pick_question(ctx(pool, position))
        assert questions[picked] == difficulty_for(position)


async def test_falls_back_to_the_nearest_difficulty_when_the_band_is_empty() -> None:
    questions = qs(1, 2, 3)  # nothing at 4 or 5
    pool = FakePool(questions)
    picked = await LadderRules(random.Random(1)).pick_question(ctx(pool, 12))
    assert questions[picked] == 3


async def test_never_repeats_a_question_already_used_in_this_game() -> None:
    questions = qs(3, 3)
    first, second = questions
    pool = FakePool(questions)
    picked = await LadderRules(random.Random(1)).pick_question(
        ctx(pool, 5, used=frozenset({first}))
    )
    assert picked == second


async def test_recently_seen_questions_are_drawn_last() -> None:
    questions = qs(3, 3, 1)
    seen_exact = next(iter(questions))
    pool = FakePool(questions, seen=frozenset({seen_exact}))
    # Position 5 targets difficulty 3: the unseen d3 question wins over the seen one.
    rules = LadderRules(random.Random(1))
    picked = {await rules.pick_question(ctx(pool, 5)) for _ in range(20)}
    assert seen_exact not in picked


async def test_a_seen_question_is_still_used_when_nothing_else_is_left() -> None:
    questions = qs(3)
    only = next(iter(questions))
    pool = FakePool(questions, seen=frozenset({only}))
    assert await LadderRules().pick_question(ctx(pool, 5)) == only


async def test_unseen_question_of_another_difficulty_beats_a_seen_exact_match() -> None:
    questions = qs(3, 4)
    exact = next(iter(questions))
    pool = FakePool(questions, seen=frozenset({exact}))
    picked = await LadderRules().pick_question(ctx(pool, 5))
    assert questions[picked] == 4


async def test_seen_window_is_thirty_days_back_from_now() -> None:
    pool = FakePool(qs(1))
    await LadderRules().pick_question(ctx(pool, 1))
    assert pool.seen_calls == [(USER, NOW - timedelta(days=30))]


async def test_no_pool_left_raises() -> None:
    questions = qs(1)
    pool = FakePool(questions)
    with pytest.raises(NotEnoughQuestions):
        await LadderRules().pick_question(ctx(pool, 1, used=frozenset(questions)))


async def test_start_needs_at_least_twelve_questions() -> None:
    rules = LadderRules()
    with pytest.raises(NotEnoughQuestions):
        await rules.validate_start(FakePool(qs(*[1] * 11)), None)  # type: ignore[arg-type]
    await rules.validate_start(FakePool(qs(*[1] * 12)), None)  # type: ignore[arg-type]
