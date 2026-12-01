"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List, Literal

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

    session_cookie_name: str = Field(default="eaka_session")
    csrf_cookie_name: str = Field(default="eaka_csrf")
    session_expire_hours: int = Field(default=24, ge=1, le=720)
    invitation_expire_hours: int = Field(default=48, ge=1, le=720)
    cookie_secure: bool | None = Field(default=None)
    cookie_samesite: Literal["lax", "strict", "none"] = Field(default="lax")
    cookie_domain: str | None = Field(default=None)

    @model_validator(mode="after")
    def validate_configuration(self) -> "Settings":
        """Validate required database credentials and secure CORS configuration."""
        if not self.database_url and not self.postgres_password:
            raise ValueError(
                "Database configuration is incomplete: set either DATABASE_URL "
                "or POSTGRES_PASSWORD in your environment / .env file."
            )
        if "*" in self.cors_origin_list:
            raise ValueError(
                "CORS_ORIGINS cannot contain wildcard '*' when credentialed "
                "cookie authentication is enabled."
            )
        if self.cookie_domain == "":
            self.cookie_domain = None
        return self

    @property
    def effective_cookie_secure(self) -> bool:
        """Default Secure cookies to True outside local development/test environments."""
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.app_env.strip().lower() not in {"development", "dev", "local", "test"}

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
