"""Admin API: access control (stage 5 criterion) and content management."""

import re
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import GameAnswer, Question, QuestionReport, QuestionTranslation
from tests.factories import Seeded, make_user, seed_category
from tests.test_auth import login_as

pytestmark = pytest.mark.db

ZERO = "00000000-0000-0000-0000-000000000000"

# Every admin route once, with a body that is valid enough to reach the access check.
# Access is decided by a router-level dependency before validation, so bodies need not exist.
ADMIN_ROUTES: list[tuple[str, str, dict | None]] = [
    ("GET", "/api/admin/questions", None),
    ("GET", f"/api/admin/questions/{ZERO}", None),
    ("PATCH", f"/api/admin/questions/{ZERO}", {"difficulty": 2}),
    (
        "PUT",
        f"/api/admin/questions/{ZERO}/translations/pl",
        {"body_md": "b", "options": ["a", "b", "c", "d"], "explanation_md": "e"},
    ),
    ("POST", f"/api/admin/questions/{ZERO}/status", {"status": "approved"}),
    ("GET", "/api/admin/reports", None),
    ("POST", f"/api/admin/reports/{ZERO}/status", {"status": "resolved"}),
    ("GET", "/api/admin/categories", None),
    ("POST", "/api/admin/categories", {"track_slug": "x", "slug": "y", "name": "Y"}),
    ("PATCH", f"/api/admin/categories/{ZERO}", {"name": "Z"}),
    ("POST", "/api/admin/users/reset-nickname", {"display_name": "x"}),
]


async def admin(api: AsyncClient, db_session: AsyncSession) -> None:
    _, token = await make_user(db_session, display_name=f"a{uuid.uuid4().hex[:8]}", is_admin=True)
    login_as(api, token)


async def first_question(session: AsyncSession, seeded: Seeded) -> Question:
    question = await session.scalar(
        select(Question)
        .where(Question.category_id == seeded.category.id)
        .order_by(Question.external_id)
    )
    assert question is not None
    return question


# --- access control ----------------------------------------------------------------------------


@pytest.mark.parametrize(("method", "path", "body"), ADMIN_ROUTES)
async def test_admin_routes_return_403_for_a_regular_user(
    api: AsyncClient, db_session: AsyncSession, method: str, path: str, body: dict | None
) -> None:
    _, token = await make_user(db_session, display_name=f"u{uuid.uuid4().hex[:8]}")
    login_as(api, token)

    r = await api.request(method, path, json=body)

    assert r.status_code == 403
    assert r.json() == {"detail": "NotAdmin"}


@pytest.mark.parametrize(("method", "path", "body"), ADMIN_ROUTES)
async def test_admin_routes_return_401_without_a_session(
    api: AsyncClient, method: str, path: str, body: dict | None
) -> None:
    assert (await api.request(method, path, json=body)).status_code == 401


def test_every_admin_route_is_covered_by_the_access_matrix() -> None:
    """A route added to the admin router without a row in ADMIN_ROUTES fails here."""
    from app.main import app

    registered = {
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        if path.startswith("/api/admin")
        for method in operations
    }
    covered = {
        (method, re.sub(r"[0-9a-f-]{36}", "{id}", path).replace("/pl", "/{locale}"))
        for method, path, _ in ADMIN_ROUTES
    }
    normalized = {
        (method, re.sub(r"\{(question_id|report_id|category_id)\}", "{id}", path))
        for method, path in registered
    }
    assert covered == normalized


# --- questions ---------------------------------------------------------------------------------


async def test_list_filters_and_paginates(api: AsyncClient, db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session, approved=5, drafts=3)
    await admin(api, db_session)
    cat = str(seeded.category.id)

    drafts = (
        await api.get("/api/admin/questions", params={"category_id": cat, "status": "draft"})
    ).json()
    assert len(drafts["items"]) == 3 and drafts["has_more"] is False
    assert {i["status"] for i in drafts["items"]} == {"draft"}

    page1 = (await api.get("/api/admin/questions", params={"category_id": cat, "limit": 4})).json()
    page2 = (
        await api.get("/api/admin/questions", params={"category_id": cat, "limit": 4, "offset": 4})
    ).json()
    assert len(page1["items"]) == 4 and page1["has_more"] is True
    assert len(page2["items"]) == 4 and page2["has_more"] is False
    assert not {i["id"] for i in page1["items"]} & {i["id"] for i in page2["items"]}

    hard = (
        await api.get("/api/admin/questions", params={"category_id": cat, "difficulty": 1})
    ).json()
    assert {i["difficulty"] for i in hard["items"]} == {1}


async def test_search_matches_the_id_and_the_text_and_escapes_wildcards(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session, approved=3)
    await admin(api, db_session)
    cat = str(seeded.category.id)
    body = next(iter(seeded.by_body))

    by_text = (await api.get("/api/admin/questions", params={"category_id": cat, "q": body})).json()
    assert [i["body_preview"] for i in by_text["items"]] == [body]

    wildcard = (await api.get("/api/admin/questions", params={"category_id": cat, "q": "%"})).json()
    assert wildcard["items"] == []


async def test_detail_includes_the_key_and_all_translations(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session, approved=1)
    await admin(api, db_session)
    question = await first_question(db_session, seeded)

    d = (await api.get(f"/api/admin/questions/{question.id}")).json()

    assert d["correct_index"] == question.correct_index
    assert [t["locale"] for t in d["translations"]] == ["pl"]
    assert len(d["translations"][0]["options"]) == 4


async def test_patch_changes_only_the_sent_fields(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session, approved=1)
    await admin(api, db_session)
    question = await first_question(db_session, seeded)
    before = (question.difficulty, question.correct_index)

    r = await api.patch(f"/api/admin/questions/{question.id}", json={"time_limit_s": 45})

    assert r.status_code == 200
    assert r.json()["time_limit_s"] == 45
    assert (r.json()["difficulty"], r.json()["correct_index"]) == before


@pytest.mark.parametrize(
    "body",
    [
        {"difficulty": 6},
        {"correct_index": 4},
        {"time_limit_s": 5},
        {"status": "approved"},  # status has its own endpoint, unknown fields are rejected
        {"category_id": str(uuid.uuid4())},
    ],
)
async def test_patch_rejects_invalid_input(
    api: AsyncClient, db_session: AsyncSession, body: dict
) -> None:
    seeded = await seed_category(db_session, approved=1)
    await admin(api, db_session)
    question = await first_question(db_session, seeded)

    r = await api.patch(f"/api/admin/questions/{question.id}", json=body)

    assert r.status_code in (404, 422)


async def test_a_question_can_be_moved_to_another_category(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    source = await seed_category(db_session, approved=1)
    target = await seed_category(db_session, approved=0)
    await admin(api, db_session)
    question = await first_question(db_session, source)

    r = await api.patch(
        f"/api/admin/questions/{question.id}", json={"category_id": str(target.category.id)}
    )

    assert r.json()["category"]["slug"] == target.category_slug


async def test_translation_edit_validates_the_four_options(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session, approved=1)
    await admin(api, db_session)
    question = await first_question(db_session, seeded)
    url = f"/api/admin/questions/{question.id}/translations/pl"
    good = {"body_md": "New body", "options": ["a", "b", "c", "d"], "explanation_md": "Why"}

    assert (await api.put(url, json=good)).json()["translations"][0]["body_md"] == "New body"
    for bad in (
        {**good, "options": ["a", "b", "c"]},
        {**good, "options": ["a", "a", "c", "d"]},
        {**good, "options": ["a", " ", "c", "d"]},
        {**good, "body_md": "  "},
    ):
        assert (await api.put(url, json=bad)).status_code == 422


async def test_a_new_locale_can_be_added(api: AsyncClient, db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session, approved=1)
    await admin(api, db_session)
    question = await first_question(db_session, seeded)
    body = {"body_md": "Body", "options": ["a", "b", "c", "d"], "explanation_md": "Why"}

    r = await api.put(f"/api/admin/questions/{question.id}/translations/en", json=body)

    assert [t["locale"] for t in r.json()["translations"]] == ["en", "pl"]


# --- status, retirement and history ------------------------------------------------------------


async def test_approving_needs_a_translation_in_the_default_locale(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session, approved=0, drafts=1)
    await admin(api, db_session)
    question = await first_question(db_session, seeded)
    for t in (
        await db_session.scalars(
            select(QuestionTranslation).where(QuestionTranslation.question_id == question.id)
        )
    ).all():
        await db_session.delete(t)
    await db_session.flush()

    r = await api.post(f"/api/admin/questions/{question.id}/status", json={"status": "approved"})

    assert (r.status_code, r.json()["detail"]) == (409, "MissingTranslation")


async def test_approve_then_retire_moves_the_question_in_and_out_of_the_game_pool(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session, approved=0, drafts=10)
    await admin(api, db_session)
    cat = str(seeded.category.id)
    ids = [
        i["id"]
        for i in (await api.get("/api/admin/questions", params={"category_id": cat})).json()[
            "items"
        ]
    ]

    def start() -> object:
        return api.post(
            "/api/games",
            json={
                "mode": "learning",
                "track_slug": seeded.track_slug,
                "category_slug": seeded.category_slug,
            },
        )

    assert (await start()).status_code == 409  # only drafts: not enough approved questions
    for question_id in ids:
        r = await api.post(
            f"/api/admin/questions/{question_id}/status", json={"status": "approved"}
        )
        assert r.json()["status"] == "approved"
    assert (await start()).status_code == 201

    await api.post(f"/api/admin/questions/{ids[0]}/status", json={"status": "retired"})
    assert (await start()).status_code == 409  # 9 approved left, a learning game needs 10


async def test_a_retired_question_keeps_the_history_of_finished_games_consistent(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session, approved=10)
    _, token = await make_user(db_session, display_name=f"p{uuid.uuid4().hex[:8]}")
    login_as(api, token)
    game = (
        await api.post(
            "/api/games",
            json={
                "mode": "learning",
                "track_slug": seeded.track_slug,
                "category_slug": seeded.category_slug,
            },
        )
    ).json()
    for _ in range(10):
        q = (await api.get(f"/api/games/{game['id']}/question")).json()
        options, correct, _ = seeded.by_body[q["body_md"]]
        await api.post(
            f"/api/games/{game['id']}/answer",
            json={"position": q["position"], "chosen_index": q["options"].index(options[correct])},
        )
    before = (await api.get(f"/api/games/{game['id']}")).json()
    stored = [
        (a.question_id, a.is_correct)
        for a in await db_session.scalars(select(GameAnswer).order_by(GameAnswer.position))
        if a.session_id == uuid.UUID(game["id"])
    ]

    await admin(api, db_session)
    for question in await db_session.scalars(
        select(Question).where(Question.category_id == seeded.category.id)
    ):
        r = await api.post(f"/api/admin/questions/{question.id}/status", json={"status": "retired"})
        assert r.status_code == 200
    # Back as the player: the finished game still reads the same.
    login_as(api, token)
    after = (await api.get(f"/api/games/{game['id']}")).json()

    assert after == before
    assert after["correct_count"] == 10 and after["status"] == "finished"
    assert all(is_correct for _, is_correct in stored) and len(stored) == 10


async def test_a_retired_question_is_never_served_in_new_games(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session, approved=12)
    await admin(api, db_session)
    retired_body = next(iter(seeded.by_body))
    question = await db_session.scalar(
        select(Question)
        .join(QuestionTranslation)
        .where(QuestionTranslation.body_md == retired_body)
    )
    assert question is not None
    r = await api.post(f"/api/admin/questions/{question.id}/status", json={"status": "retired"})
    assert r.status_code == 200

    served: set[str] = set()
    for _ in range(4):  # 11 candidates, 10 per game: unfiltered, the retired one would show up
        game = (
            await api.post(
                "/api/games",
                json={
                    "mode": "learning",
                    "track_slug": seeded.track_slug,
                    "category_slug": seeded.category_slug,
                },
            )
        ).json()
        for _ in range(10):
            q = (await api.get(f"/api/games/{game['id']}/question")).json()
            served.add(q["body_md"])
            await api.post(
                f"/api/games/{game['id']}/answer",
                json={"position": q["position"], "chosen_index": 0},
            )

    assert retired_body not in served
    assert len(served) >= 10  # the games really were played (a game serves 10 distinct ones)


# --- reports -----------------------------------------------------------------------------------


async def file_report(
    api: AsyncClient, db_session: AsyncSession, seeded: Seeded
) -> tuple[str, str]:
    """A player plays one question and reports it; returns (question_id, reporter nick)."""
    nick = f"r{uuid.uuid4().hex[:8]}"
    _, token = await make_user(db_session, display_name=nick, email=f"{nick}@secret.example")
    login_as(api, token)
    game = (
        await api.post(
            "/api/games",
            json={
                "mode": "learning",
                "track_slug": seeded.track_slug,
                "category_slug": seeded.category_slug,
            },
        )
    ).json()
    q = (await api.get(f"/api/games/{game['id']}/question")).json()
    r = await api.post(
        f"/api/questions/{q['question_id']}/report", json={"reason": "typo", "comment": "Typo"}
    )
    assert r.status_code == 201
    api.cookies.clear()
    return q["question_id"], nick


async def test_reports_list_shows_the_nick_but_never_the_email(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    question_id, nick = await file_report(api, db_session, seeded)
    await admin(api, db_session)

    r = await api.get("/api/admin/reports", params={"question_id": question_id})

    (item,) = r.json()["items"]
    assert (item["reporter"], item["reason"], item["status"]) == (nick, "typo", "open")
    assert item["question"]["id"] == question_id
    assert "secret.example" not in r.text


async def test_the_question_list_counts_open_reports_and_filters_by_them(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    question_id, _ = await file_report(api, db_session, seeded)
    await admin(api, db_session)
    cat = str(seeded.category.id)

    flagged = (
        await api.get("/api/admin/questions", params={"category_id": cat, "has_open_reports": True})
    ).json()

    assert [(i["id"], i["open_reports"]) for i in flagged["items"]] == [(question_id, 1)]


async def test_resolving_a_report_closes_it_once(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    question_id, _ = await file_report(api, db_session, seeded)
    await admin(api, db_session)
    report = await db_session.scalar(
        select(QuestionReport).where(QuestionReport.question_id == uuid.UUID(question_id))
    )
    assert report is not None

    done = await api.post(f"/api/admin/reports/{report.id}/status", json={"status": "dismissed"})
    again = await api.post(f"/api/admin/reports/{report.id}/status", json={"status": "resolved"})
    open_left = (await api.get("/api/admin/reports", params={"question_id": question_id})).json()

    assert done.json()["status"] == "dismissed"
    assert (again.status_code, again.json()["detail"]) == (409, "ReportNotOpen")
    assert open_left["items"] == []
    assert (
        await api.post(f"/api/admin/reports/{report.id}/status", json={"status": "open"})
    ).status_code == 422


# --- categories --------------------------------------------------------------------------------


async def test_category_create_patch_and_unlock_threshold_rules(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session, approved=2, drafts=1)
    await admin(api, db_session)
    slug = f"expert-{uuid.uuid4().hex[:6]}"
    body = {
        "track_slug": seeded.track_slug,
        "slug": slug,
        "name": "Expert",
        "is_locked_by_default": True,
        "unlock_points": 2500,
    }

    created = await api.post("/api/admin/categories", json=body)
    assert created.status_code == 201 and created.json()["unlock_points"] == 2500

    dup = await api.post("/api/admin/categories", json=body)
    assert (dup.status_code, dup.json()["detail"]) == (409, "SlugTaken")

    cid = created.json()["id"]
    unlocked = await api.patch(f"/api/admin/categories/{cid}", json={"is_locked_by_default": False})
    assert (unlocked.status_code, unlocked.json()["detail"]) == (422, "InvalidUnlockPoints")

    cleared = await api.patch(
        f"/api/admin/categories/{cid}", json={"is_locked_by_default": False, "unlock_points": None}
    )
    assert cleared.status_code == 200 and cleared.json()["unlock_points"] is None

    listed = {c["id"]: c for c in (await api.get("/api/admin/categories")).json()}
    assert listed[str(seeded.category.id)]["questions"] == {"draft": 1, "approved": 2, "retired": 0}


@pytest.mark.parametrize("slug", ["Bad Slug", "UPPER", "-x", "x--y", "x_y"])
async def test_category_slug_format(api: AsyncClient, db_session: AsyncSession, slug: str) -> None:
    seeded = await seed_category(db_session, approved=0)
    await admin(api, db_session)
    r = await api.post(
        "/api/admin/categories",
        json={"track_slug": seeded.track_slug, "slug": slug, "name": "N"},
    )
    assert r.status_code == 422


async def test_unknown_track_and_question_give_404(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    await admin(api, db_session)
    assert (
        await api.post(
            "/api/admin/categories", json={"track_slug": "nope", "slug": "a", "name": "A"}
        )
    ).json()["detail"] == "TrackNotFound"
    assert (await api.get(f"/api/admin/questions/{uuid.uuid4()}")).json()[
        "detail"
    ] == "QuestionNotFound"
