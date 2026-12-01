"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List, Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

# Resolve repository root regardless of current working directory
_REPO_ROOT = Path(__file__).resolve().parents[3]
_ROOT_ENV_FILE = _REPO_ROOT / ".env"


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

    # Phase 4: Document storage, extraction, chunking, and embeddings
    document_storage_root: str = Field(default="./storage/documents")
    max_upload_size_mb: int = Field(default=20, gt=0, le=500)
    max_pdf_pages: int = Field(default=500, gt=0, le=10000)
    chunk_size: int = Field(default=1000, gt=0, le=20000)
    chunk_overlap: int = Field(default=150, ge=0)
    embedding_provider: Literal["sentence_transformers"] = Field(
        default="sentence_transformers"
    )
    embedding_model: str = Field(default="sentence-transformers/all-MiniLM-L6-v2")
    embedding_dimension: int = Field(default=384, gt=0, le=4096)
    embedding_device: str = Field(default="cpu")
    embedding_batch_size: int = Field(default=32, gt=0, le=512)
    processing_worker_limit: int = Field(default=2, gt=0, le=16)

    @model_validator(mode="after")
    def validate_configuration(self) -> "Settings":
        """Validate database credentials, CORS, cookies, chunking, and embedding settings."""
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
        if self.cookie_samesite == "none" and not self.effective_cookie_secure:
            raise ValueError(
                "COOKIE_SAMESITE=none requires Secure cookies (COOKIE_SECURE=true or production APP_ENV)."
            )
        if not self.document_storage_root.strip():
            raise ValueError("DOCUMENT_STORAGE_ROOT must not be empty.")
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be strictly less than CHUNK_SIZE.")
        if not self.embedding_model.strip():
            raise ValueError("EMBEDDING_MODEL must not be empty.")
        if self.embedding_dimension != 384 and self.embedding_model == "sentence-transformers/all-MiniLM-L6-v2":
            raise ValueError(
                "EMBEDDING_DIMENSION must match 384 for sentence-transformers/all-MiniLM-L6-v2."
            )
        return self

    @property
    def max_upload_size_bytes(self) -> int:
        """Maximum allowed upload payload size in bytes."""
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def resolved_storage_root(self) -> Path:
        """Resolve local document storage root safely relative to repository root."""
        raw_path = Path(self.document_storage_root.strip())
        if raw_path.is_absolute():
            return raw_path.resolve()
        return (_REPO_ROOT / raw_path).resolve()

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
