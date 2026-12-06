"""CSRF defence for cookie sessions: state-changing requests must come from our own origin.

``SameSite=Lax`` does not stop same-site requests (e.g. from a sibling subdomain), so a request
that carries the login cookie and changes state must send ``Origin`` equal to PUBLIC_BASE_URL.
Browsers always send ``Origin`` on such requests, so a missing header is rejected too.
"""

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.services import user_session

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
# SQLAdmin has its own session handling and form flow.
EXEMPT_PREFIXES = ("/api/sqladmin",)


class OriginCheckMiddleware:
    def __init__(self, app: ASGIApp, allowed_origin: str) -> None:
        self.app = app
        self.allowed = allowed_origin.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in SAFE_METHODS:
            path: str = scope["path"]
            headers = dict(scope["headers"])
            has_session = f"{user_session.COOKIE_NAME}=".encode() in headers.get(b"cookie", b"")
            if (
                has_session
                and not path.startswith(EXEMPT_PREFIXES)
                and headers.get(b"origin") != self.allowed
            ):
                response = JSONResponse({"detail": "BadOrigin"}, status_code=403)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
