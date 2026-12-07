import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin


class UserQuestionState(IdMixin, Base):
    """Leitner state of one question for one user. A row exists only after a first mistake."""

    __tablename__ = "user_question_state"
    __table_args__ = (
        UniqueConstraint("user_id", "question_id"),
        CheckConstraint("box BETWEEN 1 AND 5", name="box_range"),
        # Serves "what is due for this user now": filter by user, order by due date.
        Index("ix_user_question_state_due", "user_id", "due_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    question_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("questions.id"))
    box: Mapped[int] = mapped_column(Integer)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Entitlement(IdMixin, Base):
    """Access to a locked resource. ``source`` lets a purchase grant the same thing as points."""

    __tablename__ = "entitlements"
    __table_args__ = (
        UniqueConstraint("user_id", "resource_type", "resource_id"),
        CheckConstraint("source IN ('points', 'purchase', 'promo')", name="source_valid"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    resource_type: Mapped[str] = mapped_column(String(32))
    # Not a foreign key: the resource type decides which table it points to.
    resource_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    source: Mapped[str] = mapped_column(String(16))


class QuestionReport(IdMixin, Base):
    __tablename__ = "question_reports"
    __table_args__ = (
        CheckConstraint(
            "reason IN ('wrong_answer', 'unclear', 'outdated', 'typo', 'other')",
            name="reason_valid",
        ),
        CheckConstraint("status IN ('open', 'resolved', 'dismissed')", name="status_valid"),
        # One open report per user and question: repeated clicks cannot flood the queue.
        Index(
            "uq_question_reports_one_open",
            "user_id",
            "question_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
        Index("ix_question_reports_status", "status", "created_at"),
    )

    question_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("questions.id"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(String(16))
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="open", server_default="open")
