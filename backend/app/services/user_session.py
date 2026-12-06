"""Login cookie handling (``dq_session``): random token, only its hash is stored in the DB."""

from fastapi import Request, Response

from app.config import get_settings

COOKIE_NAME = "dq_session"
COOKIE_MAX_AGE_S = 30 * 24 * 3600


def token_from_request(request: Request) -> str | None:
    return request.cookies.get(COOKIE_NAME)


def set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=COOKIE_MAX_AGE_S,
        httponly=True,
        samesite="lax",
        secure=get_settings().env == "prod",
        path="/",
    )


def clear_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")
