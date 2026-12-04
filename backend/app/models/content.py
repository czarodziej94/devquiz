import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin
from app.models.catalog import Category
from app.models.enums import QuestionSource, QuestionStatus


class Question(IdMixin, Base):
    __tablename__ = "questions"
    __table_args__ = (
        CheckConstraint("difficulty BETWEEN 1 AND 5", name="difficulty_range"),
        CheckConstraint("correct_index BETWEEN 0 AND 3", name="correct_index_range"),
        CheckConstraint("time_limit_s > 0", name="time_limit_positive"),
        CheckConstraint("status IN ('draft', 'approved', 'retired')", name="status_valid"),
        CheckConstraint("source IN ('ai', 'manual')", name="source_valid"),
    )

    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("categories.id"), index=True
    )
    # Stable id from the content file; import updates by it instead of duplicating.
    external_id: Mapped[str] = mapped_column(String(64), unique=True)
    difficulty: Mapped[int] = mapped_column(Integer)
    # Refers to the canonical option order (the order in the content file).
    correct_index: Mapped[int] = mapped_column(Integer)
    time_limit_s: Mapped[int] = mapped_column(Integer, default=30)
    status: Mapped[str] = mapped_column(
        String(16), default=QuestionStatus.DRAFT, server_default=QuestionStatus.DRAFT
    )
    source: Mapped[str] = mapped_column(
        String(16), default=QuestionSource.AI, server_default=QuestionSource.AI
    )
    source_url: Mapped[str] = mapped_column(Text, default="", server_default="")

    category: Mapped[Category] = relationship()
    translations: Mapped[list["QuestionTranslation"]] = relationship(
        back_populates="question", cascade="all, delete-orphan"
    )

    def __str__(self) -> str:
        return self.external_id


class QuestionTranslation(IdMixin, Base):
    __tablename__ = "question_translations"
    __table_args__ = (
        UniqueConstraint("question_id", "locale"),
        CheckConstraint("jsonb_array_length(options) = 4", name="options_length"),
    )

    question_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("questions.id", ondelete="CASCADE")
    )
    locale: Mapped[str] = mapped_column(String(8))
    body_md: Mapped[str] = mapped_column(Text)
    # Exactly 4 markdown strings in canonical order.
    options: Mapped[list[str]] = mapped_column(JSONB)
    explanation_md: Mapped[str] = mapped_column(Text)

    question: Mapped[Question] = relationship(back_populates="translations")

    def __str__(self) -> str:
        return f"{self.locale}"
