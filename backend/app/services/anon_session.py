"""Anonymous game ownership: a random token in an HttpOnly cookie; only its hash is stored."""

import hashlib
import secrets

from fastapi import Request, Response

from app.config import get_settings

COOKIE_NAME = "dq_anon"
COOKIE_MAX_AGE_S = 90 * 24 * 3600


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def token_from_request(request: Request) -> str | None:
    return request.cookies.get(COOKIE_NAME)


def set_token_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=COOKIE_MAX_AGE_S,
        httponly=True,
        samesite="lax",
        secure=get_settings().env == "prod",
        path="/",
    )
