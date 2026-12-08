"""The question of the day. ``DailyQuestionOut`` must never grow a field that reveals the answer."""

from datetime import date
from uuid import UUID

from pydantic import BaseModel, Field


class DailyQuestionOut(BaseModel):
    date: date
    question_id: UUID
    category_name: str
    difficulty: int
    body_md: str
    options: list[str]


class DailyAnswerIn(BaseModel):
    question_id: UUID
    # Index of the option as displayed (0-3).
    chosen_index: int = Field(ge=0, le=3)


class DailyAnswerOut(BaseModel):
    is_correct: bool
    correct_index: int
    explanation_md: str
