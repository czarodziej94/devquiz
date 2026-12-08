"""DELETE /me: anonymized, off the leaderboard, no tie to the e-mail."""

import uuid
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Entitlement,
    GameSession,
    OAuthAccount,
    Question,
    QuestionReport,
    User,
    UserQuestionState,
    UserSession,
)
from app.services import auth
from tests.factories import Seeded, make_user, seed_category
from tests.test_auth import ORIGIN, login_as, profile

pytestmark = pytest.mark.db


async def finished_ladder(session: AsyncSession, user: User, seeded: Seeded, score: int) -> None:
    session.add(
        GameSession(
            user_id=user.id,
            mode="ladder",
            category_id=seeded.category.id,
            status="finished",
            score=score,
            finished_at=datetime.now(UTC),
        )
    )
    await session.flush()


async def ranking_names(api: AsyncClient, seeded: Seeded) -> list[str]:
    resp = await api.get(
        "/api/leaderboard",
        params={
            "scope": "all_time",
            "track_slug": seeded.track_slug,
            "category_slug": seeded.category_slug,
        },
    )
    return [e["display_name"] for e in resp.json()["entries"]]


async def test_deleted_account_disappears_from_the_leaderboard(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    user, token = await make_user(db_session, display_name=f"Gone-{uuid.uuid4().hex[:6]}")
    await finished_ladder(db_session, user, seeded, 900)
    assert user.display_name in await ranking_names(api, seeded)

    login_as(api, token)
    resp = await api.delete("/api/me")

    assert resp.status_code == 204
    assert await ranking_names(api, seeded) == []


async def test_nothing_in_the_database_ties_the_account_to_the_email(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session, approved=1)
    p = profile(f"real-{uuid.uuid4().hex[:8]}@example.com")
    user = await auth.login_or_create(db_session, p)
    token = await auth.create_session(db_session, user)
    user.display_name = f"Gone-{uuid.uuid4().hex[:6]}"
    question = await db_session.scalar(
        select(Question).where(Question.category_id == seeded.category.id)
    )
    assert question is not None
    db_session.add_all(
        [
            Entitlement(
                user_id=user.id, resource_type="category", resource_id=uuid.uuid4(), source="points"
            ),
            UserQuestionState(
                user_id=user.id,
                question_id=question.id,
                box=1,
                due_at=datetime.now(UTC),
            ),
            QuestionReport(
                question_id=question.id, user_id=user.id, reason="other", comment="I am Jan K."
            ),
        ]
    )
    await finished_ladder(db_session, user, seeded, 500)
    await db_session.flush()

    user_id = user.id
    login_as(api, token)
    assert (await api.delete("/api/me")).status_code == 204
    db_session.expire_all()

    row = await db_session.get_one(User, user_id)
    assert row.email != p.email
    assert row.email.endswith("@deleted.invalid")
    assert row.display_name is None
    assert row.deleted_at is not None
    for model in (OAuthAccount, UserSession, Entitlement, UserQuestionState):
        count = await db_session.scalar(
            select(func.count()).select_from(model).where(model.user_id == user_id)
        )
        assert count == 0, model.__name__
    report = await db_session.scalar(
        select(QuestionReport).where(QuestionReport.user_id == user.id)
    )
    assert report is not None and report.comment is None
    # The history stays (per-question statistics), but it belongs to nobody identifiable.
    games = await db_session.scalar(
        select(func.count()).select_from(GameSession).where(GameSession.user_id == user_id)
    )
    assert games == 1


async def test_the_old_session_stops_working_and_the_cookie_is_cleared(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    _, token = await make_user(db_session, display_name="Ala")
    login_as(api, token)

    resp = await api.delete("/api/me")

    assert (
        'dq_session=""' in resp.headers["set-cookie"] or "Max-Age=0" in resp.headers["set-cookie"]
    )
    api.cookies.set("dq_session", token)  # a stolen or stale copy of the cookie
    assert (await api.get("/api/me")).status_code == 401


async def test_logging_in_again_with_the_same_provider_identity_makes_a_new_account(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    p = profile(f"back-{uuid.uuid4().hex[:8]}@example.com")
    old = await auth.login_or_create(db_session, p)
    token = await auth.create_session(db_session, old)
    old_id = old.id
    login_as(api, token)
    await api.delete("/api/me")
    db_session.expire_all()

    new = await auth.login_or_create(db_session, p)

    assert new.id != old_id
    assert new.email == p.email
    assert new.permanent_points == 0 and new.display_name is None


async def test_an_active_ladder_is_abandoned_so_it_cannot_hold_the_slot(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    user, token = await make_user(db_session, display_name="Ala")
    game = GameSession(user_id=user.id, mode="ladder", category_id=seeded.category.id)
    db_session.add(game)
    await db_session.flush()

    game_id = game.id
    login_as(api, token)
    await api.delete("/api/me")
    db_session.expire_all()

    assert (await db_session.get_one(GameSession, game_id)).status == "abandoned"


async def test_deleting_requires_the_origin_header(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    user, token = await make_user(db_session, display_name="Ala")
    login_as(api, token, origin=False)

    resp = await api.delete("/api/me")

    assert resp.status_code == 403
    assert (await db_session.get_one(User, user.id)).deleted_at is None
    assert ORIGIN  # the header is what makes the difference, not the cookie
