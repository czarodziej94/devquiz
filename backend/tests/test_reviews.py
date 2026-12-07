"""Review sessions over HTTP. Stage 5 criterion: a wrongly answered question shows up in the
reviews at the expected time; plus the rules around retired questions and who may review."""

import random
import uuid
from datetime import datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import get_clock
from app.main import app
from app.models import Question
from app.models.enums import QuestionStatus
from app.routers.games import get_engine
from app.services.game.engine import GameEngine
from tests.factories import Seeded, make_user, seed_category
from tests.test_auth import login_as
from tests.test_ladder_api import FakeClock, play

pytestmark = pytest.mark.db

DAY = 86400


@pytest.fixture
def clock(api: AsyncClient, db_session: AsyncSession) -> FakeClock:
    fake = FakeClock()
    app.dependency_overrides[get_engine] = lambda: GameEngine(
        db_session, clock=fake, rng=random.Random(3)
    )
    app.dependency_overrides[get_clock] = lambda: fake
    return fake


async def login(api: AsyncClient, db_session: AsyncSession) -> None:
    _, token = await make_user(db_session, display_name=f"p{uuid.uuid4().hex[:8]}")
    login_as(api, token)


async def learning(api: AsyncClient, seeded: Seeded) -> str:
    r = await api.post(
        "/api/games",
        json={"mode": "learning", "track_slug": seeded.track_slug,
              "category_slug": seeded.category_slug},
    )  # fmt: skip
    return r.json()["id"]


async def miss_one(api: AsyncClient, seeded: Seeded) -> None:
    game_id = await learning(api, seeded)
    await play(api, seeded, game_id, correct=False)


async def reviews(api: AsyncClient) -> dict:  # type: ignore[type-arg]
    r = await api.get("/api/me/reviews")
    assert r.status_code == 200
    return r.json()


async def start_review(api: AsyncClient):  # noqa: ANN201
    return await api.post("/api/games", json={"mode": "review"})


# --- the stage criterion -----------------------------------------------------------------------


async def test_a_missed_question_is_due_exactly_one_day_later(
    api: AsyncClient, db_session: AsyncSession, clock: FakeClock
) -> None:
    seeded = await seed_category(db_session)
    await login(api, db_session)
    await miss_one(api, seeded)

    just_after = await reviews(api)
    assert just_after["due_count"] == 0
    assert just_after["scheduled_count"] == 1
    assert datetime.fromisoformat(just_after["next_due_at"]) == clock.now + timedelta(days=1)

    clock.advance(DAY - 1)
    assert (await reviews(api))["due_count"] == 0
    clock.advance(1)
    due = await reviews(api)
    assert due["due_count"] == 1
    assert due["categories"][0]["category_slug"] == seeded.category_slug


# --- review sessions ---------------------------------------------------------------------------


async def test_review_needs_an_account(api: AsyncClient, clock: FakeClock) -> None:
    assert (await start_review(api)).status_code == 401


async def test_review_with_nothing_due_is_a_409(
    api: AsyncClient, db_session: AsyncSession, clock: FakeClock
) -> None:
    await login(api, db_session)
    r = await start_review(api)
    assert r.status_code == 409
    assert r.json()["detail"] == "NothingToReview"


async def test_review_is_sized_by_the_due_questions_and_awards_no_points(
    api: AsyncClient, db_session: AsyncSession, clock: FakeClock
) -> None:
    seeded = await seed_category(db_session, approved=10)
    await login(api, db_session)
    game_id = await learning(api, seeded)
    for _ in range(3):
        await play(api, seeded, game_id, correct=False)
    clock.advance(DAY)

    r = await start_review(api)
    assert r.status_code == 201
    body = r.json()
    assert body["mode"] == "review"
    assert body["total_questions"] == 3
    assert body["score"] is None

    for _ in range(3):
        q, _, answer = await play(api, seeded, body["id"], correct=True)
        assert answer.status_code == 200
        assert q["time_limit_s"] is None
    assert (await api.get(f"/api/games/{body['id']}")).json()["status"] == "finished"

    # Answered correctly while due: the questions moved up and are no longer due.
    after = await reviews(api)
    assert after["due_count"] == 0
    assert after["scheduled_count"] == 3


async def test_a_wrong_answer_in_review_sends_the_question_back_to_box_one(
    api: AsyncClient, db_session: AsyncSession, clock: FakeClock
) -> None:
    seeded = await seed_category(db_session)
    await login(api, db_session)
    await miss_one(api, seeded)
    clock.advance(DAY)
    review = (await start_review(api)).json()

    await play(api, seeded, review["id"], correct=False)

    after = await reviews(api)
    assert after["due_count"] == 0  # due again only tomorrow
    clock.advance(DAY)
    assert (await reviews(api))["due_count"] == 1


# --- retired questions -------------------------------------------------------------------------


async def test_a_retired_question_leaves_the_reviews(
    api: AsyncClient, db_session: AsyncSession, clock: FakeClock
) -> None:
    seeded = await seed_category(db_session)
    await login(api, db_session)
    await miss_one(api, seeded)
    clock.advance(DAY)
    assert (await reviews(api))["due_count"] == 1

    await db_session.execute(
        update(Question)
        .where(Question.category_id == seeded.category.id)
        .values(status=QuestionStatus.RETIRED)
    )

    assert (await reviews(api))["due_count"] == 0
    assert (await start_review(api)).status_code == 409


async def test_reviews_are_private_per_user(
    api: AsyncClient, db_session: AsyncSession, clock: FakeClock
) -> None:
    seeded = await seed_category(db_session)
    await login(api, db_session)
    await miss_one(api, seeded)
    clock.advance(DAY)
    api.cookies.clear()
    await login(api, db_session)  # a different user

    assert (await reviews(api))["due_count"] == 0


async def test_reviews_require_login(api: AsyncClient) -> None:
    assert (await api.get("/api/me/reviews")).status_code == 401
