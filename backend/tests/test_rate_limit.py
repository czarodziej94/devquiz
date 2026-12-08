"""Rate limiting: the window logic, the client IP and the 429 on the protected routes."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app import ratelimit
from app.config import get_settings
from app.ratelimit import Policy, SlidingWindowLimiter
from tests.factories import make_user
from tests.test_auth import login_as

# --- the window (pure) ---------------------------------------------------------------------


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_the_window_allows_the_limit_then_blocks_and_then_slides() -> None:
    clock = FakeClock()
    lim = SlidingWindowLimiter(clock)

    assert [lim.hit("k", 3, 60) for _ in range(3)] == [None, None, None]
    wait = lim.hit("k", 3, 60)
    assert wait == pytest.approx(60)  # all three hits happened "now"

    clock.now += 61
    assert lim.hit("k", 3, 60) is None


def test_keys_are_independent() -> None:
    lim = SlidingWindowLimiter(FakeClock())
    assert lim.hit("a", 1, 60) is None
    assert lim.hit("a", 1, 60) is not None
    assert lim.hit("b", 1, 60) is None


def test_expired_keys_are_swept_so_memory_stays_bounded() -> None:
    clock = FakeClock()
    lim = SlidingWindowLimiter(clock)
    lim.SWEEP_ABOVE = 5
    for i in range(10):
        lim.hit(f"k{i}", 1, 60)
    clock.now += 120

    lim.hit("fresh", 1, 60)

    assert len(lim._hits) == 1


# --- client IP -----------------------------------------------------------------------------


def request_with(xff: str | None, peer: str = "10.0.0.1") -> Request:
    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    return Request({"type": "http", "headers": headers, "client": (peer, 1234)})


def test_by_default_the_header_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "trusted_proxy_hops", 0)
    assert ratelimit.client_ip(request_with("1.1.1.1, 2.2.2.2")) == "10.0.0.1"


def test_the_ip_is_counted_from_the_right_so_a_spoofed_prefix_is_useless(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "trusted_proxy_hops", 2)
    # The client sent "6.6.6.6"; our proxies appended the real client and their own hop.
    assert ratelimit.client_ip(request_with("6.6.6.6, 9.9.9.9, 10.1.1.1")) == "9.9.9.9"


def test_a_shorter_chain_than_expected_falls_back_to_the_peer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "trusted_proxy_hops", 3)
    assert ratelimit.client_ip(request_with("9.9.9.9")) == "10.0.0.1"


# --- the routes ----------------------------------------------------------------------------


async def test_answers_beyond_the_limit_get_429_with_retry_after(
    api: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(ratelimit.POLICIES, "answer", Policy(identity_max=3, ip_max=100))
    api.cookies.set("dq_anon", "t-" + uuid.uuid4().hex)
    body = {"position": 1, "chosen_index": 0}
    url = f"/api/games/{uuid.uuid4()}/answer"

    statuses = [(await api.post(url, json=body)).status_code for _ in range(4)]

    assert statuses == [404, 404, 404, 429]  # 404: no such game, but each request was counted
    last = await api.post(url, json=body)
    assert last.json() == {"detail": "RateLimited"}
    assert int(last.headers["retry-after"]) >= 1


async def test_one_users_limit_does_not_throttle_another(
    api: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(ratelimit.POLICIES, "answer", Policy(identity_max=1, ip_max=100))
    _, token_a = await make_user(db_session, display_name="A")
    _, token_b = await make_user(db_session, display_name="B")
    url = f"/api/games/{uuid.uuid4()}/answer"
    body = {"position": 1, "chosen_index": 0}

    login_as(api, token_a)
    assert (await api.post(url, json=body)).status_code == 404
    assert (await api.post(url, json=body)).status_code == 429
    login_as(api, token_b)
    assert (await api.post(url, json=body)).status_code == 404


async def test_rotating_anonymous_tokens_does_not_escape_the_ip_limit(
    api: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(ratelimit.POLICIES, "game_start", Policy(identity_max=100, ip_max=2))

    statuses = []
    for _ in range(3):
        api.cookies.clear()
        api.cookies.set("dq_anon", "t-" + uuid.uuid4().hex)  # a brand new "visitor" each time
        resp = await api.post("/api/games", json={"mode": "learning"})
        statuses.append(resp.status_code)

    assert statuses[-1] == 429
    assert 429 not in statuses[:2]


async def test_the_login_redirect_is_limited_too(
    api: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(ratelimit.POLICIES, "auth", Policy(identity_max=0, ip_max=2))

    statuses = [(await api.get("/api/auth/nope/login")).status_code for _ in range(3)]

    assert statuses == [404, 404, 429]  # unknown provider, but still counted


async def test_the_global_ip_ceiling_covers_every_route(
    api: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(ratelimit.POLICIES, "global", Policy(identity_max=0, ip_max=2))

    statuses = [(await api.get("/api/tracks")).status_code for _ in range(3)]

    assert statuses[-1] == 429


@pytest.mark.parametrize(
    ("policy", "method", "path", "body"),
    [
        ("report", "POST", f"/api/questions/{uuid.uuid4()}/report", {"reason": "typo"}),
        (
            "lifeline",
            "POST",
            f"/api/games/{uuid.uuid4()}/lifeline",
            {"type": "swap", "position": 1},
        ),
        ("lifeline", "POST", f"/api/games/{uuid.uuid4()}/resign", None),
        ("profile_write", "PATCH", "/api/me", {"display_name": "Same-Nick"}),
    ],
)
async def test_every_other_write_route_is_limited_per_user(
    api: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    policy: str,
    method: str,
    path: str,
    body: dict | None,
) -> None:
    monkeypatch.setitem(ratelimit.POLICIES, policy, Policy(identity_max=1, ip_max=100))
    _, token = await make_user(db_session, display_name=f"N-{uuid.uuid4().hex[:8]}")
    login_as(api, token)

    first = await api.request(method, path, json=body)
    second = await api.request(method, path, json=body)

    assert first.status_code != 429
    assert second.status_code == 429
