"""Rate limiting: sliding window kept in the memory of one instance.

Why in memory: it costs nothing and needs no new service. The price is that limits are
approximate: Cloud Run runs up to 2 instances (each has its own counters, so the effective
limit is up to twice as high) and a restart clears them. That is acceptable for abuse
protection; the invariants that matter (one active ladder, server-side timing) live in the
database, not here. Rejected: Redis (costs more than the whole database) and counters in
Postgres (a write on every request on the smallest instance).

Each protected route has two buckets: one per identity (user id, or the anonymous token) and a
more generous one per client IP. The IP bucket exists because an anonymous client can mint a new
token on every request, and it is generous because many people share one IP (NAT, school).
"""

import logging
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import HTTPException, Request, status

from app.config import get_settings
from app.deps import OptionalUser
from app.services import anon_session

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Policy:
    identity_max: int  # requests per window for one user / anonymous token
    ip_max: int  # requests per window for one client IP
    window_s: int = 60


# Starting values chosen by reasoning, not measurement: after launch check the 429 count in the
# logs (see infra/README.md) and adjust. Learning answers can come fast, a ladder answer takes
# 30-60 s at most, so 90 answers a minute is far above a human and far below a script.
POLICIES: dict[str, Policy] = {
    "global": Policy(identity_max=0, ip_max=600),  # every /api request, IP only
    "auth": Policy(identity_max=0, ip_max=20),
    "game_start": Policy(identity_max=15, ip_max=60),
    "answer": Policy(identity_max=90, ip_max=300),
    "lifeline": Policy(identity_max=30, ip_max=120),
    "daily": Policy(identity_max=0, ip_max=60),
    "report": Policy(identity_max=10, ip_max=30),
    "profile_write": Policy(identity_max=10, ip_max=30),
}


class SlidingWindowLimiter:
    """Counts hits per key inside the last ``window_s`` seconds."""

    # Above this many keys, expired ones are swept, so memory cannot grow without bound when
    # someone rotates identities.
    SWEEP_ABOVE = 10_000

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}

    def hit(self, key: str, limit: int, window_s: int) -> float | None:
        """Record a request. Returns None if allowed, else seconds until it would be."""
        now = self._clock()
        if len(self._hits) > self.SWEEP_ABOVE:
            self._sweep(now, window_s)
        hits = self._hits.setdefault(key, deque())
        while hits and hits[0] <= now - window_s:
            hits.popleft()
        if len(hits) >= limit:
            return max(hits[0] + window_s - now, 1.0)
        hits.append(now)
        return None

    def _sweep(self, now: float, window_s: int) -> None:
        for key in [k for k, h in self._hits.items() if not h or h[-1] <= now - window_s]:
            del self._hits[key]

    def reset(self) -> None:
        self._hits.clear()


limiter = SlidingWindowLimiter()


def client_ip(request: Request) -> str:
    """The caller's IP as seen through the proxy chain.

    ``X-Forwarded-For`` is a list the client can prepend to; every proxy appends. Only the
    right-hand entries were written by our own infrastructure, so we count from the right:
    ``trusted_proxy_hops`` is how many entries at the end belong to the chain in front of us.

    Measured on prod (2026-12-08): the chain is ``<client>, <web instance egress>``, so the
    value is 2. Known gap: ``api`` is public, so a caller who skips ``web`` and hits it directly
    controls the entry we read and can dodge IP buckets (per-user buckets still apply).
    """
    peer = request.client.host if request.client else "unknown"
    header = request.headers.get("x-forwarded-for")
    if not header:
        return peer
    entries = [e.strip() for e in header.split(",") if e.strip()]
    hops = get_settings().trusted_proxy_hops
    if hops < 1 or len(entries) < hops:
        return peer
    return entries[-hops]


def _reject(retry_after: float) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        detail="RateLimited",
        headers={"Retry-After": str(int(retry_after) + 1)},
    )


def enforce(name: str, request: Request, identity: str | None) -> None:
    policy = POLICIES[name]
    ip = client_ip(request)
    checks = [(f"{name}:ip:{ip}", policy.ip_max)]
    if identity is not None and policy.identity_max > 0:
        checks.append((f"{name}:id:{identity}", policy.identity_max))
    for key, limit in checks:
        retry_after = limiter.hit(key, limit, policy.window_s)
        if retry_after is not None:
            logger.warning("rate limited: policy=%s scope=%s", name, key.split(":")[1])
            raise _reject(retry_after)


def identity_of(request: Request, user: OptionalUser) -> str | None:
    if user is not None:
        return f"u:{user.id}"
    token = anon_session.token_from_request(request)
    return f"a:{anon_session.hash_token(token)}" if token else None


def limit(name: str) -> Callable[..., None]:
    """Dependency factory: ``dependencies=[Depends(limit("answer"))]`` on a route."""
    if name not in POLICIES:
        raise KeyError(name)

    def dependency(request: Request, user: OptionalUser) -> None:
        enforce(name, request, identity_of(request, user))

    return dependency


def global_limit(request: Request) -> None:
    """Cheap IP-only ceiling on every /api request (no database lookup)."""
    enforce("global", request, None)
