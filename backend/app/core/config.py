"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

# Resolve repository root .env regardless of current working directory
_ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Centralized application configuration."""

    model_config = SettingsConfigDict(
        env_file=str(_ROOT_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="Enterprise AI Knowledge Assistant")
    app_env: str = Field(default="development")
    log_level: str = Field(default="INFO")

    backend_host: str = Field(default="127.0.0.1")
    backend_port: int = Field(default=8000)
    cors_origins: str = Field(default="http://localhost:5173")

    postgres_host: str = Field(default="127.0.0.1")
    postgres_port: int = Field(default=5432)
    postgres_db: str = Field(default="enterprise_ai_knowledge")
    postgres_user: str = Field(default="eaka_user")
    postgres_password: str | None = Field(default=None)
    database_url: str | None = Field(default=None)

    @model_validator(mode="after")
    def validate_database_configuration(self) -> "Settings":
        """Ensure either DATABASE_URL or full PostgreSQL credentials are provided."""
        if not self.database_url and not self.postgres_password:
            raise ValueError(
                "Database configuration is incomplete: set either DATABASE_URL "
                "or POSTGRES_PASSWORD in your environment / .env file."
            )
        return self

    @property
    def cors_origin_list(self) -> List[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

    @property
    def sqlalchemy_database_url(self) -> str:
        """Return explicit DATABASE_URL or build one safely via SQLAlchemy URL.create()."""
        if self.database_url:
            return self.database_url
        url = URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )
        return url.render_as_string(hide_password=False)


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
