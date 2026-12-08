from functools import lru_cache
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SESSION_SECRET = "dev-only-secret-do-not-use-in-production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str
    env: Literal["local", "test", "prod"] = "local"

    # Public origin of the site (the Next.js host). The API sees only its internal host, so
    # OAuth redirect URIs and the Origin check are built from this value.
    public_base_url: str = "http://localhost:3000"

    # How many entries at the END of X-Forwarded-For were added by our own infrastructure
    # (see ratelimit.client_ip). 0 = ignore the header and use the connecting peer. Calibrated
    # on prod from the "proxy chain" log line; wrong values weaken or over-tighten IP limits.
    trusted_proxy_hops: int = 0

    # Signs the short-lived OAuth state cookie. Must be set in prod.
    session_secret: str = DEV_SESSION_SECRET

    # An OAuth provider is enabled only when both its id and secret are set.
    google_client_id: str | None = None
    google_client_secret: str | None = None
    github_client_id: str | None = None
    github_client_secret: str | None = None

    @field_validator(
        "google_client_id",
        "google_client_secret",
        "github_client_id",
        "github_client_secret",
        mode="before",
    )
    @classmethod
    def empty_means_unset(cls, v: str | None) -> str | None:
        # docker compose passes unset variables as empty strings.
        return v or None

    @field_validator("public_base_url")
    @classmethod
    def normalize_public_base_url(cls, v: str) -> str:
        return v.rstrip("/")

    @model_validator(mode="after")
    def check_secrets(self) -> "Settings":
        if len(self.session_secret) < 32:
            raise ValueError("session_secret must be at least 32 characters")
        if self.env == "prod" and self.session_secret == DEV_SESSION_SECRET:
            raise ValueError("session_secret must be set explicitly in prod")
        return self

    @field_validator("database_url")
    @classmethod
    def require_async_driver(cls, v: str) -> str:
        if not v.startswith("postgresql+asyncpg://"):
            raise ValueError("database_url must start with postgresql+asyncpg://")
        return v

    def provider_credentials(self, provider: str) -> tuple[str, str] | None:
        pairs = {
            "google": (self.google_client_id, self.google_client_secret),
            "github": (self.github_client_id, self.github_client_secret),
        }
        client_id, secret = pairs.get(provider, (None, None))
        return (client_id, secret) if client_id and secret else None


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
