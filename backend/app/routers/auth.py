"""OAuth login (Google, GitHub) and logout.

Flow: /login stores ``state`` in a short-lived signed cookie and redirects to the provider;
/callback verifies ``state``, exchanges the code, maps the profile to a user and starts a
session. The browser reaches these routes through the Next.js rewrite, so the redirect URI is
built from PUBLIC_BASE_URL, never from the (internal) request host.
"""

import logging
from typing import Annotated

from authlib.integrations.base_client.errors import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db import get_session
from app.ratelimit import limit
from app.services import anon_session, auth, user_session
from app.services.auth import ProviderProfile

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])

PROVIDERS = ("google", "github")


def build_oauth(settings: Settings) -> OAuth:
    oauth = OAuth()
    if creds := settings.provider_credentials("google"):
        oauth.register(
            "google",
            client_id=creds[0],
            client_secret=creds[1],
            server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
            client_kwargs={"scope": "openid email"},
        )
    if creds := settings.provider_credentials("github"):
        oauth.register(
            "github",
            client_id=creds[0],
            client_secret=creds[1],
            access_token_url="https://github.com/login/oauth/access_token",
            authorize_url="https://github.com/login/oauth/authorize",
            api_base_url="https://api.github.com/",
            client_kwargs={"scope": "user:email"},
        )
    return oauth


_oauth: OAuth | None = None


def get_oauth() -> OAuth:
    global _oauth  # noqa: PLW0603
    if _oauth is None:
        _oauth = build_oauth(get_settings())
    return _oauth


def _client(provider: str, oauth: OAuth):  # noqa: ANN202
    client = oauth.create_client(provider) if provider in PROVIDERS else None
    if client is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="UnknownProvider")
    return client


def _redirect_uri(provider: str) -> str:
    return f"{get_settings().public_base_url}/api/auth/{provider}/callback"


def _failure(code: str) -> RedirectResponse:
    return RedirectResponse(f"{get_settings().public_base_url}/login?error={code}")


async def _github_profile(client, token: dict) -> ProviderProfile:  # noqa: ANN001
    user = (await client.get("user", token=token)).json()
    emails = (await client.get("user/emails", token=token)).json()
    # Only an address GitHub marks as verified may be used; prefer the primary one.
    verified = [e for e in emails if e.get("verified") and e.get("email")]
    verified.sort(key=lambda e: not e.get("primary"))
    return ProviderProfile(
        provider="github",
        provider_user_id=str(user["id"]),
        email=verified[0]["email"] if verified else None,
        email_verified=bool(verified),
    )


async def _google_profile(token: dict) -> ProviderProfile:
    info = token["userinfo"]
    return ProviderProfile(
        provider="google",
        provider_user_id=str(info["sub"]),
        email=info.get("email"),
        email_verified=info.get("email_verified") is True,
    )


@router.get("/{provider}/login", dependencies=[Depends(limit("auth"))])
async def login(provider: str, request: Request) -> Response:
    client = _client(provider, get_oauth())
    # Without ``prompt`` both providers silently reuse the account the browser is already signed
    # in with, so the user could never pick a different one.
    return await client.authorize_redirect(  # type: ignore[no-any-return]
        request, _redirect_uri(provider), prompt="select_account"
    )


@router.get("/{provider}/callback", dependencies=[Depends(limit("auth"))])
async def callback(
    provider: str,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    client = _client(provider, get_oauth())
    try:
        # authlib verifies ``state`` against the signed cookie here (and ``nonce`` for Google).
        token = await client.authorize_access_token(request)
        profile = (
            await _google_profile(token)
            if provider == "google"
            else await _github_profile(client, token)
        )
    except OAuthError:
        logger.warning("OAuth callback failed for %s", provider, exc_info=True)
        return _failure("oauth_failed")

    try:
        user = await auth.login_or_create(session, profile)
    except auth.EmailNotVerified:
        return _failure("email_not_verified")
    except auth.AccountDeleted:
        return _failure("account_deleted")

    anon_token = anon_session.token_from_request(request)
    if anon_token is not None:
        await auth.claim_anonymous_games(session, user, anon_token)
    raw = await auth.create_session(session, user)
    await session.commit()

    target = "/welcome" if user.display_name is None else "/"
    response = RedirectResponse(f"{get_settings().public_base_url}{target}")
    user_session.set_cookie(response, raw)
    if anon_token is not None:
        response.delete_cookie(anon_session.COOKIE_NAME, path="/")
    return response


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request, session: Annotated[AsyncSession, Depends(get_session)]
) -> Response:
    token = user_session.token_from_request(request)
    if token is not None:
        await auth.revoke_session(session, token)
        await session.commit()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    user_session.clear_cookie(response)
    return response
