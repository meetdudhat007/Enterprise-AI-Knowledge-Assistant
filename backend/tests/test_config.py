"""Tests for application configuration and database URL construction."""

import pytest
from pydantic import ValidationError
from sqlalchemy.engine import make_url

from app.core.config import Settings


def test_settings_fail_clearly_when_database_config_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Settings raises ValidationError when neither DATABASE_URL nor POSTGRES_PASSWORD is set."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)

    with pytest.raises(ValidationError, match="Database configuration is incomplete"):
        Settings(_env_file=None)


def test_database_url_handles_special_characters_safely(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Programmatic URL construction safely encodes special characters in credentials."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)

    raw_user = "user@org"
    raw_password = "p@ss:w/rd#1?%"

    settings = Settings(
        _env_file=None,
        postgres_user=raw_user,
        postgres_password=raw_password,
        postgres_host="127.0.0.1",
        postgres_port=5432,
        postgres_db="enterprise_ai_knowledge",
    )

    parsed = make_url(settings.sqlalchemy_database_url)
    assert parsed.username == raw_user
    assert parsed.password == raw_password
    assert parsed.host == "127.0.0.1"
    assert parsed.port == 5432
    assert parsed.database == "enterprise_ai_knowledge"
