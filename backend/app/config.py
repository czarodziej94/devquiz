from functools import lru_cache
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str
    env: Literal["local", "test", "prod"] = "local"

    # Admin panel (SQLAdmin) is mounted only when both are set; until accounts exist (stage 3).
    admin_password: str | None = None
    session_secret: str | None = None

    @field_validator("admin_password", "session_secret", mode="before")
    @classmethod
    def empty_means_unset(cls, v: str | None) -> str | None:
        # docker compose passes unset variables as empty strings.
        return v or None

    @model_validator(mode="after")
    def admin_settings_are_all_or_nothing(self) -> "Settings":
        if (self.admin_password is None) != (self.session_secret is None):
            raise ValueError("admin_password and session_secret must be set together")
        if self.session_secret is not None and len(self.session_secret) < 32:
            raise ValueError("session_secret must be at least 32 characters")
        return self

    @field_validator("database_url")
    @classmethod
    def require_async_driver(cls, v: str) -> str:
        if not v.startswith("postgresql+asyncpg://"):
            raise ValueError("database_url must start with postgresql+asyncpg://")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
