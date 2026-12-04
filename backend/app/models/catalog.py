import uuid

from sqlalchemy import Boolean, ForeignKey, String, UniqueConstraint, false
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin


class Track(IdMixin, Base):
    __tablename__ = "tracks"

    slug: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(128))

    categories: Mapped[list["Category"]] = relationship(back_populates="track")

    def __str__(self) -> str:
        return self.slug


class Category(IdMixin, Base):
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("track_id", "slug"),)

    track_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tracks.id"))
    slug: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(128))
    is_locked_by_default: Mapped[bool] = mapped_column(
        Boolean, server_default=false(), default=False
    )

    track: Mapped[Track] = relationship(back_populates="categories")

    def __str__(self) -> str:
        return f"{self.track.slug}/{self.slug}" if "track" in self.__dict__ else self.slug
