"""Admin API models. Unlike the player API these DO include ``correct_index``: they are served
only to accounts with ``is_admin`` (see ``routers/admin.py``), never to players."""

import re
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.models.enums import QuestionSource, QuestionStatus, ReportReason, ReportStatus

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


class NicknameReset(BaseModel):
    display_name: NonEmpty


class CategoryRef(BaseModel):
    id: UUID
    slug: str
    name: str
    track_slug: str


class QuestionListItem(BaseModel):
    id: UUID
    external_id: str
    category: CategoryRef
    difficulty: int
    status: QuestionStatus
    source: QuestionSource
    # Start of the question text in the default locale (null if it has no such translation).
    body_preview: str | None
    open_reports: int


class QuestionList(BaseModel):
    items: list[QuestionListItem]
    has_more: bool


class TranslationOut(BaseModel):
    locale: str
    body_md: str
    options: list[str]
    explanation_md: str


class QuestionDetail(BaseModel):
    id: UUID
    external_id: str
    category: CategoryRef
    difficulty: int
    correct_index: int
    time_limit_s: int
    status: QuestionStatus
    source: QuestionSource
    source_url: str
    open_reports: int
    translations: list[TranslationOut]


class QuestionPatch(BaseModel):
    """Only the fields that are sent change. Status has its own endpoint."""

    model_config = ConfigDict(extra="forbid")

    category_id: UUID | None = None
    difficulty: int | None = Field(default=None, ge=1, le=5)
    correct_index: int | None = Field(default=None, ge=0, le=3)
    # SPEC.md: questions allow 30-60 seconds in the ladder.
    time_limit_s: int | None = Field(default=None, ge=30, le=60)
    source_url: str | None = Field(default=None, max_length=2000)


class TranslationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body_md: NonEmpty
    options: list[NonEmpty]
    explanation_md: NonEmpty

    @field_validator("options")
    @classmethod
    def exactly_four_distinct(cls, v: list[str]) -> list[str]:
        if len(v) != 4:
            raise ValueError("options must contain exactly 4 items")
        if len(set(v)) != 4:
            raise ValueError("options must be distinct")
        return v


class StatusIn(BaseModel):
    status: QuestionStatus


class QuestionRef(BaseModel):
    id: UUID
    external_id: str
    status: QuestionStatus
    category_name: str
    body_preview: str | None


class ReportItem(BaseModel):
    id: UUID
    question: QuestionRef
    reason: ReportReason
    comment: str | None
    status: ReportStatus
    created_at: datetime
    # Public nick only: the reporter's e-mail never leaves the database.
    reporter: str | None


class ReportList(BaseModel):
    items: list[ReportItem]
    has_more: bool


class ReportResolveIn(BaseModel):
    status: Literal[ReportStatus.RESOLVED, ReportStatus.DISMISSED]


class QuestionCounts(BaseModel):
    draft: int = 0
    approved: int = 0
    retired: int = 0


class AdminCategory(BaseModel):
    id: UUID
    track_slug: str
    slug: str
    name: str
    is_locked_by_default: bool
    unlock_points: int | None
    questions: QuestionCounts


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    track_slug: NonEmpty
    slug: Annotated[str, StringConstraints(max_length=64)]
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
    is_locked_by_default: bool = False
    unlock_points: int | None = Field(default=None, ge=1)

    @field_validator("slug")
    @classmethod
    def slug_format(cls, v: str) -> str:
        if not SLUG_RE.match(v):
            raise ValueError("slug must be lowercase letters, digits and single dashes")
        return v


class CategoryPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
        | None
    ) = None
    is_locked_by_default: bool | None = None
    # Send null explicitly to remove the threshold.
    unlock_points: int | None = Field(default=None, ge=1)
