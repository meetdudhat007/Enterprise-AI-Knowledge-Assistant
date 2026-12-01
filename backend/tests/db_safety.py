"""Safety guards preventing integration tests from touching dev/prod databases."""

import os
from collections.abc import Mapping

from sqlalchemy.engine import make_url

from app.core.config import Settings


def assert_test_environment_safe(
    settings: Settings,
    environ: Mapping[str, str] = os.environ,
) -> None:
    """Reject production execution and require explicit destructive-test opt-in."""
    app_env = (environ.get("APP_ENV") or settings.app_env).strip().lower()
    if app_env == "production":
        raise RuntimeError(
            "Safety abort: integration tests cannot run when APP_ENV=production."
        )

    allow_truncate = environ.get("TEST_DATABASE_ALLOW_TRUNCATE", "").strip().lower()
    if allow_truncate != "true":
        raise RuntimeError(
            "Safety abort: set TEST_DATABASE_ALLOW_TRUNCATE=true to allow isolated "
            "test database migrations and table truncation."
        )


def validate_test_database_name(
    test_db_name: str | None,
    dev_db_name: str | None,
) -> None:
    """Ensure the test database is distinct from dev DB and uses the '_test' suffix."""
    if not test_db_name:
        raise RuntimeError(
            "Safety abort: test database URL must specify a database name."
        )
    if test_db_name == dev_db_name:
        raise RuntimeError(
            f"Safety abort: test database '{test_db_name}' cannot have the same "
            "name as the configured development database (regardless of host or port)."
        )
    if not test_db_name.endswith("_test"):
        raise RuntimeError(
            f"Safety abort: test database '{test_db_name}' must end with '_test'."
        )


def resolve_and_validate_test_database_url(
    settings: Settings,
    environ: Mapping[str, str] = os.environ,
) -> str:
    """Validate environment and return a safe isolated test database URL."""
    assert_test_environment_safe(settings=settings, environ=environ)

    dev_url = make_url(settings.sqlalchemy_database_url)
    explicit_test_url = environ.get("TEST_DATABASE_URL")

    if explicit_test_url is not None:
        cleaned = explicit_test_url.strip()
        if not cleaned:
            raise RuntimeError(
                "Safety abort: TEST_DATABASE_URL cannot be empty; refusing to fall back."
            )
        test_url = make_url(cleaned)
    else:
        if not dev_url.database:
            raise RuntimeError(
                "Safety abort: development database name is missing; cannot derive '_test' DB."
            )
        test_url = dev_url.set(database=f"{dev_url.database}_test")

    validate_test_database_name(
        test_db_name=test_url.database,
        dev_db_name=dev_url.database,
    )
    return test_url.render_as_string(hide_password=False)


def ensure_truncate_allowed(
    target_db_name: str | None,
    settings: Settings,
    environ: Mapping[str, str] = os.environ,
) -> None:
    """Verify all safety preconditions immediately before truncating test tables."""
    assert_test_environment_safe(settings=settings, environ=environ)
    dev_url = make_url(settings.sqlalchemy_database_url)
    validate_test_database_name(
        test_db_name=target_db_name,
        dev_db_name=dev_url.database,
    )
