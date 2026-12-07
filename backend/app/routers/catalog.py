from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import OptionalUser
from app.schemas.catalog import CategoryOut, TrackOut
from app.services import catalog

router = APIRouter(prefix="/api", tags=["catalog"])

Session = Annotated[AsyncSession, Depends(get_session)]


@router.get("/tracks")
async def get_tracks(session: Session) -> list[TrackOut]:
    return await catalog.list_tracks(session)


@router.get("/tracks/{slug}/categories")
async def get_categories(slug: str, session: Session, user: OptionalUser) -> list[CategoryOut]:
    return await catalog.list_categories(session, slug, user.id if user else None)
