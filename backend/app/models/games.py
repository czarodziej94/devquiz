import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin
from app.models.enums import SessionStatus


class GameSession(IdMixin, Base):
    __tablename__ = "game_sessions"
    __table_args__ = (
        CheckConstraint("mode IN ('learning', 'ladder', 'review')", name="mode_valid"),
        CheckConstraint("status IN ('active', 'finished', 'abandoned')", name="status_valid"),
        Index("ix_game_sessions_ranking", "mode", "finished_at", "score"),
        # Serves the all-time board: best finished game per player via DISTINCT ON (user_id), as
        # an index-only scan. Measured on 200k games / 20k players: 111 ms -> 43 ms.
        Index(
            "ix_game_sessions_best_per_user",
            "user_id",
            text("score DESC"),
            "finished_at",
            postgresql_where=text("mode = 'ladder' AND status = 'finished' AND score > 0"),
        ),
        # At most one active ladder per user, enforced by the database: two parallel
        # "start ladder" requests cannot both succeed (a row lock cannot help, no row exists yet).
        Index(
            "uq_game_sessions_one_active_ladder",
            "user_id",
            unique=True,
            postgresql_where=text("mode = 'ladder' AND status = 'active'"),
        ),
    )

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), index=True, nullable=True
    )
    # SHA-256 of the anonymous owner token from the cookie (only the hash is stored).
    owner_token_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    mode: Mapped[str] = mapped_column(String(16))
    # NULL means a mixed-category game.
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("categories.id"), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(16), default=SessionStatus.ACTIVE, server_default=SessionStatus.ACTIVE
    )
    # Fixed at start for modes whose size depends on the player (review: how many are due).
    # NULL means the mode's own constant applies.
    total_questions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    score: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    lifelines_used: Mapped[dict] = mapped_column(  # type: ignore[type-arg]
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    answers: Mapped[list["GameAnswer"]] = relationship(
        back_populates="session", order_by="GameAnswer.position"
    )


class GameAnswer(IdMixin, Base):
    """One served question. The row is created when the question is issued, not when answered."""

    __tablename__ = "game_answers"
    __table_args__ = (
        UniqueConstraint("session_id", "position"),
        CheckConstraint("position >= 1", name="position_positive"),
        CheckConstraint("chosen_index BETWEEN 0 AND 3", name="chosen_index_range"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("game_sessions.id", ondelete="CASCADE")
    )
    position: Mapped[int] = mapped_column(Integer)
    question_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("questions.id"), index=True
    )
    # Permutation: option_order[displayed_index] = canonical_index.
    option_order: Mapped[list[int]] = mapped_column(JSONB)
    served_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Canonical index (already mapped through option_order), comparable with correct_index.
    chosen_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    session: Mapped[GameSession] = relationship(back_populates="answers")
