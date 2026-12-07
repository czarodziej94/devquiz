import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from tests.factories import Seeded, seed_category

pytestmark = pytest.mark.db


async def start(api: AsyncClient, seeded: Seeded, mode: str = "learning"):  # noqa: ANN201
    return await api.post(
        "/api/games",
        json={
            "mode": mode,
            "track_slug": seeded.track_slug,
            "category_slug": seeded.category_slug,
        },
    )


async def answer_for(api: AsyncClient, seeded: Seeded, game_id: str, *, correct: bool):  # noqa: ANN201
    """Fetch the pending question and answer it correctly or deliberately wrong."""
    q = (await api.get(f"/api/games/{game_id}/question")).json()
    options, correct_canonical, _ = seeded.by_body[q["body_md"]]
    correct_displayed = q["options"].index(options[correct_canonical])
    chosen = correct_displayed if correct else (correct_displayed + 1) % 4
    resp = await api.post(
        f"/api/games/{game_id}/answer", json={"position": q["position"], "chosen_index": chosen}
    )
    return q, correct_displayed, chosen, resp


# --- the three completion criteria ------------------------------------------------------


async def test_question_response_reveals_nothing_about_the_correct_option(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    game = (await start(api, seeded)).json()

    resp = await api.get(f"/api/games/{game['id']}/question")

    body = resp.json()
    assert set(body) == {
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
    # Learning has no clock and no lifelines, only the difficulty badge is new.
    assert body["time_limit_s"] is None and body["seconds_left"] is None
    assert body["hidden_options"] == [] and 1 <= body["difficulty"] <= 5
    options, _correct, explanation = seeded.by_body[body["body_md"]]
    assert sorted(body["options"]) == sorted(options)  # same options, only shuffled
    raw = resp.text.lower()
    assert explanation.lower() not in raw
    for forbidden in ("correct", "explanation", "is_correct", "answer"):
        assert forbidden not in raw
    # Same question in the state endpoint: no hints there either.
    state = (await api.get(f"/api/games/{game['id']}")).text.lower()
    assert "correct_index" not in state and "explanation" not in state


async def test_second_answer_to_the_same_question_does_not_change_the_result(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    game = (await start(api, seeded)).json()
    q, correct_displayed, _chosen, first = await answer_for(api, seeded, game["id"], correct=True)
    assert first.json()["is_correct"] is True

    wrong = (correct_displayed + 1) % 4
    second = await api.post(
        f"/api/games/{game['id']}/answer", json={"position": q["position"], "chosen_index": wrong}
    )

    assert second.status_code == 200
    assert second.json() == first.json()
    state = (await api.get(f"/api/games/{game['id']}")).json()
    assert state["answered_count"] == 1
    assert state["correct_count"] == 1


async def test_draft_questions_never_appear_in_a_game(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session, approved=10, drafts=8)
    draft_bodies = {
        body for body, (_o, _c, _e) in seeded.by_body.items() if int(body.rsplit("-", 1)[1]) >= 10
    }
    game = (await start(api, seeded)).json()

    served = []
    for _ in range(10):
        q, *_rest = await answer_for(api, seeded, game["id"], correct=True)
        served.append(q["body_md"])

    assert len(draft_bodies) == 8
    assert not set(served) & draft_bodies
    assert len(set(served)) == 10  # and no repeats


async def test_category_with_only_drafts_cannot_be_started(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session, approved=0, drafts=15)
    resp = await start(api, seeded)
    assert resp.status_code == 409
    assert resp.json() == {"detail": "NotEnoughQuestions"}


# --- the rest of the contract -----------------------------------------------------------


async def test_get_question_is_stable_across_calls(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    game = (await start(api, seeded)).json()
    first = (await api.get(f"/api/games/{game['id']}/question")).json()
    second = (await api.get(f"/api/games/{game['id']}/question")).json()
    assert first == second


async def test_answer_maps_displayed_index_to_the_canonical_one(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    game = (await start(api, seeded)).json()
    for _ in range(10):
        q, correct_displayed, chosen, resp = await answer_for(api, seeded, game["id"], correct=True)
        body = resp.json()
        assert body["is_correct"] is True
        assert body["correct_index"] == correct_displayed == chosen
        assert seeded.by_body[q["body_md"]][2] == body["explanation_md"]


async def test_wrong_answers_do_not_end_the_game_and_it_finishes_after_ten(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    game = (await start(api, seeded)).json()
    for n in range(1, 11):
        _q, correct_displayed, chosen, resp = await answer_for(
            api, seeded, game["id"], correct=False
        )
        body = resp.json()
        assert body["is_correct"] is False
        assert body["chosen_index"] == chosen
        assert body["correct_index"] == correct_displayed
        assert body["state"]["answered_count"] == n
        assert body["state"]["status"] == ("finished" if n == 10 else "active")

    final = (await api.get(f"/api/games/{game['id']}")).json()
    assert final["status"] == "finished"
    assert final["correct_count"] == 0
    assert final["score"] is None  # learning mode awards no points
    assert (await api.get(f"/api/games/{game['id']}/question")).status_code == 409


async def test_answering_a_position_that_was_not_served_is_rejected(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    game = (await start(api, seeded)).json()
    await api.get(f"/api/games/{game['id']}/question")  # serves position 1 only
    resp = await api.post(
        f"/api/games/{game['id']}/answer", json={"position": 2, "chosen_index": 0}
    )
    assert resp.status_code == 409


async def test_a_retry_cannot_answer_the_next_question(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    game = (await start(api, seeded)).json()
    await answer_for(api, seeded, game["id"], correct=True)  # position 1 answered
    await api.get(f"/api/games/{game['id']}/question")  # position 2 served, unanswered

    retry = await api.post(
        f"/api/games/{game['id']}/answer", json={"position": 1, "chosen_index": 0}
    )

    assert retry.status_code == 200
    assert retry.json()["position"] == 1
    state = (await api.get(f"/api/games/{game['id']}")).json()
    assert state["answered_count"] == 1  # position 2 is still open


async def test_another_player_cannot_see_or_answer_the_game(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    game = (await start(api, seeded)).json()
    path = f"/api/games/{game['id']}"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as stranger:
        assert (await stranger.get(f"{path}/question")).status_code == 404  # no cookie
        assert (await stranger.get(path)).status_code == 404
        started = await start(stranger, seeded)  # gets its own cookie
        assert started.status_code == 201
        assert (await stranger.get(f"{path}/question")).status_code == 404  # wrong owner
        body = {"position": 1, "chosen_index": 0}
        assert (await stranger.post(f"{path}/answer", json=body)).status_code == 404


async def test_session_cookie_is_httponly_and_stores_only_a_hash(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    resp = await start(api, seeded)
    cookie = resp.headers["set-cookie"].lower()
    assert "dq_anon=" in cookie and "httponly" in cookie and "samesite=lax" in cookie
    token = api.cookies["dq_anon"]
    row = await db_session.scalar(
        text("SELECT owner_token_hash FROM game_sessions ORDER BY created_at DESC LIMIT 1")
    )
    assert row != token and len(row) == 64


async def test_unknown_category_and_anonymous_ladder(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    missing = await api.post(
        "/api/games",
        json={"mode": "learning", "track_slug": seeded.track_slug, "category_slug": "nope"},
    )
    assert missing.status_code == 404
    # The ladder awards points, so an anonymous start is refused (401), not "unavailable".
    anon_ladder = await start(api, seeded, mode="ladder")
    assert anon_ladder.status_code == 401
    assert anon_ladder.json()["detail"] == "LoginRequired"


async def test_catalog_lists_categories_with_playable_flag(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    ok = await seed_category(db_session, approved=10, drafts=5)
    small = await seed_category(db_session, approved=9)
    locked = await seed_category(db_session, approved=10, locked=True)

    tracks = (await api.get("/api/tracks")).json()
    assert {"slug": ok.track_slug, "name": "Test track"} in tracks

    [cat] = (await api.get(f"/api/tracks/{ok.track_slug}/categories")).json()
    assert cat["question_count"] == 10  # drafts are not counted
    assert cat["playable"] is True
    [cat] = (await api.get(f"/api/tracks/{small.track_slug}/categories")).json()
    assert cat["playable"] is False
    [cat] = (await api.get(f"/api/tracks/{locked.track_slug}/categories")).json()
    assert cat["playable"] is False
    assert (await api.get("/api/tracks/unknown/categories")).status_code == 404
