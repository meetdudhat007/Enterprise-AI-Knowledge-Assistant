"""Pytest fixtures providing an isolated PostgreSQL test database via Alembic."""

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.database.connection import get_db
from app.main import app
from tests.db_safety import (
    ensure_truncate_allowed,
    resolve_and_validate_test_database_url,
)


@pytest.fixture(scope="session")
def test_engine():
    """Validate test DB safety, run Alembic migrations on isolated DB, and yield engine."""
    settings = get_settings()
    test_url = resolve_and_validate_test_database_url(settings=settings)
    backend_dir = Path(__file__).resolve().parents[1]

    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))

    # Temporarily point settings/Alembic at the isolated test database
    original_db_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = test_url
    get_settings.cache_clear()
    try:
        command.upgrade(alembic_cfg, "head")
    finally:
        if original_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = original_db_url
        get_settings.cache_clear()

    engine = create_engine(test_url, pool_pre_ping=True, future=True)
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(test_engine) -> Generator[Session, None, None]:
    """Provide a clean test database session with truncated tables per test."""
    settings = get_settings()
    ensure_truncate_allowed(
        target_db_name=test_engine.url.database,
        settings=settings,
    )

    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=test_engine, future=True
    )
    with test_engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE messages, conversations, document_chunks, documents, "
                "organization_invitations, user_sessions, "
                "memberships, users, organizations RESTART IDENTITY CASCADE"
            )
        )

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(test_engine, db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient using isolated per-request sessions against the test DB."""
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=test_engine, future=True
    )

    def _override_get_db() -> Generator[Session, None, None]:
        req_session = TestingSessionLocal()
        try:
            yield req_session
        finally:
            req_session.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
