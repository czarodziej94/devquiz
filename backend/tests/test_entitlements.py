"""Locked categories (stage 5 criterion: a user without the entitlement cannot start a game in
locked content) and how permanent points grant access."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Entitlement, User
from app.models.enums import GameMode
from app.services import entitlements
from app.services.game.engine import Owner
from app.services.game.pool import QuestionPool
from tests.factories import Seeded, make_user, seed_category
from tests.test_auth import login_as
from tests.test_ladder_engine import answer_current, make_engine

pytestmark = pytest.mark.db

THRESHOLD = 1000  # the score kept after reaching the first ladder checkpoint (4 correct answers)


async def locked_category(session: AsyncSession, *, unlock_points: int | None = THRESHOLD):  # noqa: ANN201
    seeded = await seed_category(session, locked=True)
    seeded.category.unlock_points = unlock_points
    await session.flush()
    return seeded


async def player(session: AsyncSession, *, points: int = 0) -> tuple[User, str]:
    user, token = await make_user(session, display_name=f"p{uuid.uuid4().hex[:8]}")
    user.permanent_points = points
    await session.flush()
    return user, token


async def start(api: AsyncClient, seeded: Seeded, mode: str):  # noqa: ANN201
    return await api.post(
        "/api/games",
        json={"mode": mode, "track_slug": seeded.track_slug, "category_slug": seeded.category_slug},
    )


async def entitlement_count(session: AsyncSession, user_id: uuid.UUID) -> int:
    return (
        await session.scalar(
            select(func.count()).select_from(Entitlement).where(Entitlement.user_id == user_id)
        )
        or 0
    )


# --- starting a game ---------------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["learning", "ladder"])
async def test_a_user_without_the_entitlement_cannot_start_a_game_in_a_locked_category(
    api: AsyncClient, db_session: AsyncSession, mode: str
) -> None:
    seeded = await locked_category(db_session)
    _, token = await player(db_session, points=THRESHOLD - 1)
    login_as(api, token)

    r = await start(api, seeded, mode)

    assert r.status_code == 403
    assert r.json() == {"detail": "CategoryLocked", "unlock_points": THRESHOLD}


async def test_an_anonymous_player_cannot_start_a_learning_game_in_a_locked_category(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await locked_category(db_session)
    assert (await start(api, seeded, "learning")).status_code == 403


async def test_a_category_without_a_threshold_cannot_be_unlocked_by_points(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await locked_category(db_session, unlock_points=None)
    _, token = await player(db_session, points=10_000_000)
    login_as(api, token)

    assert (await start(api, seeded, "learning")).status_code == 403


async def test_reaching_the_threshold_grants_access_and_records_the_source(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await locked_category(db_session)
    user, token = await player(db_session, points=THRESHOLD)
    login_as(api, token)

    assert (await start(api, seeded, "learning")).status_code == 201

    # Other locked categories in the database may also be reached by these points, so look at
    # this category's entitlement specifically.
    row = await db_session.scalar(
        select(Entitlement).where(
            Entitlement.user_id == user.id, Entitlement.resource_id == seeded.category.id
        )
    )
    assert row is not None
    assert (row.resource_type, row.source) == ("category", "points")


async def test_an_entitlement_from_another_source_opens_the_category_too(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await locked_category(db_session)
    user, token = await player(db_session, points=0)
    db_session.add(
        Entitlement(
            user_id=user.id,
            resource_type="category",
            resource_id=seeded.category.id,
            source="promo",
        )
    )
    await db_session.flush()
    login_as(api, token)

    assert (await start(api, seeded, "learning")).status_code == 201


async def test_granting_is_idempotent(db_session: AsyncSession) -> None:
    await locked_category(db_session)
    user, _ = await player(db_session, points=THRESHOLD)

    await entitlements.sync_points_entitlements(db_session, user.id)
    first = await entitlement_count(db_session, user.id)
    await entitlements.sync_points_entitlements(db_session, user.id)

    assert first >= 1
    assert await entitlement_count(db_session, user.id) == first


async def test_finishing_a_ladder_over_the_threshold_grants_the_category(
    db_session: AsyncSession,
) -> None:
    open_cat = await seed_category(db_session)
    locked = await locked_category(db_session)
    user, _ = await player(db_session)
    owner = Owner(user_id=user.id)
    engine = make_engine(db_session)

    game = await engine.start(GameMode.LADDER, open_cat.track_slug, open_cat.category_slug, owner)
    for _ in range(4):  # first checkpoint: 100+200+300+400 = 1000 points are kept
        await answer_current(engine, owner, open_cat, game.id, correct=True)
    await answer_current(engine, owner, open_cat, game.id, correct=False)

    await db_session.refresh(user)
    assert user.permanent_points == THRESHOLD
    granted = await db_session.scalar(
        select(Entitlement.id).where(
            Entitlement.user_id == user.id, Entitlement.resource_id == locked.category.id
        )
    )
    assert granted is not None


# --- mixed games -------------------------------------------------------------------------------


async def test_mixed_pool_skips_locked_categories_without_an_entitlement(
    db_session: AsyncSession,
) -> None:
    locked = await locked_category(db_session)
    user, _ = await player(db_session)
    locked_ids = set(
        await QuestionPool(db_session, "pl")
        .for_user(None)
        .candidates(locked.category.id, frozenset())
    )
    assert locked_ids  # sanity: the category does have approved questions

    for pool_user in (None, user.id):
        mixed = set(
            await QuestionPool(db_session, "pl").for_user(pool_user).candidates(None, frozenset())
        )
        assert not (mixed & locked_ids)

    db_session.add(
        Entitlement(
            user_id=user.id,
            resource_type="category",
            resource_id=locked.category.id,
            source="promo",
        )
    )
    await db_session.flush()
    entitled = set(
        await QuestionPool(db_session, "pl").for_user(user.id).candidates(None, frozenset())
    )
    assert locked_ids <= entitled


# --- catalog -----------------------------------------------------------------------------------


async def categories(api: AsyncClient, seeded: Seeded) -> dict[str, dict]:  # type: ignore[type-arg]
    r = await api.get(f"/api/tracks/{seeded.track_slug}/categories")
    assert r.status_code == 200
    return {c["slug"]: c for c in r.json()}


async def test_the_catalog_marks_locked_categories_and_shows_the_threshold(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await locked_category(db_session)
    _, token = await player(db_session, points=THRESHOLD - 1)
    login_as(api, token)

    cat = (await categories(api, seeded))[seeded.category_slug]

    assert (cat["locked"], cat["unlock_points"], cat["playable"]) == (True, THRESHOLD, False)


async def test_the_catalog_unlocks_for_a_user_over_the_threshold(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await locked_category(db_session)
    _, token = await player(db_session, points=THRESHOLD)
    login_as(api, token)

    cat = (await categories(api, seeded))[seeded.category_slug]

    assert (cat["locked"], cat["playable"]) == (False, True)


async def test_the_catalog_shows_locked_to_anonymous_visitors(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await locked_category(db_session)
    cat = (await categories(api, seeded))[seeded.category_slug]
    assert cat["locked"] is True


async def test_unlocked_categories_are_never_marked_locked(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    cat = (await categories(api, seeded))[seeded.category_slug]
    assert (cat["locked"], cat["unlock_points"], cat["playable"]) == (False, None, True)


async def test_the_catalog_lists_available_before_locked_and_locked_by_threshold(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    track = await seed_category(db_session)
    track.category.name = "M open"

    async def add(
        name: str, *, locked: bool = False, points: int | None = None, approved: int = 12
    ):  # noqa: ANN202
        seeded = await seed_category(db_session, locked=locked, approved=approved)
        seeded.category.track_id = track.category.track_id
        seeded.category.name = name
        seeded.category.unlock_points = points
        return seeded

    # Alphabetical order would be A.. B.. C.. D.. E.. M.. Z..; the expected order is different.
    await add("Z thin", approved=2)  # open, but not enough questions yet
    await add("A locked 5000", locked=True, points=5000)
    await add("B locked 1000", locked=True, points=1000)
    await add("C locked never", locked=True, points=None)
    await add("D locked 3000", locked=True, points=3000)
    await db_session.flush()

    r = await api.get(f"/api/tracks/{track.track_slug}/categories")

    assert [c["name"] for c in r.json()] == [
        "M open",
        "Z thin",
        "B locked 1000",
        "D locked 3000",
        "A locked 5000",
        "C locked never",
    ]


async def test_a_category_unlocked_by_points_moves_to_the_available_group(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    track = await seed_category(db_session)
    track.category.name = "M open"
    expert = await seed_category(db_session, locked=True)
    expert.category.track_id = track.category.track_id
    expert.category.name = "A expert"
    expert.category.unlock_points = THRESHOLD
    _, token = await player(db_session, points=THRESHOLD)
    login_as(api, token)
    await db_session.flush()

    r = await api.get(f"/api/tracks/{track.track_slug}/categories")

    # Both are available now, so they fall back to alphabetical order.
    assert [c["name"] for c in r.json()] == ["A expert", "M open"]
