import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin


class User(IdMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        # Public nick: unique ignoring case, so "Ann" and "ann" cannot coexist.
        Index("uq_users_display_name_lower", func.lower(text("display_name")), unique=True),
    )

    # Stored lowercased. Private: never returned by a public endpoint.
    email: Mapped[str] = mapped_column(String(320), unique=True)
    # NULL until the user picks a nick right after the first login.
    display_name: Mapped[str | None] = mapped_column(String(32), nullable=True)
    plan: Mapped[str] = mapped_column(String(16), default="free", server_default="free")
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    permanent_points: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    oauth_accounts: Mapped[list["OAuthAccount"]] = relationship(back_populates="user")

    def __str__(self) -> str:
        return self.display_name or str(self.id)


class OAuthAccount(IdMixin, Base):
    __tablename__ = "oauth_accounts"
    __table_args__ = (UniqueConstraint("provider", "provider_user_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), index=True
    )
    provider: Mapped[str] = mapped_column(String(16))
    provider_user_id: Mapped[str] = mapped_column(String(128))

    user: Mapped[User] = relationship(back_populates="oauth_accounts")


class UserSession(IdMixin, Base):
    """A login session. The cookie holds a random token; only its SHA-256 hash is stored."""

    __tablename__ = "user_sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
