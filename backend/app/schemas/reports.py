from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.models.enums import ReportReason, ReportStatus

MAX_COMMENT_LENGTH = 1000


class ReportIn(BaseModel):
    reason: ReportReason
    comment: str | None = Field(default=None, max_length=MAX_COMMENT_LENGTH)

    @model_validator(mode="after")
    def _normalize(self) -> "ReportIn":
        # Blank comments are stored as "no comment"; "other" is useless without an explanation.
        self.comment = (self.comment or "").strip() or None
        if self.reason == ReportReason.OTHER and self.comment is None:
            raise ValueError("a comment is required when the reason is 'other'")
        return self


class ReportOut(BaseModel):
    id: UUID
    status: ReportStatus
