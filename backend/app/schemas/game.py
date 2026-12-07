"""API response models. Deliberately separate from ORM models and built from an explicit field
list: ``QuestionOut`` must never grow a field that reveals the correct option."""

from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import GameMode, Lifeline, SessionStatus


class GameCreate(BaseModel):
    mode: GameMode
    # Not needed for review games, which draw from every category.
    track_slug: str | None = None
    # Omitted (null) means mixed categories; only the ladder allows it.
    category_slug: str | None = None


class GameStateOut(BaseModel):
    id: UUID
    mode: GameMode
    status: SessionStatus
    total_questions: int
    answered_count: int
    correct_count: int
    # Only the ladder mode awards points; null in learning mode.
    score: int | None = None
    # Ladder only: lifelines still unused in an active game.
    lifelines_available: list[Lifeline] = []


class QuestionOut(BaseModel):
    position: int
    # For reporting a mistake in the question; reveals nothing about the answer.
    question_id: UUID
    total_questions: int
    # 1 (basic) to 5 (expert). Not a hint about the answer, only about how hard the question is.
    difficulty: int
    body_md: str
    options: list[str]
    # Ladder only. ``seconds_left`` is measured by the server at response time; the client counts
    # down from it and never reports a time back.
    time_limit_s: int | None = None
    seconds_left: float | None = None
    # Displayed indices removed by a 50/50 used on this question.
    hidden_options: list[int] = []


class LifelineIn(BaseModel):
    type: Lifeline
    # The pending question's position, so a stale or retried request cannot hit another question.
    position: int = Field(ge=1)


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
