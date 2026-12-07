from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import GameMode, SessionStatus


class MeOut(BaseModel):
    """The caller's own profile. The only place the e-mail is returned (to its owner)."""

    id: UUID
    email: str
    display_name: str | None
    is_admin: bool
    permanent_points: int


class MePatch(BaseModel):
    display_name: str = Field(min_length=1, max_length=64)


class CategoryStatOut(BaseModel):
    category_slug: str
    category_name: str
    answered: int
    correct: int
    accuracy: float


class GameHistoryItemOut(BaseModel):
    id: UUID
    mode: GameMode
    status: SessionStatus
    category_name: str | None
    answered: int
    correct: int
    score: int | None  # ladder only
    created_at: datetime
    finished_at: datetime | None


class MeStatsOut(BaseModel):
    categories: list[CategoryStatOut]
    games: list[GameHistoryItemOut]


class ReviewCategoryOut(BaseModel):
    category_slug: str
    category_name: str
    due_count: int


class MeReviewsOut(BaseModel):
    """What the Leitner system has scheduled for the caller. Never includes question content."""

    due_count: int
    # Tracked questions not due yet.
    scheduled_count: int
    next_due_at: datetime | None
    categories: list[ReviewCategoryOut]
