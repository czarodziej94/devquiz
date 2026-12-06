"""API response models. Deliberately separate from ORM models and built from an explicit field
list: ``QuestionOut`` must never grow a field that reveals the correct option."""

from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import GameMode, SessionStatus


class GameCreate(BaseModel):
    mode: GameMode
    track_slug: str
    category_slug: str


class GameStateOut(BaseModel):
    id: UUID
    mode: GameMode
    status: SessionStatus
    total_questions: int
    answered_count: int
    correct_count: int
    # Only the ladder mode awards points; null in learning mode.
    score: int | None = None


class QuestionOut(BaseModel):
    position: int
    total_questions: int
    body_md: str
    options: list[str]


class AnswerIn(BaseModel):
    position: int = Field(ge=1)
    # Index of the option as displayed to the player (0-3), not the canonical one.
    chosen_index: int = Field(ge=0, le=3)


class AnswerOut(BaseModel):
    position: int
    is_correct: bool
    # None only when the game was settled as a timeout before the client answered.
    chosen_index: int | None
    correct_index: int
    explanation_md: str
    state: GameStateOut
