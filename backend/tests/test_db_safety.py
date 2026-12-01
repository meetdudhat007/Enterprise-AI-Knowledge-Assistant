"""Tests verifying integration test database safety guards."""

import pytest
from sqlalchemy.engine import make_url

from app.core.config import Settings
from tests.db_safety import (
    ensure_truncate_allowed,
    resolve_and_validate_test_database_url,
)


def _make_dev_settings(app_env: str = "development") -> Settings:
    return Settings(
        _env_file=None,
        app_env=app_env,
        postgres_user="eaka_user",
        postgres_password="dev-password",
        postgres_host="127.0.0.1",
        postgres_port=5432,
        postgres_db="enterprise_ai_knowledge",
    )


def test_rejects_development_database_even_on_different_host_or_port() -> None:
    """Reject a test DB sharing the dev DB name regardless of host or port."""
    settings = _make_dev_settings()
    environ = {
        "APP_ENV": "development",
        "TEST_DATABASE_ALLOW_TRUNCATE": "true",
        "TEST_DATABASE_URL": "postgresql+psycopg://eaka_user:pw@other-host:5433/enterprise_ai_knowledge",
    }

    with pytest.raises(RuntimeError, match="same name as the configured development database"):
        resolve_and_validate_test_database_url(settings=settings, environ=environ)


def test_rejects_database_without_test_suffix() -> None:
    """Reject a test DB whose name does not end with '_test'."""
    settings = _make_dev_settings()
    environ = {
        "APP_ENV": "development",
        "TEST_DATABASE_ALLOW_TRUNCATE": "true",
        "TEST_DATABASE_URL": "postgresql+psycopg://eaka_user:pw@127.0.0.1:5432/staging_db",
    }

    with pytest.raises(RuntimeError, match="must end with '_test'"):
        resolve_and_validate_test_database_url(settings=settings, environ=environ)


def test_rejects_production_environment() -> None:
    """Reject test execution when APP_ENV=production."""
    settings = _make_dev_settings(app_env="production")
    environ = {
        "APP_ENV": "production",
        "TEST_DATABASE_ALLOW_TRUNCATE": "true",
        "TEST_DATABASE_URL": "postgresql+psycopg://eaka_user:pw@127.0.0.1:5432/enterprise_ai_knowledge_test",
    }

    with pytest.raises(RuntimeError, match="APP_ENV=production"):
        resolve_and_validate_test_database_url(settings=settings, environ=environ)


def test_rejects_missing_or_false_truncate_opt_in() -> None:
    """Reject migration/truncation when TEST_DATABASE_ALLOW_TRUNCATE is not 'true'."""
    settings = _make_dev_settings()
    base_url = "postgresql+psycopg://eaka_user:pw@127.0.0.1:5432/enterprise_ai_knowledge_test"

    with pytest.raises(RuntimeError, match="TEST_DATABASE_ALLOW_TRUNCATE=true"):
        resolve_and_validate_test_database_url(
            settings=settings,
            environ={"APP_ENV": "development", "TEST_DATABASE_URL": base_url},
        )

    with pytest.raises(RuntimeError, match="TEST_DATABASE_ALLOW_TRUNCATE=true"):
        ensure_truncate_allowed(
            target_db_name="enterprise_ai_knowledge_test",
            settings=settings,
            environ={"APP_ENV": "development", "TEST_DATABASE_ALLOW_TRUNCATE": "false"},
        )


def test_allows_properly_configured_isolated_test_database() -> None:
    """Accept an isolated '_test' DB when APP_ENV is non-production and opt-in is set."""
    settings = _make_dev_settings()
    environ = {
        "APP_ENV": "development",
        "TEST_DATABASE_ALLOW_TRUNCATE": "true",
        "TEST_DATABASE_URL": "postgresql+psycopg://eaka_user:pw@127.0.0.1:5432/enterprise_ai_knowledge_test",
    }

    resolved = resolve_and_validate_test_database_url(settings=settings, environ=environ)
    parsed = make_url(resolved)
    assert parsed.database == "enterprise_ai_knowledge_test"

    ensure_truncate_allowed(
        target_db_name=parsed.database,
        settings=settings,
        environ=environ,
    )
