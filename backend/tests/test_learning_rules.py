from datetime import UTC, datetime

from app.models.enums import SessionStatus
from app.services.game.learning import LearningRules
from app.services.game.rules import AnsweredTurn, Turn

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def turn(position: int = 1, correct_index: int = 2) -> Turn:
    return Turn(
        position=position, difficulty=1, time_limit_s=30, served_at=NOW, correct_index=correct_index
    )


def history(n: int, *, correct: bool = True) -> list[AnsweredTurn]:
    return [AnsweredTurn(turn(i), NOW, correct) for i in range(1, n + 1)]


def test_judge_compares_with_canonical_correct_index() -> None:
    rules = LearningRules()
    assert rules.judge(turn(correct_index=2), 2, NOW).is_correct
    assert not rules.judge(turn(correct_index=2), 1, NOW).is_correct


def test_judge_ignores_elapsed_time() -> None:
    late = datetime(2030, 1, 1, tzinfo=UTC)
    assert LearningRules().judge(turn(correct_index=0), 0, late).is_correct


def test_game_stays_active_until_ten_answers() -> None:
    assert LearningRules().evaluate(history(9)).status == SessionStatus.ACTIVE


def test_mistakes_do_not_end_the_game_and_finish_after_ten() -> None:
    rules = LearningRules()
    assert rules.evaluate(history(5, correct=False)).status == SessionStatus.ACTIVE
    assert rules.evaluate(history(10, correct=False)).status == SessionStatus.FINISHED


def test_learning_never_awards_points() -> None:
    assert LearningRules().evaluate(history(10)).score == 0
