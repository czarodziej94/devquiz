"""Leitner rules (pure) and their wiring into the game engine (stage 5 criterion: a wrongly
answered question comes back for review at the expected time)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import UserQuestionState
from app.models.enums import GameMode
from app.services.game.engine import GameEngine, Owner
from app.services.leitner import INTERVAL_DAYS, ReviewState, next_state
from tests.factories import make_user, seed_category
from tests.test_ladder_engine import FakeClock, answer_current, make_engine

NOW = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)
DAY = timedelta(days=1)


# --- pure rules -------------------------------------------------------------------------------


def test_a_mistake_goes_to_box_one_due_in_a_day() -> None:
    assert next_state(None, False, NOW) == ReviewState(1, NOW + DAY)


def test_a_mistake_resets_any_box() -> None:
    assert next_state(ReviewState(4, NOW - DAY), False, NOW) == ReviewState(1, NOW + DAY)


def test_a_correct_answer_without_state_stores_nothing() -> None:
    assert next_state(None, True, NOW) is None


@pytest.mark.parametrize("box", [1, 2, 3, 4])
def test_a_correct_due_answer_moves_up_one_box(box: int) -> None:
    state = ReviewState(box, NOW - timedelta(minutes=1))
    expected = ReviewState(box + 1, NOW + timedelta(days=INTERVAL_DAYS[box + 1]))
    assert next_state(state, True, NOW) == expected


def test_box_five_stays_and_waits_thirty_days() -> None:
    state = ReviewState(5, NOW)
    assert next_state(state, True, NOW) == ReviewState(5, NOW + timedelta(days=30))


def test_a_correct_answer_before_the_due_date_changes_nothing() -> None:
    state = ReviewState(2, NOW + timedelta(hours=3))
    assert next_state(state, True, NOW) == state


# --- wired into the engine --------------------------------------------------------------------


async def state_rows(session: AsyncSession, user_id: uuid.UUID) -> list[UserQuestionState]:
    return list(
        await session.scalars(select(UserQuestionState).where(UserQuestionState.user_id == user_id))
    )


async def learner(session: AsyncSession) -> tuple[Owner, uuid.UUID]:
    user, _ = await make_user(session, display_name=f"l{uuid.uuid4().hex[:8]}")
    return Owner(user_id=user.id), user.id


async def start_learning(engine: GameEngine, seeded, owner: Owner) -> uuid.UUID:  # noqa: ANN001
    state = await engine.start(GameMode.LEARNING, seeded.track_slug, seeded.category_slug, owner)
    return state.id


async def test_wrong_answer_in_learning_is_due_for_review_the_next_day(
    db_session: AsyncSession,
) -> None:
    seeded = await seed_category(db_session)
    owner, user_id = await learner(db_session)
    clock = FakeClock()
    engine = make_engine(db_session, clock)
    game_id = await start_learning(engine, seeded, owner)

    await answer_current(engine, owner, seeded, game_id, correct=False)

    (row,) = await state_rows(db_session, user_id)
    assert row.box == 1
    assert row.due_at == clock.now + DAY


async def test_correct_answer_without_prior_mistake_leaves_no_state(
    db_session: AsyncSession,
) -> None:
    seeded = await seed_category(db_session)
    owner, user_id = await learner(db_session)
    engine = make_engine(db_session)
    game_id = await start_learning(engine, seeded, owner)

    await answer_current(engine, owner, seeded, game_id, correct=True)

    assert await state_rows(db_session, user_id) == []


async def test_repeating_the_same_answer_request_does_not_change_the_state(
    db_session: AsyncSession,
) -> None:
    seeded = await seed_category(db_session)
    owner, user_id = await learner(db_session)
    clock = FakeClock()
    engine = make_engine(db_session, clock)
    game_id = await start_learning(engine, seeded, owner)
    q, _ = await answer_current(engine, owner, seeded, game_id, correct=False)
    (before,) = await state_rows(db_session, user_id)
    due = before.due_at

    clock.advance(3600)
    await engine.answer(game_id, owner, q.position, 0)  # a retry of the same position

    (after,) = await state_rows(db_session, user_id)
    assert after.due_at == due


async def test_a_due_question_answered_correctly_moves_up(db_session: AsyncSession) -> None:
    # Exactly 10 approved questions: every learning game serves all of them, so the question
    # missed in game one is certain to come back in game two.
    seeded = await seed_category(db_session, approved=10)
    owner, user_id = await learner(db_session)
    clock = FakeClock()
    engine = make_engine(db_session, clock)

    first = await start_learning(engine, seeded, owner)
    await answer_current(engine, owner, seeded, first, correct=False)
    (row,) = await state_rows(db_session, user_id)
    assert row.box == 1

    clock.advance(2 * 86400)  # the question is now due
    second = await start_learning(engine, seeded, owner)
    for _ in range(10):
        await answer_current(engine, owner, seeded, second, correct=True)

    await db_session.refresh(row)
    assert row.box == 2
    # The wrong answer happened at START; the correct one 2 days later, so box 2 waits 3 days.
    assert row.due_at > clock.now + timedelta(days=2)
    assert row.due_at <= clock.now + timedelta(days=3)


async def test_a_not_yet_due_question_answered_correctly_keeps_its_schedule(
    db_session: AsyncSession,
) -> None:
    seeded = await seed_category(db_session, approved=10)
    owner, user_id = await learner(db_session)
    clock = FakeClock()
    engine = make_engine(db_session, clock)

    first = await start_learning(engine, seeded, owner)
    await answer_current(engine, owner, seeded, first, correct=False)
    (row,) = await state_rows(db_session, user_id)
    due = row.due_at

    clock.advance(3600)  # one hour later: still not due
    second = await start_learning(engine, seeded, owner)
    for _ in range(10):
        await answer_current(engine, owner, seeded, second, correct=True)

    await db_session.refresh(row)
    assert (row.box, row.due_at) == (1, due)


async def test_anonymous_players_get_no_state(db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    owner = Owner(token_hash="anon-" + uuid.uuid4().hex)
    engine = make_engine(db_session)
    game_id = await start_learning(engine, seeded, owner)
    q_ids = {  # the questions of this category only; other tests' rows are rolled back anyway
        qid for qid in await db_session.scalars(select(UserQuestionState.question_id))
    }

    await answer_current(engine, owner, seeded, game_id, correct=False)

    after = set(await db_session.scalars(select(UserQuestionState.question_id)))
    assert after == q_ids


async def test_a_ladder_timeout_counts_as_a_mistake(db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    owner, user_id = await learner(db_session)
    clock = FakeClock()
    engine = make_engine(db_session, clock)
    state = await engine.start(GameMode.LADDER, seeded.track_slug, seeded.category_slug, owner)
    await engine.current_question(state.id, owner)

    clock.advance(600)  # far past any time limit
    await engine.get_state(state.id, owner)  # lazy settlement of the expired question

    (row,) = await state_rows(db_session, user_id)
    assert row.box == 1
    assert row.due_at == clock.now + DAY
