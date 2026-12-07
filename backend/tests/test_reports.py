"""Question reports: who may file one, and what stops spam and probing."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Question, QuestionReport
from app.models.enums import QuestionStatus
from tests.factories import Seeded, make_user, seed_category
from tests.test_auth import login_as

pytestmark = pytest.mark.db


async def play_one(api: AsyncClient, seeded: Seeded) -> str:
    """Start a learning game as the logged-in user and return the id of the served question."""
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
    return q["question_id"]


async def login(api: AsyncClient, db_session: AsyncSession) -> uuid.UUID:
    user, token = await make_user(db_session, display_name=f"p{uuid.uuid4().hex[:8]}")
    login_as(api, token)
    return user.id


async def report(api: AsyncClient, question_id: str, **body):  # noqa: ANN003, ANN201
    body.setdefault("reason", "wrong_answer")
    return await api.post(f"/api/questions/{question_id}/report", json=body)


async def test_a_player_can_report_a_question_they_were_served(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    user_id = await login(api, db_session)
    question_id = await play_one(api, seeded)

    r = await report(api, question_id, comment="  Option B is also correct.  ")

    assert r.status_code == 201
    assert r.json()["status"] == "open"
    row = await db_session.scalar(select(QuestionReport).where(QuestionReport.user_id == user_id))
    assert row is not None
    assert (str(row.question_id), row.reason, row.comment, row.status) == (
        question_id,
        "wrong_answer",
        "Option B is also correct.",
        "open",
    )


async def test_the_served_question_carries_an_id_but_nothing_about_the_answer(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    await login(api, db_session)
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
    assert "correct_index" not in q and "explanation_md" not in q
    uuid.UUID(q["question_id"])


async def test_reporting_requires_login(api: AsyncClient) -> None:
    assert (await report(api, str(uuid.uuid4()))).status_code == 401


async def test_a_question_that_was_never_served_to_the_user_looks_like_it_does_not_exist(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    other_id = await db_session.scalar(
        select(Question.id).where(Question.category_id == seeded.category.id).limit(1)
    )
    await login(api, db_session)

    unknown = await report(api, str(uuid.uuid4()))
    unseen = await report(api, str(other_id))

    assert unknown.status_code == unseen.status_code == 404
    assert unknown.json() == unseen.json() == {"detail": "QuestionNotFound"}


async def test_someone_elses_game_does_not_give_the_right_to_report(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    await login(api, db_session)
    question_id = await play_one(api, seeded)
    api.cookies.clear()
    await login(api, db_session)  # a different user

    assert (await report(api, question_id)).status_code == 404


async def test_a_second_open_report_for_the_same_question_is_rejected(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    user_id = await login(api, db_session)
    question_id = await play_one(api, seeded)
    assert (await report(api, question_id)).status_code == 201

    again = await report(api, question_id, reason="typo")

    assert again.status_code == 409
    assert again.json() == {"detail": "ReportAlreadyOpen"}
    count = await db_session.scalar(
        select(func.count()).select_from(QuestionReport).where(QuestionReport.user_id == user_id)
    )
    assert count == 1


async def test_after_the_first_report_is_handled_the_user_may_report_again(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    user_id = await login(api, db_session)
    question_id = await play_one(api, seeded)
    assert (await report(api, question_id)).status_code == 201
    await db_session.execute(
        update(QuestionReport).where(QuestionReport.user_id == user_id).values(status="resolved")
    )

    assert (await report(api, question_id, reason="typo")).status_code == 201


async def test_a_retired_question_can_still_be_reported_by_whoever_saw_it(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    await login(api, db_session)
    question_id = await play_one(api, seeded)
    await db_session.execute(
        update(Question)
        .where(Question.id == uuid.UUID(question_id))
        .values(status=QuestionStatus.RETIRED)
    )

    assert (await report(api, question_id)).status_code == 201


@pytest.mark.parametrize(
    "body",
    [
        {"reason": "nonsense"},
        {"reason": "other"},
        {"reason": "other", "comment": "   "},
        {"reason": "typo", "comment": "x" * 1001},
    ],
)
async def test_invalid_reports_are_rejected(
    api: AsyncClient, db_session: AsyncSession, body: dict[str, str]
) -> None:
    seeded = await seed_category(db_session)
    await login(api, db_session)
    question_id = await play_one(api, seeded)

    assert (await api.post(f"/api/questions/{question_id}/report", json=body)).status_code == 422


async def test_a_blank_comment_is_stored_as_no_comment(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    user_id = await login(api, db_session)
    question_id = await play_one(api, seeded)

    assert (await report(api, question_id, comment="   ")).status_code == 201

    row = await db_session.scalar(select(QuestionReport).where(QuestionReport.user_id == user_id))
    assert row is not None and row.comment is None


async def test_a_report_without_the_origin_header_is_refused(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    _, token = await make_user(db_session, display_name=f"p{uuid.uuid4().hex[:8]}")
    login_as(api, token)
    question_id = await play_one(api, seeded)
    login_as(api, token, origin=False)

    assert (await report(api, question_id)).status_code == 403
