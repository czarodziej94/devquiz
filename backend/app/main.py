from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.admin import setup_admin
from app.api_errors import register_error_handlers
from app.config import get_settings
from app.db import get_engine
from app.routers.catalog import router as catalog_router
from app.routers.games import router as games_router
from app.routers.health import router as health_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    get_settings()
    yield
    await get_engine().dispose()


app = FastAPI(title="DevQuiz API", lifespan=lifespan)
app.include_router(health_router)
app.include_router(catalog_router)
app.include_router(games_router)
register_error_handlers(app)
setup_admin(app, get_engine(), get_settings())
