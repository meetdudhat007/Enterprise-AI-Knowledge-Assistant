"""Pytest fixtures providing an isolated PostgreSQL test database via Alembic."""

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.database.connection import get_db
from app.main import app


def _resolve_test_database_url() -> str:
    """Resolve isolated test database URL and guarantee it is never the dev database."""
    settings = get_settings()
    dev_url = make_url(settings.sqlalchemy_database_url)

    explicit_test_url = os.environ.get("TEST_DATABASE_URL")
    if explicit_test_url:
        test_url = make_url(explicit_test_url)
    else:
        test_db_name = f"{dev_url.database}_test"
        test_url = dev_url.set(database=test_db_name)

    if test_url.database == dev_url.database and test_url.host == dev_url.host:
        raise RuntimeError(
            "Safety abort: TEST_DATABASE_URL points to the development database."
        )

    return test_url.render_as_string(hide_password=False)


@pytest.fixture(scope="session")
def test_engine():
    """Run Alembic migrations once on the isolated test database and yield engine."""
    test_url = _resolve_test_database_url()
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
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=test_engine, future=True
    )
    with test_engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE organization_invitations, user_sessions, "
                "memberships, users, organizations RESTART IDENTITY CASCADE"
            )
        )

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient backed by the isolated test database session."""

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
