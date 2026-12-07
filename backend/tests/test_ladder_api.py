"""Ladder over HTTP: access rules, the response shapes (no leaks) and the cheating cases."""

import random
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.routers.games import get_engine
from app.services.game.engine import GameEngine
from tests.factories import Seeded, make_user, seed_category
from tests.test_auth import login_as

pytestmark = pytest.mark.db

QUESTION_KEYS = {
    "position",
    "question_id",
    "total_questions",
    "difficulty",
    "body_md",
    "options",
    "time_limit_s",
    "seconds_left",
    "hidden_options",
}


class FakeClock:
    def __init__(self) -> None:
        self.now = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


@pytest.fixture
def clock(api: AsyncClient, db_session: AsyncSession) -> FakeClock:
    """The API with a controllable server clock (the real one is never used in these tests)."""
    fake = FakeClock()
    app.dependency_overrides[get_engine] = lambda: GameEngine(
        db_session, clock=fake, rng=random.Random(3)
    )
    return fake


async def logged_in(api: AsyncClient, db_session: AsyncSession, *, nickname: bool = True) -> str:
    user, token = await make_user(
        db_session, display_name=f"p{uuid.uuid4().hex[:8]}" if nickname else None
    )
    login_as(api, token)
    return str(user.id)


async def start_ladder(api: AsyncClient, seeded: Seeded, *, mixed: bool = False):  # noqa: ANN201
    body: dict[str, str] = {"mode": "ladder", "track_slug": seeded.track_slug}
    if not mixed:
        body["category_slug"] = seeded.category_slug
    return await api.post("/api/games", json=body)


async def play(api: AsyncClient, seeded: Seeded, game_id: str, *, correct: bool = True):  # noqa: ANN201
    q = (await api.get(f"/api/games/{game_id}/question")).json()
    options, correct_canonical, _ = seeded.by_body[q["body_md"]]
    right = q["options"].index(options[correct_canonical])
    chosen = right if correct else (right + 1) % 4
    return (
        q,
        right,
        await api.post(
            f"/api/games/{game_id}/answer", json={"position": q["position"], "chosen_index": chosen}
        ),
    )


# --- access --------------------------------------------------------------------------------


async def test_anonymous_cannot_start_a_ladder(api: AsyncClient, db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    resp = await start_ladder(api, seeded)
    assert resp.status_code == 401
    assert resp.json()["detail"] == "LoginRequired"


async def test_ladder_needs_a_nickname(api: AsyncClient, db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    await logged_in(api, db_session, nickname=False)
    resp = await start_ladder(api, seeded)
    assert resp.status_code == 403
    assert resp.json()["detail"] == "NicknameRequired"


async def test_second_ladder_is_rejected_and_names_the_running_game(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    await logged_in(api, db_session)
    first = (await start_ladder(api, seeded)).json()

    second = await start_ladder(api, seeded)

    assert second.status_code == 409
    assert second.json() == {"detail": "ActiveLadderExists", "game_id": first["id"]}


async def test_a_ladder_belongs_to_its_owner_only(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    await logged_in(api, db_session)
    game = (await start_ladder(api, seeded)).json()

    await logged_in(api, db_session)  # somebody else
    for method, path in [("GET", "question"), ("GET", ""), ("POST", "resign")]:
        resp = await api.request(method, f"/api/games/{game['id']}/{path}".rstrip("/"))
        assert resp.status_code == 404


# --- a full game and what the responses reveal ---------------------------------------------


async def test_full_ladder_over_http(api: AsyncClient, db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    await logged_in(api, db_session)
    game = (await start_ladder(api, seeded)).json()
    assert game["mode"] == "ladder" and game["score"] == 0
    assert game["lifelines_available"] == ["fifty_fifty", "swap"]

    for _ in range(12):
        _, _, resp = await play(api, seeded, game["id"])
        assert resp.json()["is_correct"]

    final = resp.json()["state"]
    assert final["status"] == "finished" and final["score"] == 7800
    assert (await api.get(f"/api/games/{game['id']}/question")).status_code == 409


async def test_ladder_responses_leak_nothing_about_the_answer(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    await logged_in(api, db_session)
    game = (await start_ladder(api, seeded)).json()

    question = await api.get(f"/api/games/{game['id']}/question")
    body = question.json()
    assert set(body) == QUESTION_KEYS
    assert body["time_limit_s"] == 30 and body["seconds_left"] <= 30
    _options, _correct, explanation = seeded.by_body[body["body_md"]]
    raw = question.text.lower()
    assert explanation.lower() not in raw
    for forbidden in ("correct", "explanation", "is_correct", "answer"):
        assert forbidden not in raw

    lifeline = await api.post(
        f"/api/games/{game['id']}/lifeline", json={"type": "fifty_fifty", "position": 1}
    )
    assert set(lifeline.json()) == QUESTION_KEYS
    assert "correct" not in lifeline.text.lower()
    state = (await api.get(f"/api/games/{game['id']}")).text.lower()
    assert "correct_index" not in state and "explanation" not in state


async def test_mixed_ladder_can_be_started_without_a_category(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    await logged_in(api, db_session)
    resp = await start_ladder(api, seeded, mixed=True)
    assert resp.status_code == 201


# --- criterion: late answers are wrong, even from a manipulated client ---------------------


async def test_a_late_answer_is_wrong_even_with_the_correct_index(
    api: AsyncClient, db_session: AsyncSession, clock: FakeClock
) -> None:
    seeded = await seed_category(db_session)
    await logged_in(api, db_session)
    game = (await start_ladder(api, seeded)).json()
    q = (await api.get(f"/api/games/{game['id']}/question")).json()
    options, correct_canonical, _ = seeded.by_body[q["body_md"]]
    right = q["options"].index(options[correct_canonical])

    clock.advance(45)  # the player stalled (or froze the page timer in devtools)
    resp = await api.post(
        f"/api/games/{game['id']}/answer",
        # Extra fields a manipulated client might invent are ignored: time is never client input.
        json={"position": 1, "chosen_index": right, "elapsed": 1, "answered_at": "2026-03-01"},
    )

    assert resp.status_code == 200
    assert resp.json()["is_correct"] is False
    assert resp.json()["state"]["status"] == "finished"
    assert resp.json()["state"]["score"] == 0


async def test_remaining_time_is_reported_by_the_server(
    api: AsyncClient, db_session: AsyncSession, clock: FakeClock
) -> None:
    seeded = await seed_category(db_session)
    await logged_in(api, db_session)
    game = (await start_ladder(api, seeded)).json()
    assert (await api.get(f"/api/games/{game['id']}/question")).json()["seconds_left"] == 30

    clock.advance(10)
    refreshed = (await api.get(f"/api/games/{game['id']}/question")).json()
    assert refreshed["seconds_left"] == 20  # a refresh does not restart the clock

    clock.advance(40)
    assert (await api.get(f"/api/games/{game['id']}")).json()["status"] == "finished"


# --- criterion: lifelines work once --------------------------------------------------------


async def test_lifelines_over_http_work_once(api: AsyncClient, db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    await logged_in(api, db_session)
    gid = (await start_ladder(api, seeded)).json()["id"]
    await api.get(f"/api/games/{gid}/question")

    first = await api.post(
        f"/api/games/{gid}/lifeline", json={"type": "fifty_fifty", "position": 1}
    )
    assert first.status_code == 200 and len(first.json()["hidden_options"]) == 2
    retry = await api.post(
        f"/api/games/{gid}/lifeline", json={"type": "fifty_fifty", "position": 1}
    )
    assert retry.json()["hidden_options"] == first.json()["hidden_options"]
    assert (await api.get(f"/api/games/{gid}")).json()["lifelines_available"] == ["swap"]

    await play(api, seeded, gid)
    await api.get(f"/api/games/{gid}/question")
    again = await api.post(
        f"/api/games/{gid}/lifeline", json={"type": "fifty_fifty", "position": 2}
    )
    assert again.status_code == 409
    assert again.json()["detail"] == "LifelineAlreadyUsed"


async def test_lifeline_input_is_validated(api: AsyncClient, db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    await logged_in(api, db_session)
    gid = (await start_ladder(api, seeded)).json()["id"]
    await api.get(f"/api/games/{gid}/question")
    bad_type = await api.post(f"/api/games/{gid}/lifeline", json={"type": "phone", "position": 1})
    assert bad_type.status_code == 422
    stale = await api.post(f"/api/games/{gid}/lifeline", json={"type": "swap", "position": 7})
    assert stale.status_code == 409


async def test_learning_has_no_lifelines_or_resign(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    await logged_in(api, db_session)
    gid = (
        await api.post(
            "/api/games",
            json={
                "mode": "learning",
                "track_slug": seeded.track_slug,
                "category_slug": seeded.category_slug,
            },
        )
    ).json()["id"]
    await api.get(f"/api/games/{gid}/question")
    swap = await api.post(f"/api/games/{gid}/lifeline", json={"type": "swap", "position": 1})
    assert swap.status_code == 400
    assert (await api.post(f"/api/games/{gid}/resign")).status_code == 400


# --- resign --------------------------------------------------------------------------------


async def test_resign_keeps_the_score(api: AsyncClient, db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    await logged_in(api, db_session)
    gid = (await start_ladder(api, seeded)).json()["id"]
    for _ in range(3):
        await play(api, seeded, gid)
    await api.get(f"/api/games/{gid}/question")

    resp = await api.post(f"/api/games/{gid}/resign")

    assert resp.status_code == 200
    assert resp.json()["status"] == "finished" and resp.json()["score"] == 600
    assert (await api.post(f"/api/games/{gid}/resign")).status_code == 409
