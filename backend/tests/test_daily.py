"""Question of the day: same for everyone, no login, the answer never leaves before checking."""

import uuid
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import get_clock
from app.main import app
from app.models import Question
from tests.factories import Seeded, seed_category

pytestmark = pytest.mark.db

NOON = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


async def isolate(session: AsyncSession, seeded: Seeded) -> None:
    """Retire every other question inside this test's transaction (rolled back afterwards), so
    the pick is among the seeded ones whatever the shared dev database contains."""
    await session.execute(
        update(Question).where(Question.category_id != seeded.category.id).values(status="retired")
    )


def at(moment: datetime) -> None:
    app.dependency_overrides[get_clock] = lambda: lambda: moment


async def test_the_question_is_public_and_carries_no_answer(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session, approved=12)
    await isolate(db_session, seeded)
    at(NOON)

    resp = await api.get("/api/daily-question")

    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"date", "question_id", "category_name", "difficulty", "body_md", "options"}
    assert body["date"] == "2026-12-10"
    canonical, _, _ = seeded.by_body[body["body_md"]]
    assert sorted(body["options"]) == sorted(canonical)


async def test_everyone_gets_the_same_question_and_option_order_all_day(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session, approved=12)
    await isolate(db_session, seeded)
    at(NOON)
    first = (await api.get("/api/daily-question")).json()

    at(datetime(2026, 12, 10, 21, 0, tzinfo=UTC))  # 22:00 in Warsaw, still the same day
    later = (await api.get("/api/daily-question")).json()

    assert later == first


async def test_the_day_changes_at_midnight_in_warsaw_not_in_utc(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session, approved=12)
    await isolate(db_session, seeded)

    at(datetime(2026, 12, 10, 22, 59, tzinfo=UTC))
    before = (await api.get("/api/daily-question")).json()
    at(datetime(2026, 12, 10, 23, 1, tzinfo=UTC))  # 00:01 on 11 December in Warsaw
    after = (await api.get("/api/daily-question")).json()

    assert (before["date"], after["date"]) == ("2026-12-10", "2026-12-11")


async def test_the_pick_varies_from_day_to_day(api: AsyncClient, db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session, approved=40)
    await isolate(db_session, seeded)

    picks = set()
    for day in range(1, 11):
        at(datetime(2026, 12, day, 12, 0, tzinfo=UTC))
        picks.add((await api.get("/api/daily-question")).json()["question_id"])

    assert len(picks) > 3


async def test_only_approved_questions_from_open_categories_are_eligible(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    locked = await seed_category(db_session, approved=5, locked=True)
    drafts = await seed_category(db_session, approved=0, drafts=5)
    await isolate(db_session, locked)
    await db_session.execute(
        update(Question).where(Question.category_id == drafts.category.id).values(status="draft")
    )
    at(NOON)

    resp = await api.get("/api/daily-question")

    assert resp.status_code == 404
    assert resp.json() == {"detail": "NoDailyQuestion"}


async def test_the_answer_is_checked_on_the_server_in_displayed_order(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session, approved=12)
    await isolate(db_session, seeded)
    at(NOON)
    q = (await api.get("/api/daily-question")).json()
    canonical, correct, explanation = seeded.by_body[q["body_md"]]
    right = q["options"].index(canonical[correct])
    wrong = (right + 1) % 4

    good = await api.post(
        "/api/daily-question/answer", json={"question_id": q["question_id"], "chosen_index": right}
    )
    bad = await api.post(
        "/api/daily-question/answer", json={"question_id": q["question_id"], "chosen_index": wrong}
    )

    assert good.json() == {
        "is_correct": True,
        "correct_index": right,
        "explanation_md": explanation,
    }
    assert bad.json() == {
        "is_correct": False,
        "correct_index": right,
        "explanation_md": explanation,
    }


async def test_answering_yesterdays_question_is_a_conflict(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session, approved=40)
    await isolate(db_session, seeded)
    at(datetime(2026, 12, 10, 12, 0, tzinfo=UTC))
    seen = (await api.get("/api/daily-question")).json()
    # Find a later day with a different question, as if the page had been left open overnight.
    for day in range(11, 25):
        at(datetime(2026, 12, day, 12, 0, tzinfo=UTC))
        if (await api.get("/api/daily-question")).json()["question_id"] != seen["question_id"]:
            break

    resp = await api.post(
        "/api/daily-question/answer", json={"question_id": seen["question_id"], "chosen_index": 0}
    )

    assert resp.status_code == 409
    assert resp.json() == {"detail": "DailyQuestionExpired"}


async def test_an_unknown_question_or_bad_index_is_refused(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session, approved=12)
    await isolate(db_session, seeded)
    at(NOON)
    q = (await api.get("/api/daily-question")).json()

    unknown = await api.post(
        "/api/daily-question/answer", json={"question_id": str(uuid.uuid4()), "chosen_index": 0}
    )
    out_of_range = await api.post(
        "/api/daily-question/answer", json={"question_id": q["question_id"], "chosen_index": 4}
    )

    assert unknown.status_code == 409
    assert out_of_range.status_code == 422
