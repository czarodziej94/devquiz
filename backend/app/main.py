from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from starlette.middleware.sessions import SessionMiddleware

from app.api_errors import register_error_handlers
from app.config import get_settings
from app.db import get_engine
from app.logging_config import RequestIdMiddleware, configure_logging
from app.origin import OriginCheckMiddleware
from app.ratelimit import global_limit
from app.routers.admin import router as admin_router
from app.routers.auth import router as auth_router
from app.routers.catalog import router as catalog_router
from app.routers.daily import router as daily_router
from app.routers.games import router as games_router
from app.routers.health import router as health_router
from app.routers.leaderboard import router as leaderboard_router
from app.routers.me import router as me_router
from app.routers.questions import router as questions_router

configure_logging()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    get_settings()
    yield
    await get_engine().dispose()


app = FastAPI(title="DevQuiz API", lifespan=lifespan, dependencies=[Depends(global_limit)])
app.include_router(health_router)
app.include_router(catalog_router)
app.include_router(daily_router)
app.include_router(games_router)
app.include_router(leaderboard_router)
app.include_router(auth_router)
app.include_router(me_router)
app.include_router(questions_router)
app.include_router(admin_router)
register_error_handlers(app)
_settings = get_settings()
app.add_middleware(OriginCheckMiddleware, allowed_origin=_settings.public_base_url)
# Holds only the OAuth ``state``/``nonce`` during the login redirect: short-lived, signed, and
# scoped to /api/auth. The login session itself is the separate ``dq_session`` cookie.
app.add_middleware(
    SessionMiddleware,
    secret_key=_settings.session_secret,
    session_cookie="dq_oauth",
    max_age=600,
    path="/api/auth",
    same_site="lax",
    https_only=_settings.env == "prod",
)
# Added last = outermost: even a request refused by another middleware gets an id.
app.add_middleware(RequestIdMiddleware)
