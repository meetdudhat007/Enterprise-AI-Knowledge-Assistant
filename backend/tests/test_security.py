"""Unit tests for Argon2id password hashing, password policy, and security helpers."""

import pytest

from app.core.security import (
    constant_time_equals,
    generate_secure_token,
    hash_password,
    hash_token,
    normalize_email,
    validate_password_policy,
    verify_password,
)


def test_argon2id_hashing_and_verification() -> None:
    """Passwords are hashed with Argon2id, differ from plaintext, and verify properly."""
    raw_password = "correct horse battery staple"
    hashed = hash_password(raw_password)

    assert hashed != raw_password
    assert hashed.startswith("$argon2id$")
    assert verify_password(raw_password, hashed) is True
    assert verify_password("wrong-password-attempt", hashed) is False


def test_verify_password_handles_corrupt_hash_safely() -> None:
    """Invalid stored hashes fail verification cleanly without raising exceptions."""
    assert verify_password("valid-length-password", "not-a-valid-argon2-hash") is False
    assert verify_password("", "$argon2id$v=19$m=65536,t=3,p=2$abc$def") is False


def test_password_policy_bounds() -> None:
    """Enforce minimum (12) and maximum (128) password length without character-class rules."""
    with pytest.raises(ValueError, match="at least 12"):
        validate_password_policy("shortpass11")

    with pytest.raises(ValueError, match="not exceed 128"):
        validate_password_policy("a" * 129)

    # Lowercase-only 12+ character passphrase must be accepted
    assert validate_password_policy("twelvechars!") == "twelvechars!"
    assert validate_password_policy("alllowercasepassphrase") == "alllowercasepassphrase"


def test_email_normalization_and_token_hashing() -> None:
    """Emails normalize consistently and opaque tokens hash deterministically."""
    assert normalize_email("  Alice.Smith@Example.COM ") == "alice.smith@example.com"

    token1 = generate_secure_token(32)
    token2 = generate_secure_token(32)
    assert token1 != token2
    assert len(hash_token(token1)) == 64
    assert hash_token(token1) != token1
    assert constant_time_equals(hash_token(token1), hash_token(token1)) is True
    assert constant_time_equals(hash_token(token1), hash_token(token2)) is False
