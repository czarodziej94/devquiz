"""Ladder engine tests: the stage-4 completion criteria plus the cheating list.

Most tests run inside the rolled-back ``db_session`` transaction with a fake clock. The parallel
tests need real row locks, so they use separate sessions and committed rows (and clean up).
"""

import asyncio
import random
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import get_settings
from app.models import (
    Category,
    Entitlement,
    GameSession,
    Question,
    QuestionTranslation,
    Track,
    User,
    UserQuestionState,
    UserSession,
)
from app.models.enums import GameMode, Lifeline, SessionStatus
from app.services.game.engine import AnswerResult, GameEngine, Owner, ServedQuestion
from app.services.game.errors import (
    ActiveLadderExists,
    GameFinished,
    LifelineAlreadyUsed,
    LifelineNotAvailable,
    LoginRequired,
    NicknameRequired,
)
from tests.factories import Seeded, make_user, seed_category

pytestmark = pytest.mark.db

START = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)


class FakeClock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


def make_engine(session: AsyncSession, clock: FakeClock | None = None) -> GameEngine:
    return GameEngine(session, clock=clock or FakeClock(), rng=random.Random(7))


async def start_ladder(
    engine: GameEngine, seeded: Seeded, owner: Owner, *, mixed: bool = False
) -> uuid.UUID:
    state = await engine.start(
        GameMode.LADDER, seeded.track_slug, None if mixed else seeded.category_slug, owner
    )
    return state.id


async def answer_current(
    engine: GameEngine, owner: Owner, seeded: Seeded, game_id: uuid.UUID, *, correct: bool = True
) -> tuple[ServedQuestion, AnswerResult]:
    """Fetch the pending question and answer it correctly, or deliberately wrong."""
    q = await engine.current_question(game_id, owner)
    options, correct_canonical, _ = seeded.by_body[q.body_md]
    displayed = q.options.index(options[correct_canonical])
    chosen = displayed if correct else (displayed + 1) % 4
    return q, await engine.answer(game_id, owner, q.position, chosen)


async def player(session: AsyncSession) -> tuple[User, Owner]:
    user, _ = await make_user(session, display_name=f"p{uuid.uuid4().hex[:8]}")
    return user, Owner(user_id=user.id)


# --- who may play -----------------------------------------------------------------------------


async def test_ladder_needs_an_account(db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    with pytest.raises(LoginRequired):
        await make_engine(db_session).start(
            GameMode.LADDER, seeded.track_slug, seeded.category_slug, Owner(token_hash="anon")
        )


async def test_ladder_needs_a_nickname(db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    user, _ = await make_user(db_session, display_name=None)
    with pytest.raises(NicknameRequired):
        await make_engine(db_session).start(
            GameMode.LADDER, seeded.track_slug, seeded.category_slug, Owner(user_id=user.id)
        )


async def test_mixed_ladder_draws_from_all_categories(db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    _, owner = await player(db_session)
    engine = make_engine(db_session)
    game_id = await start_ladder(engine, seeded, owner, mixed=True)
    q = await engine.current_question(game_id, owner)
    # The pool is every approved question in the database, so only the shape is stable.
    assert q.total_questions == 12 and q.time_limit_s is not None


# --- scoring and permanent points -------------------------------------------------------------


async def test_full_ladder_scores_7800_and_credits_permanent_points(
    db_session: AsyncSession,
) -> None:
    seeded = await seed_category(db_session)
    user, owner = await player(db_session)
    engine = make_engine(db_session)
    game_id = await start_ladder(engine, seeded, owner)

    last = None
    for _ in range(12):
        _, last = await answer_current(engine, owner, seeded, game_id)

    assert last is not None
    assert last.state.status == SessionStatus.FINISHED
    assert last.state.score == 7800
    await db_session.refresh(user)
    assert user.permanent_points == 7800


async def test_a_mistake_keeps_the_last_checkpoint_and_ends_the_game(
    db_session: AsyncSession,
) -> None:
    seeded = await seed_category(db_session)
    user, owner = await player(db_session)
    engine = make_engine(db_session)
    game_id = await start_ladder(engine, seeded, owner)

    for _ in range(5):
        await answer_current(engine, owner, seeded, game_id)
    _, result = await answer_current(engine, owner, seeded, game_id, correct=False)

    assert not result.is_correct
    assert result.state.status == SessionStatus.FINISHED
    assert result.state.score == 1000  # checkpoint after 4 correct answers
    await db_session.refresh(user)
    assert user.permanent_points == 1000
    with pytest.raises(GameFinished):
        await engine.current_question(game_id, owner)


async def test_the_question_difficulty_rises_along_the_ladder(db_session: AsyncSession) -> None:
    seeded = await seed_category(
        db_session, approved=12, difficulties=[1, 1, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5]
    )
    _, owner = await player(db_session)
    engine = make_engine(db_session)
    game_id = await start_ladder(engine, seeded, owner)

    difficulties = []
    for _ in range(12):
        q, _ = await answer_current(engine, owner, seeded, game_id)
        difficulties.append(q.difficulty)
    assert difficulties == [1, 1, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5]


# --- criterion: an answer after the time limit counts as wrong --------------------------------


async def test_correct_answer_after_the_time_limit_is_wrong(db_session: AsyncSession) -> None:
    """The "manipulated client" case: the right index arrives, but too late. The client sends no
    time at all, so the only thing it can do is answer late, and the server clock decides."""
    seeded = await seed_category(db_session)
    user, owner = await player(db_session)
    clock = FakeClock()
    engine = make_engine(db_session, clock)
    game_id = await start_ladder(engine, seeded, owner)
    q = await engine.current_question(game_id, owner)
    options, correct_canonical, _ = seeded.by_body[q.body_md]
    right = q.options.index(options[correct_canonical])

    clock.advance(30 + 2 + 0.001)  # limit + tolerance + a moment
    result = await engine.answer(game_id, owner, q.position, right)

    assert not result.is_correct
    assert result.state.status == SessionStatus.FINISHED
    assert result.state.score == 0
    await db_session.refresh(user)
    assert user.permanent_points == 0


async def test_answer_within_the_tolerance_still_counts(db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    _, owner = await player(db_session)
    clock = FakeClock()
    engine = make_engine(db_session, clock)
    game_id = await start_ladder(engine, seeded, owner)
    q = await engine.current_question(game_id, owner)
    options, correct_canonical, _ = seeded.by_body[q.body_md]

    clock.advance(31.9)
    result = await engine.answer(
        game_id, owner, q.position, q.options.index(options[correct_canonical])
    )
    assert result.is_correct


async def test_asking_for_the_question_again_does_not_restart_the_clock(
    db_session: AsyncSession,
) -> None:
    seeded = await seed_category(db_session)
    _, owner = await player(db_session)
    clock = FakeClock()
    engine = make_engine(db_session, clock)
    game_id = await start_ladder(engine, seeded, owner)
    first = await engine.current_question(game_id, owner)
    assert first.seconds_left == 30

    clock.advance(12)
    again = await engine.current_question(game_id, owner)  # e.g. a page refresh

    assert again.body_md == first.body_md and again.options == first.options
    assert again.seconds_left == 18


async def test_an_expired_question_settles_the_game_on_the_next_read(
    db_session: AsyncSession,
) -> None:
    seeded = await seed_category(db_session)
    user, owner = await player(db_session)
    clock = FakeClock()
    engine = make_engine(db_session, clock)
    game_id = await start_ladder(engine, seeded, owner)
    for _ in range(4):
        await answer_current(engine, owner, seeded, game_id)
    await engine.current_question(game_id, owner)

    clock.advance(60)  # the player closed the tab and came back
    state = await engine.get_state(game_id, owner)

    assert state.status == SessionStatus.FINISHED
    assert state.score == 1000
    await db_session.refresh(user)
    assert user.permanent_points == 1000
    with pytest.raises(GameFinished):
        await engine.current_question(game_id, owner)


# --- one active ladder per user ---------------------------------------------------------------


async def test_a_second_active_ladder_is_rejected_with_the_running_game_id(
    db_session: AsyncSession,
) -> None:
    seeded = await seed_category(db_session)
    _, owner = await player(db_session)
    engine = make_engine(db_session)
    first = await start_ladder(engine, seeded, owner)

    with pytest.raises(ActiveLadderExists) as exc:
        await start_ladder(engine, seeded, owner)
    assert exc.value.extra == {"game_id": str(first)}


async def test_an_abandoned_expired_ladder_does_not_block_a_new_one(
    db_session: AsyncSession,
) -> None:
    seeded = await seed_category(db_session)
    user, owner = await player(db_session)
    clock = FakeClock()
    engine = make_engine(db_session, clock)
    old = await start_ladder(engine, seeded, owner)
    await answer_current(engine, owner, seeded, old)
    await engine.current_question(old, owner)  # served, never answered

    clock.advance(120)
    new = await start_ladder(engine, seeded, owner)

    assert new != old
    assert (await engine.get_state(old, owner)).status == SessionStatus.FINISHED
    await db_session.refresh(user)
    assert user.permanent_points == 0  # one correct answer is below the first checkpoint


async def test_a_finished_ladder_frees_the_slot(db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    _, owner = await player(db_session)
    engine = make_engine(db_session)
    first = await start_ladder(engine, seeded, owner)
    await engine.resign(first, owner)
    assert await start_ladder(engine, seeded, owner) != first


# --- criterion: lifelines work once -----------------------------------------------------------


async def test_fifty_fifty_hides_two_wrong_options_and_survives_a_refresh(
    db_session: AsyncSession,
) -> None:
    seeded = await seed_category(db_session)
    _, owner = await player(db_session)
    engine = make_engine(db_session)
    game_id = await start_ladder(engine, seeded, owner)
    q = await engine.current_question(game_id, owner)
    options, correct_canonical, _ = seeded.by_body[q.body_md]
    right = q.options.index(options[correct_canonical])

    served = await engine.use_lifeline(game_id, owner, Lifeline.FIFTY_FIFTY, q.position)

    assert len(served.hidden_options) == 2
    assert right not in served.hidden_options
    refreshed = await engine.current_question(game_id, owner)
    assert refreshed.hidden_options == served.hidden_options  # no re-roll on F5
    repeated = await engine.use_lifeline(game_id, owner, Lifeline.FIFTY_FIFTY, q.position)
    assert repeated.hidden_options == served.hidden_options  # retry is idempotent


async def test_fifty_fifty_can_be_used_only_once_per_game(db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    _, owner = await player(db_session)
    engine = make_engine(db_session)
    game_id = await start_ladder(engine, seeded, owner)
    first_q, _ = await answer_current(engine, owner, seeded, game_id)  # position 1

    q2 = await engine.current_question(game_id, owner)
    await engine.use_lifeline(game_id, owner, Lifeline.FIFTY_FIFTY, q2.position)
    await answer_current(engine, owner, seeded, game_id)
    q3 = await engine.current_question(game_id, owner)

    assert first_q.position == 1 and q3.position == 3
    with pytest.raises(LifelineAlreadyUsed):
        await engine.use_lifeline(game_id, owner, Lifeline.FIFTY_FIFTY, q3.position)
    state = await engine.get_state(game_id, owner)
    assert state.lifelines_available == (Lifeline.SWAP,)


async def test_swap_replaces_the_question_in_place_with_a_fresh_clock(
    db_session: AsyncSession,
) -> None:
    seeded = await seed_category(db_session)
    _, owner = await player(db_session)
    clock = FakeClock()
    engine = make_engine(db_session, clock)
    game_id = await start_ladder(engine, seeded, owner)
    before = await engine.current_question(game_id, owner)
    clock.advance(20)

    after = await engine.use_lifeline(game_id, owner, Lifeline.SWAP, before.position)

    assert after.position == before.position
    assert after.body_md != before.body_md
    assert after.difficulty == before.difficulty
    assert after.seconds_left == 30  # a new question, a new clock
    same = await engine.current_question(game_id, owner)
    assert same.body_md == after.body_md  # refresh keeps the new question


async def test_swap_can_be_used_only_once_per_game(db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    _, owner = await player(db_session)
    engine = make_engine(db_session)
    game_id = await start_ladder(engine, seeded, owner)
    q = await engine.current_question(game_id, owner)
    first = await engine.use_lifeline(game_id, owner, Lifeline.SWAP, q.position)
    retry = await engine.use_lifeline(game_id, owner, Lifeline.SWAP, q.position)
    assert retry.body_md == first.body_md  # the same call again changes nothing

    await answer_current(engine, owner, seeded, game_id)
    q2 = await engine.current_question(game_id, owner)
    with pytest.raises(LifelineAlreadyUsed):
        await engine.use_lifeline(game_id, owner, Lifeline.SWAP, q2.position)


async def test_a_swapped_out_question_does_not_come_back_in_the_same_game(
    db_session: AsyncSession,
) -> None:
    seeded = await seed_category(db_session, approved=14)  # 12 positions + the discarded one
    _, owner = await player(db_session)
    engine = make_engine(db_session)
    game_id = await start_ladder(engine, seeded, owner)
    q = await engine.current_question(game_id, owner)
    await engine.use_lifeline(game_id, owner, Lifeline.SWAP, q.position)

    bodies = set()
    for _ in range(12):
        served, _ = await answer_current(engine, owner, seeded, game_id)
        bodies.add(served.body_md)
    assert q.body_md not in bodies and len(bodies) == 12


async def test_lifeline_on_a_stale_position_is_rejected(db_session: AsyncSession) -> None:
    from app.services.game.errors import InvalidPosition

    seeded = await seed_category(db_session)
    _, owner = await player(db_session)
    engine = make_engine(db_session)
    game_id = await start_ladder(engine, seeded, owner)
    await engine.current_question(game_id, owner)
    with pytest.raises(InvalidPosition):
        await engine.use_lifeline(game_id, owner, Lifeline.SWAP, 5)


async def test_lifelines_and_resign_do_not_exist_in_learning_mode(
    db_session: AsyncSession,
) -> None:
    seeded = await seed_category(db_session)
    _, owner = await player(db_session)
    engine = make_engine(db_session)
    state = await engine.start(GameMode.LEARNING, seeded.track_slug, seeded.category_slug, owner)
    await engine.current_question(state.id, owner)
    with pytest.raises(LifelineNotAvailable):
        await engine.use_lifeline(state.id, owner, Lifeline.FIFTY_FIFTY, 1)
    with pytest.raises(LifelineNotAvailable):
        await engine.resign(state.id, owner)


# --- resigning --------------------------------------------------------------------------------


async def test_resign_keeps_the_score_and_credits_it_once(db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    user, owner = await player(db_session)
    engine = make_engine(db_session)
    game_id = await start_ladder(engine, seeded, owner)
    for _ in range(3):
        await answer_current(engine, owner, seeded, game_id)
    q = await engine.current_question(game_id, owner)  # pending when the player gives up

    state = await engine.resign(game_id, owner)

    assert state.status == SessionStatus.FINISHED
    assert state.score == 600  # 100 + 200 + 300
    await db_session.refresh(user)
    assert user.permanent_points == 600
    with pytest.raises(GameFinished):
        await engine.resign(game_id, owner)  # a second resign must not pay again
    with pytest.raises(GameFinished):
        await engine.answer(game_id, owner, q.position, 0)  # nor can the pending one be answered
    await db_session.refresh(user)
    assert user.permanent_points == 600


async def test_resigning_after_the_deadline_counts_as_a_timeout(db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    user, owner = await player(db_session)
    clock = FakeClock()
    engine = make_engine(db_session, clock)
    game_id = await start_ladder(engine, seeded, owner)
    for _ in range(6):
        await answer_current(engine, owner, seeded, game_id)
    await engine.current_question(game_id, owner)

    clock.advance(33)  # past limit + tolerance
    state = await engine.resign(game_id, owner)

    assert state.score == 1000  # the checkpoint, not the 2100 earned so far
    await db_session.refresh(user)
    assert user.permanent_points == 1000


# --- criterion: learning mode still awards no points ------------------------------------------


async def test_learning_mode_awards_no_points(db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    user, owner = await player(db_session)
    engine = make_engine(db_session)
    state = await engine.start(GameMode.LEARNING, seeded.track_slug, seeded.category_slug, owner)

    last = None
    for _ in range(10):
        _, last = await answer_current(engine, owner, seeded, state.id)

    assert last is not None
    assert last.state.status == SessionStatus.FINISHED
    assert last.state.correct_count == 10
    assert last.state.score == 0
    await db_session.refresh(user)
    assert user.permanent_points == 0
    game = await db_session.get_one(GameSession, state.id)
    assert game.score == 0


# --- criterion: parallel requests never pay twice ---------------------------------------------


@pytest.fixture
async def committed() -> AsyncIterator[tuple[async_sessionmaker[AsyncSession], User, Seeded]]:
    """Really committed rows, because row locks only matter across separate connections."""
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as s:
        seeded = await seed_category(s)
        user, _ = await make_user(s, display_name=f"p{uuid.uuid4().hex[:8]}")
        await s.commit()
    try:
        yield maker, user, seeded
    finally:
        async with maker() as s:
            await s.execute(delete(GameSession).where(GameSession.user_id == user.id))
            await s.execute(delete(UserQuestionState).where(UserQuestionState.user_id == user.id))
            await s.execute(delete(Entitlement).where(Entitlement.user_id == user.id))
            await s.execute(delete(UserSession).where(UserSession.user_id == user.id))
            await s.execute(delete(User).where(User.id == user.id))
            ids = select(Question.id).where(Question.category_id == seeded.category.id)
            await s.execute(
                delete(QuestionTranslation).where(QuestionTranslation.question_id.in_(ids))
            )
            await s.execute(delete(Question).where(Question.category_id == seeded.category.id))
            await s.execute(delete(Category).where(Category.id == seeded.category.id))
            await s.execute(delete(Track).where(Track.slug == seeded.track_slug))
            await s.commit()
        await engine.dispose()


async def points_of(maker: async_sessionmaker[AsyncSession], user_id: uuid.UUID) -> int:
    async with maker() as s:
        return await s.scalar(select(User.permanent_points).where(User.id == user_id)) or 0


async def test_parallel_answers_to_the_same_question_pay_only_once(
    committed: tuple[async_sessionmaker[AsyncSession], User, Seeded],
) -> None:
    maker, user, seeded = committed
    owner = Owner(user_id=user.id)
    async with maker() as s:
        engine = make_engine(s)
        game_id = await start_ladder(engine, seeded, owner)
        for _ in range(11):
            await answer_current(engine, owner, seeded, game_id)
        q = await engine.current_question(game_id, owner)
        options, correct_canonical, _ = seeded.by_body[q.body_md]
        right = q.options.index(options[correct_canonical])

    async def submit() -> AnswerResult:
        async with maker() as s:
            return await make_engine(s).answer(game_id, owner, q.position, right)

    results = await asyncio.gather(*(submit() for _ in range(8)))

    assert {r.state.score for r in results} == {7800}
    assert all(r.is_correct for r in results)
    assert await points_of(maker, user.id) == 7800  # not 8 x 7800


async def test_parallel_correct_and_wrong_answer_give_one_consistent_result(
    committed: tuple[async_sessionmaker[AsyncSession], User, Seeded],
) -> None:
    maker, user, seeded = committed
    owner = Owner(user_id=user.id)
    async with maker() as s:
        engine = make_engine(s)
        game_id = await start_ladder(engine, seeded, owner)
        for _ in range(11):
            await answer_current(engine, owner, seeded, game_id)
        q = await engine.current_question(game_id, owner)
        options, correct_canonical, _ = seeded.by_body[q.body_md]
        right = q.options.index(options[correct_canonical])

    async def submit(choice: int) -> AnswerResult:
        async with maker() as s:
            return await make_engine(s).answer(game_id, owner, q.position, choice)

    a, b = await asyncio.gather(submit(right), submit((right + 1) % 4))

    assert a.is_correct == b.is_correct  # whoever got the lock first decided for both
    assert a.state == b.state
    assert await points_of(maker, user.id) == a.state.score


async def test_parallel_ladder_starts_create_only_one_game(
    committed: tuple[async_sessionmaker[AsyncSession], User, Seeded],
) -> None:
    maker, user, seeded = committed
    owner = Owner(user_id=user.id)

    async def start() -> uuid.UUID | ActiveLadderExists:
        async with maker() as s:
            try:
                return await start_ladder(make_engine(s), seeded, owner)
            except ActiveLadderExists as exc:
                return exc

    results = await asyncio.gather(*(start() for _ in range(6)))

    started = [r for r in results if isinstance(r, uuid.UUID)]
    rejected = [r for r in results if isinstance(r, ActiveLadderExists)]
    assert len(started) == 1 and len(rejected) == 5
    assert all(r.extra == {"game_id": str(started[0])} for r in rejected)
    async with maker() as s:
        active = await s.scalar(
            select(func.count()).select_from(GameSession).where(GameSession.user_id == user.id)
        )
    assert active == 1


async def test_parallel_lifeline_requests_use_it_only_once(
    committed: tuple[async_sessionmaker[AsyncSession], User, Seeded],
) -> None:
    maker, user, seeded = committed
    owner = Owner(user_id=user.id)
    async with maker() as s:
        engine = make_engine(s)
        game_id = await start_ladder(engine, seeded, owner)
        q = await engine.current_question(game_id, owner)

    async def swap() -> ServedQuestion:
        async with maker() as s:
            return await make_engine(s).use_lifeline(game_id, owner, Lifeline.SWAP, q.position)

    results = await asyncio.gather(*(swap() for _ in range(6)))

    assert len({r.body_md for r in results}) == 1  # one swap happened, the rest saw its result
    assert results[0].body_md != q.body_md
    async with maker() as s:
        game = await s.get_one(GameSession, game_id)
        assert list(game.lifelines_used) == ["swap"]


async def test_parallel_resigns_pay_only_once(
    committed: tuple[async_sessionmaker[AsyncSession], User, Seeded],
) -> None:
    maker, user, seeded = committed
    owner = Owner(user_id=user.id)
    async with maker() as s:
        engine = make_engine(s)
        game_id = await start_ladder(engine, seeded, owner)
        for _ in range(5):
            await answer_current(engine, owner, seeded, game_id)

    async def resign() -> str:
        async with maker() as s:
            try:
                return (await make_engine(s).resign(game_id, owner)).status
            except GameFinished:
                return "rejected"

    results = await asyncio.gather(*(resign() for _ in range(6)))

    assert results.count("finished") == 1
    assert await points_of(maker, user.id) == 1500  # 100+200+300+400+500, once
