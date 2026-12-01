"""Application settings loaded from environment variables."""

import ipaddress
from functools import lru_cache
from pathlib import Path
from typing import List, Literal
from urllib.parse import urlparse

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

# Resolve repository root regardless of current working directory
_REPO_ROOT = Path(__file__).resolve().parents[3]
_ROOT_ENV_FILE = _REPO_ROOT / ".env"
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def is_loopback_host(hostname: str | None) -> bool:
    """Return True only for explicitly recognized loopback hostnames or IP addresses."""
    if not hostname:
        return False
    normalized = hostname.strip().lower().rstrip(".")
    if normalized in _LOOPBACK_HOSTS:
        return True
    try:
        return ipaddress.ip_address(normalized).is_loopback
    except ValueError:
        return False


def validate_llm_base_url(base_url: str) -> str:
    """Validate LLM endpoint URL: require HTTPS remotely and permit HTTP only on loopback."""
    cleaned_url = (base_url or "").strip().rstrip("/")
    if not cleaned_url:
        raise ValueError("LLM_BASE_URL must not be empty.")

    parsed = urlparse(cleaned_url)
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(
            "LLM base URL must be a valid https:// endpoint (or http:// on loopback)."
        )
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("LLM base URL must not embed credentials.")
    try:
        _ = parsed.port
    except ValueError as exc:
        raise ValueError("LLM base URL contains an invalid port.") from exc

    hostname = parsed.hostname
    if not hostname:
        raise ValueError("LLM base URL must include a valid host.")
    if parsed.query or parsed.fragment:
        raise ValueError("LLM base URL must not contain query parameters or fragments.")
    if scheme == "http" and not is_loopback_host(hostname):
        raise ValueError(
            "Plain HTTP is permitted only for loopback LLM endpoints; remote endpoints must use HTTPS."
        )
    return cleaned_url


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

    # Phase 5: Semantic retrieval, context selection, RAG limits, and LLM provider
    retrieval_top_k: int = Field(default=12, ge=1, le=50)
    retrieval_min_similarity: float = Field(default=0.25, ge=0.0, le=1.0)
    retrieval_max_context_chunks: int = Field(default=6, ge=1, le=20)
    retrieval_max_chunks_per_document: int = Field(default=3, ge=1, le=10)
    rag_max_context_chars: int = Field(default=6000, ge=500, le=50000)
    rag_max_question_chars: int = Field(default=2000, ge=10, le=10000)
    rag_max_history_messages: int = Field(default=10, ge=0, le=40)
    rag_max_history_chars: int = Field(default=4000, ge=0, le=30000)
    rag_duplicate_similarity_threshold: float = Field(default=0.90, ge=0.5, le=1.0)
    llm_provider: Literal["openai_compatible", "mock"] = Field(
        default="openai_compatible"
    )
    llm_api_key: str | None = Field(default=None)
    llm_base_url: str = Field(default="https://api.openai.com/v1")
    llm_model: str = Field(default="gpt-4o-mini")
    llm_timeout_seconds: float = Field(default=30.0, gt=0.5, le=180.0)
    llm_max_output_tokens: int = Field(default=800, ge=50, le=4096)
    llm_temperature: float = Field(default=0.0, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_configuration(self) -> "Settings":
        """Validate database credentials, CORS, cookies, chunking, embedding, and RAG settings."""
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
        if self.retrieval_max_context_chunks > self.retrieval_top_k:
            raise ValueError(
                "RETRIEVAL_MAX_CONTEXT_CHUNKS cannot exceed RETRIEVAL_TOP_K."
            )
        if self.rag_max_context_chars < self.chunk_size:
            raise ValueError(
                "RAG_MAX_CONTEXT_CHARS must be at least CHUNK_SIZE."
            )
        if not self.llm_model.strip():
            raise ValueError("LLM_MODEL must not be empty.")
        self.llm_base_url = validate_llm_base_url(self.llm_base_url)
        if (
            self.llm_provider == "mock"
            and self.app_env.strip().lower() == "production"
        ):
            raise ValueError(
                "LLM_PROVIDER=mock is not allowed when APP_ENV=production."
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
