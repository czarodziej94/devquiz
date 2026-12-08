import uuid
from urllib.parse import urlparse

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.models import GameSession, OAuthAccount, User
from app.routers import auth as auth_router
from app.services import auth
from app.services.auth import ProviderProfile
from tests.factories import make_user, seed_category
from tests.test_games_api import answer_for, start

pytestmark = pytest.mark.db

ORIGIN = get_settings().public_base_url


def profile(
    email: str | None, *, verified: bool = True, provider: str = "github", pid: str | None = None
) -> ProviderProfile:
    return ProviderProfile(provider, pid or uuid.uuid4().hex, email, verified)


def login_as(api: AsyncClient, token: str, *, origin: bool = True) -> None:
    """Act as a browser: send the session cookie and (like browsers do) an Origin header."""
    api.cookies.set("dq_session", token)
    if origin:
        api.headers["Origin"] = ORIGIN
    else:
        api.headers.pop("Origin", None)


# --- account linking ----------------------------------------------------------------------


async def test_unverified_email_never_creates_an_account(db_session: AsyncSession) -> None:
    email = f"x-{uuid.uuid4().hex[:8]}@example.com"
    with pytest.raises(auth.EmailNotVerified):
        await auth.login_or_create(db_session, profile(email, verified=False))
    with pytest.raises(auth.EmailNotVerified):
        await auth.login_or_create(db_session, profile(None))
    assert await db_session.scalar(select(User).where(User.email == email)) is None


async def test_unverified_email_does_not_link_to_an_existing_account(
    db_session: AsyncSession,
) -> None:
    victim, _ = await make_user(db_session)
    with pytest.raises(auth.EmailNotVerified):
        await auth.login_or_create(db_session, profile(victim.email, verified=False))
    accounts = await db_session.scalar(
        select(func.count()).select_from(OAuthAccount).where(OAuthAccount.user_id == victim.id)
    )
    assert accounts == 0


async def test_verified_email_links_a_second_provider_to_the_same_user(
    db_session: AsyncSession,
) -> None:
    first = await auth.login_or_create(db_session, profile("Same@Example.com", provider="google"))
    second = await auth.login_or_create(db_session, profile("same@example.com", provider="github"))
    assert first.id == second.id
    assert first.email == "same@example.com"


async def test_known_identity_is_found_by_provider_id_even_if_email_changed(
    db_session: AsyncSession,
) -> None:
    p = profile(f"a-{uuid.uuid4().hex[:8]}@example.com")
    user = await auth.login_or_create(db_session, p)
    again = await auth.login_or_create(
        db_session, ProviderProfile(p.provider, p.provider_user_id, "other@example.com", False)
    )
    assert again.id == user.id


async def test_deleted_account_cannot_log_in(db_session: AsyncSession) -> None:
    p = profile(f"d-{uuid.uuid4().hex[:8]}@example.com")
    user = await auth.login_or_create(db_session, p)
    await db_session.execute(
        text("UPDATE users SET deleted_at = now() WHERE id = :i"), {"i": user.id}
    )
    db_session.expire_all()
    with pytest.raises(auth.AccountDeleted):
        await auth.login_or_create(db_session, p)


# --- /me requires a session ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", "/api/me"), ("PATCH", "/api/me"), ("DELETE", "/api/me"), ("GET", "/api/me/stats")],
)
async def test_me_endpoints_return_401_without_a_session(
    api: AsyncClient, method: str, path: str
) -> None:
    resp = await api.request(
        method, path, json={"display_name": "abc"} if method == "PATCH" else None
    )
    assert resp.status_code == 401


async def test_expired_or_unknown_session_is_401(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    _, token = await make_user(db_session)
    await db_session.execute(text("UPDATE user_sessions SET expires_at = now() - interval '1 s'"))
    login_as(api, token)
    assert (await api.get("/api/me")).status_code == 401
    login_as(api, "not-a-real-token")
    assert (await api.get("/api/me/stats")).status_code == 401


async def test_me_returns_the_callers_own_profile(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    user, token = await make_user(db_session, display_name="Ala")
    login_as(api, token)
    body = (await api.get("/api/me")).json()
    assert body == {
        "id": str(user.id),
        "email": user.email,
        "display_name": "Ala",
        "is_admin": False,
        "permanent_points": 0,
    }


# --- e-mail never appears in public responses ---------------------------------------------


async def test_email_is_absent_from_every_public_response(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    user, token = await make_user(db_session, display_name="Public-Nick")
    login_as(api, token)
    game = (await start(api, seeded)).json()
    await answer_for(api, seeded, game["id"], correct=True)
    # Public / game surfaces, called both logged in and anonymously.
    for _ in range(2):
        responses = [
            await api.get("/api/tracks"),
            await api.get(f"/api/tracks/{seeded.track_slug}/categories"),
            await api.get(f"/api/games/{game['id']}"),
            await api.get(f"/api/games/{game['id']}/question"),
            await api.get("/api/health"),
        ]
        for r in responses:
            assert user.email not in r.text
            assert "email" not in r.text.lower()
        api.cookies.clear()
    # The only response that carries an e-mail is the owner's own /me.
    login_as(api, token)
    stats = await api.get("/api/me/stats")
    assert user.email not in stats.text and "email" not in stats.text.lower()


# --- nickname -----------------------------------------------------------------------------


async def test_nickname_is_validated_and_unique_ignoring_case(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    _, token_a = await make_user(db_session)
    _, token_b = await make_user(db_session)
    nick = f"Ola{uuid.uuid4().hex[:6]}"

    login_as(api, token_a)
    for bad in ("ab", "x" * 21, "has space", "semi;colon", "   "):
        assert (
            await api.patch("/api/me", json={"display_name": bad}, headers={"Origin": ORIGIN})
        ).status_code == 422
    ok = await api.patch("/api/me", json={"display_name": nick}, headers={"Origin": ORIGIN})
    assert ok.status_code == 200 and ok.json()["display_name"] == nick
    # Re-saving the same nick is not a conflict with oneself.
    again = await api.patch(
        "/api/me", json={"display_name": nick.upper()}, headers={"Origin": ORIGIN}
    )
    assert again.status_code == 200

    login_as(api, token_b)
    taken = await api.patch(
        "/api/me", json={"display_name": nick.lower()}, headers={"Origin": ORIGIN}
    )
    assert taken.status_code == 409 and taken.json()["detail"] == "NicknameTaken"


# --- Origin check -------------------------------------------------------------------------


async def test_state_changing_request_with_session_needs_our_origin(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    _, token = await make_user(db_session)
    login_as(api, token, origin=False)
    body = {"display_name": f"N{uuid.uuid4().hex[:8]}"}
    assert (await api.patch("/api/me", json=body)).status_code == 403  # no Origin at all
    evil = await api.patch("/api/me", json=body, headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403
    good = await api.patch("/api/me", json=body, headers={"Origin": ORIGIN})
    assert good.status_code == 200
    # Reads never need it.
    assert (await api.get("/api/me")).status_code == 200


async def test_logout_revokes_the_session(api: AsyncClient, db_session: AsyncSession) -> None:
    _, token = await make_user(db_session)
    login_as(api, token, origin=False)
    assert (await api.post("/api/auth/logout")).status_code == 403  # Origin required
    resp = await api.post("/api/auth/logout", headers={"Origin": ORIGIN})
    assert resp.status_code == 204
    login_as(api, token, origin=False)  # replay the old cookie value
    assert (await api.get("/api/me")).status_code == 401


# --- OAuth callback -----------------------------------------------------------------------


@pytest.fixture
def github_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = Settings(
        database_url=get_settings().database_url,
        github_client_id="id",
        github_client_secret="secret",
    )  # type: ignore[call-arg]
    monkeypatch.setattr(auth_router, "_oauth", auth_router.build_oauth(cfg))


async def test_login_redirects_to_the_provider_with_a_state_and_public_redirect_uri(
    api: AsyncClient, github_enabled: None
) -> None:
    resp = await api.get("/api/auth/github/login", follow_redirects=False)
    assert resp.status_code == 302
    url = urlparse(resp.headers["location"])
    assert url.netloc == "github.com"
    query = dict(p.split("=", 1) for p in url.query.split("&"))
    assert len(query["state"]) >= 16
    assert query["prompt"] == "select_account"  # lets the user choose a different account
    assert query["redirect_uri"].startswith(ORIGIN.replace(":", "%3A").replace("/", "%2F"))
    cookie = resp.headers["set-cookie"].lower()
    assert "dq_oauth=" in cookie and "httponly" in cookie and "samesite=lax" in cookie
    assert "path=/api/auth" in cookie


async def test_callback_without_a_valid_state_is_rejected(
    api: AsyncClient, db_session: AsyncSession, github_enabled: None
) -> None:
    before = await db_session.scalar(select(func.count()).select_from(User))
    resp = await api.get("/api/auth/github/callback?code=abc&state=forged", follow_redirects=False)
    assert resp.status_code == 307 or resp.status_code == 302
    assert resp.headers["location"].endswith("/login?error=oauth_failed")
    assert "dq_session" not in resp.headers.get("set-cookie", "")
    assert await db_session.scalar(select(func.count()).select_from(User)) == before


async def test_unknown_provider_is_404(api: AsyncClient) -> None:
    assert (await api.get("/api/auth/myspace/login", follow_redirects=False)).status_code == 404


class FakeGithub:
    """Stands in for the Authlib client: returns a canned token and API payloads."""

    def __init__(self, emails: list[dict]) -> None:  # type: ignore[type-arg]
        self._emails = emails
        self.uid = 4242

    async def authorize_access_token(self, request):  # noqa: ANN001, ANN201
        return {"access_token": "t"}

    async def get(self, path: str, token: dict):  # noqa: ANN201, ANN001  # type: ignore[type-arg]
        data = {"id": self.uid} if path == "user" else self._emails

        class R:
            def json(self_inner):  # noqa: ANN001, ANN202
                return data

        return R()


async def callback(api: AsyncClient, monkeypatch: pytest.MonkeyPatch, fake: FakeGithub):  # noqa: ANN201
    monkeypatch.setattr(auth_router, "_client", lambda provider, oauth: fake)
    return await api.get("/api/auth/github/callback?code=c&state=s", follow_redirects=False)


async def test_callback_with_only_unverified_github_emails_logs_nobody_in(
    api: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeGithub([{"email": "x@example.com", "verified": False, "primary": True}])
    resp = await callback(api, monkeypatch, fake)
    assert resp.headers["location"].endswith("/login?error=email_not_verified")
    assert "dq_session" not in resp.headers.get("set-cookie", "")


async def test_callback_logs_in_creates_session_and_claims_anonymous_games(
    api: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    seeded = await seed_category(db_session)
    game = (await start(api, seeded)).json()  # anonymous, sets dq_anon
    assert "dq_anon" in api.cookies
    email = f"cb-{uuid.uuid4().hex[:8]}@example.com"
    fake = FakeGithub(
        [
            {"email": "evil@example.com", "verified": False, "primary": False},
            {"email": email, "verified": True, "primary": True},
        ]
    )
    fake.uid = int(uuid.uuid4().int % 10**9)

    resp = await callback(api, monkeypatch, fake)

    assert resp.headers["location"] == f"{ORIGIN}/welcome"  # no nick yet
    set_cookie = resp.headers.get_list("set-cookie")
    session_cookie = next(c for c in set_cookie if c.startswith("dq_session="))
    low = session_cookie.lower()
    assert "httponly" in low and "samesite=lax" in low and "path=/" in low and "domain" not in low
    assert any(c.startswith("dq_anon=") and "max-age=0" in c.lower() for c in set_cookie)

    user = await db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    claimed = await db_session.get_one(GameSession, uuid.UUID(game["id"]))
    await db_session.refresh(claimed)
    assert claimed.user_id == user.id and claimed.owner_token_hash is None

    # The session cookie now authenticates, and the claimed game is reachable as the user.
    api.cookies.delete("dq_anon")
    assert (await api.get("/api/me")).json()["email"] == email
    assert (await api.get(f"/api/games/{game['id']}")).status_code == 200


# --- history and stats --------------------------------------------------------------------


async def test_stats_report_accuracy_per_category_and_history(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    _, token = await make_user(db_session, display_name="Stat-User")
    login_as(api, token)
    game = (await start(api, seeded)).json()
    for correct in (True, True, False):
        await answer_for(api, seeded, game["id"], correct=correct)

    body = (await api.get("/api/me/stats")).json()

    [cat] = [c for c in body["categories"] if c["category_slug"] == seeded.category_slug]
    assert (cat["answered"], cat["correct"], cat["accuracy"]) == (3, 2, 0.6667)
    [item] = [g for g in body["games"] if g["id"] == game["id"]]
    assert item["answered"] == 3 and item["correct"] == 2 and item["score"] is None


async def test_stats_never_include_other_users_games(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    seeded = await seed_category(db_session)
    _, token_a = await make_user(db_session)
    _, token_b = await make_user(db_session)
    login_as(api, token_a)
    game = (await start(api, seeded)).json()
    await answer_for(api, seeded, game["id"], correct=True)
    login_as(api, token_b)
    assert (await api.get(f"/api/games/{game['id']}")).status_code == 404
    assert (await api.get("/api/me/stats")).json() == {"categories": [], "games": []}
