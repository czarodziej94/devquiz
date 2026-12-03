from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.services.health import check_db

router = APIRouter(prefix="/api", tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    db: Literal["ok", "error"]


@router.get("/health")
async def health(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> HealthResponse:
    return HealthResponse(db="ok" if await check_db(session) else "error")
