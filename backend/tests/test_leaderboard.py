import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import GameSession, User
from app.services import leaderboard as service
from app.services.leaderboard import Scope, season_bounds
from tests.factories import Seeded, make_user, seed_category

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


# --- season boundaries (pure) --------------------------------------------------------------


def test_season_is_the_calendar_month_in_warsaw_time() -> None:
    start, end = season_bounds(NOW)
    # December: Warsaw is UTC+1, so the month starts at 23:00 UTC on 30 November.
    assert start == datetime(2026, 11, 30, 23, 0, tzinfo=UTC)
    assert end == datetime(2026, 12, 31, 23, 0, tzinfo=UTC)


def test_season_boundaries_follow_daylight_saving_time() -> None:
    start, end = season_bounds(datetime(2026, 7, 10, tzinfo=UTC))  # CEST is UTC+2
    assert start == datetime(2026, 6, 30, 22, 0, tzinfo=UTC)
    assert end == datetime(2026, 7, 31, 22, 0, tzinfo=UTC)


def test_a_moment_after_new_year_in_warsaw_is_still_december_in_utc() -> None:
    now = datetime(2026, 12, 31, 23, 30, tzinfo=UTC)  # 00:30 on 1 January in Warsaw
    start, end = season_bounds(now)
    assert start == datetime(2026, 12, 31, 23, 0, tzinfo=UTC)
    assert end == datetime(2027, 1, 31, 23, 0, tzinfo=UTC)
    assert service.season_label(now) == "2027-01"


# --- helpers -------------------------------------------------------------------------------


async def make_player(session: AsyncSession, name: str | None = "x") -> User:
    nick = None if name is None else f"{name}-{uuid.uuid4().hex[:6]}"
    user, _ = await make_user(session, display_name=nick)
    return user


async def add_game(
    session: AsyncSession,
    user: User,
    seeded: Seeded | None,
    score: int,
    finished_at: datetime = NOW,
    *,
    mode: str = "ladder",
    status: str = "finished",
) -> None:
    session.add(
        GameSession(
            user_id=user.id,
            mode=mode,
            category_id=seeded.category.id if seeded else None,
            status=status,
            score=score,
            finished_at=finished_at if status == "finished" else None,
        )
    )
    await session.flush()


async def board(
    session: AsyncSession, seeded: Seeded, scope: Scope = Scope.ALL_TIME, **kwargs: object
) -> tuple[list[service.LeaderboardRow], bool]:
    return await service.leaderboard(
        session,
        scope=scope,
        now=kwargs.pop("now", NOW),  # type: ignore[arg-type]
        category_id=seeded.category.id,
        **kwargs,  # type: ignore[arg-type]
    )


# --- ranking rules -------------------------------------------------------------------------


@pytest.mark.db
async def test_each_player_appears_once_with_their_best_game(db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    a, b = await make_player(db_session, "a"), await make_player(db_session, "b")
    for score in (1000, 3600, 600):
        await add_game(db_session, a, seeded, score)
    await add_game(db_session, b, seeded, 2800)

    rows, has_more = await board(db_session, seeded)

    assert [(r.display_name, r.score, r.rank) for r in rows] == [
        (a.display_name, 3600, 1),
        (b.display_name, 2800, 2),
    ]
    assert not has_more


@pytest.mark.db
async def test_a_tie_is_won_by_whoever_reached_the_score_first(db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    early, late = await make_player(db_session, "early"), await make_player(db_session, "late")
    await add_game(db_session, late, seeded, 1000, NOW)
    await add_game(db_session, early, seeded, 1000, NOW - timedelta(days=2))

    rows, _ = await board(db_session, seeded)

    assert [r.display_name for r in rows] == [early.display_name, late.display_name]


@pytest.mark.db
async def test_only_finished_scoring_ladder_games_of_visible_players_count(
    db_session: AsyncSession,
) -> None:
    seeded = await seed_category(db_session)
    ok = await make_player(db_session, "ok")
    await add_game(db_session, ok, seeded, 500)

    zero = await make_player(db_session, "zero")
    await add_game(db_session, zero, seeded, 0)
    active = await make_player(db_session, "active")
    await add_game(db_session, active, seeded, 900, status="active")
    learner = await make_player(db_session, "learner")
    await add_game(db_session, learner, seeded, 900, mode="learning")
    nameless = await make_player(db_session, None)
    await add_game(db_session, nameless, seeded, 900)
    deleted = await make_player(db_session, "gone")
    deleted.deleted_at = NOW
    await add_game(db_session, deleted, seeded, 900)

    rows, _ = await board(db_session, seeded)

    assert [r.display_name for r in rows] == [ok.display_name]


@pytest.mark.db
async def test_a_category_board_excludes_mixed_games(db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    mixed_player = await make_player(db_session, "mixed")
    await add_game(db_session, mixed_player, None, 7800)  # a mixed ladder has no category

    rows, _ = await board(db_session, seeded)

    assert rows == []


# --- season versus all-time ----------------------------------------------------------------


@pytest.mark.db
async def test_season_counts_only_the_current_month_all_time_counts_everything(
    db_session: AsyncSession,
) -> None:
    seeded = await seed_category(db_session)
    veteran, newcomer = await make_player(db_session, "vet"), await make_player(db_session, "new")
    await add_game(db_session, veteran, seeded, 7800, NOW - timedelta(days=60))  # old record
    await add_game(db_session, veteran, seeded, 600, NOW - timedelta(days=1))
    await add_game(db_session, newcomer, seeded, 1000, NOW - timedelta(days=2))

    season, _ = await board(db_session, seeded, Scope.SEASON)
    all_time, _ = await board(db_session, seeded, Scope.ALL_TIME)

    assert [(r.display_name, r.score) for r in season] == [
        (newcomer.display_name, 1000),
        (veteran.display_name, 600),  # the old 7800 does not count this month
    ]
    assert [(r.display_name, r.score) for r in all_time][0] == (veteran.display_name, 7800)


@pytest.mark.db
async def test_the_month_changes_at_midnight_warsaw_time_not_utc(db_session: AsyncSession) -> None:
    seeded = await seed_category(db_session)
    in_december = await make_player(db_session, "dec")
    in_november = await make_player(db_session, "nov")
    # 00:30 on 1 December in Warsaw is still 30 November in UTC.
    await add_game(db_session, in_december, seeded, 500, datetime(2026, 11, 30, 23, 30, tzinfo=UTC))
    await add_game(db_session, in_november, seeded, 800, datetime(2026, 11, 30, 22, 30, tzinfo=UTC))

    rows, _ = await board(db_session, seeded, Scope.SEASON)

    assert [r.display_name for r in rows] == [in_december.display_name]


# --- paging --------------------------------------------------------------------------------


@pytest.mark.db
async def test_pages_do_not_overlap_or_skip_and_report_whether_more_follow(
    db_session: AsyncSession,
) -> None:
    seeded = await seed_category(db_session)
    players = [await make_player(db_session, f"p{i}") for i in range(5)]
    for i, p in enumerate(players):
        await add_game(db_session, p, seeded, 100 * (i + 1))

    first, more1 = await board(db_session, seeded, limit=2, offset=0)
    second, more2 = await board(db_session, seeded, limit=2, offset=2)
    third, more3 = await board(db_session, seeded, limit=2, offset=4)

    assert [r.rank for r in first + second + third] == [1, 2, 3, 4, 5]
    assert [r.score for r in first + second + third] == [500, 400, 300, 200, 100]
    assert (more1, more2, more3) == (True, True, False)


# --- HTTP ----------------------------------------------------------------------------------


@pytest.mark.db
async def test_public_endpoint_returns_nicknames_and_never_emails(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    player = await make_player(db_session, "star")
    await add_game(db_session, player, seeded, 3600, datetime.now(UTC))  # no login needed

    resp = await api.get(
        "/api/leaderboard",
        params={
            "scope": "season",
            "track_slug": seeded.track_slug,
            "category_slug": seeded.category_slug,
        },
    )

    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"scope", "season", "entries", "has_more", "limit", "offset"}
    assert body["scope"] == "season" and len(body["season"]) == 7
    [entry] = body["entries"]
    assert set(entry) == {"rank", "display_name", "score", "finished_at"}
    assert entry["display_name"] == player.display_name and entry["score"] == 3600
    assert "@" not in resp.text and "email" not in resp.text.lower()


@pytest.mark.db
async def test_all_time_scope_has_no_season_label(api: AsyncClient) -> None:
    resp = await api.get("/api/leaderboard", params={"scope": "all_time", "limit": 5})
    assert resp.status_code == 200
    assert resp.json()["season"] is None and resp.json()["limit"] == 5


@pytest.mark.db
async def test_invalid_leaderboard_requests_are_rejected(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    assert (await api.get("/api/leaderboard", params={"track_slug": "x"})).status_code == 422
    assert (await api.get("/api/leaderboard", params={"scope": "decade"})).status_code == 422
    assert (await api.get("/api/leaderboard", params={"limit": 500})).status_code == 422
    assert (await api.get("/api/leaderboard", params={"offset": -1})).status_code == 422
    missing = await api.get(
        "/api/leaderboard", params={"track_slug": seeded.track_slug, "category_slug": "nope"}
    )
    assert missing.status_code == 404
