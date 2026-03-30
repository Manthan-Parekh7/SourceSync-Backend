from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_cors() -> list[str]:
    return ["*"]


class Settings(BaseSettings):
    """Application settings loaded from environment variables / .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # ── Application ──────────────────────────────────────────────
    app_env: str = Field(default="development")
    app_name: str = Field(default="SourceSync")
    app_version: str = Field(default="1.0.0")
    debug: bool = Field(default=False)

    # ── PostgreSQL ───────────────────────────────────────────────
    postgres_host: str = Field(default="localhost")
    postgres_port: int = Field(default=5432)
    postgres_db: str = Field(default="sourcesync")
    postgres_user: str = Field(default="sourcesync")
    postgres_password: str = Field(default="changeme")

    # ── Redis ────────────────────────────────────────────────────
    redis_host: str = Field(default="localhost")
    redis_port: int = Field(default=6379)
    redis_db: int = Field(default=0)

    # ── GitHub ───────────────────────────────────────────────────
    github_token: str = Field(default="")
    github_webhook_secret: str = Field(default="")
    github_app_id: str = Field(default="")
    github_app_name: str = Field(default="")
    github_app_private_key: str = Field(default="")
    github_app_private_key_path: str = Field(default="")

    # ── Frontend ─────────────────────────────────────────────────
    frontend_redirect_url: str = Field(default="https://sourcenode.dev/github/")

    # ── Webhook ──────────────────────────────────────────────────
    webhook_base_url: str = Field(default="https://localhost:8000")

    # ── CORS ─────────────────────────────────────────────────────
    cors_allowed_origins: list[str] | str = Field(default_factory=_default_cors)

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def _split_cors(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [item.strip() for item in v.split(",") if item.strip()]
        return v

    # ── Server ───────────────────────────────────────────────────
    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8000)

    # ── Derived properties ───────────────────────────────────────
    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def async_database_url(self) -> str:
        """Async driver URL — swap driver when migrating to asyncpg."""
        return self.database_url

    @property
    def redis_url(self) -> str:
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"

    @property
    def celery_broker_url(self) -> str:
        return self.redis_url

    @property
    def celery_result_backend(self) -> str:
        return self.redis_url

    @property
    def github_app_install_url(self) -> str:
        if self.github_app_name:
            return f"https://github.com/apps/{self.github_app_name}/installations/new"
        return ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached singleton of application settings."""
    return Settings()
