"""Password hashing, token generation, email normalization, and timing-safe helpers."""

import hashlib
import hmac
import secrets
from datetime import datetime, timezone

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128

_PASSWORD_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=2,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)


def utcnow() -> datetime:
    """Return timezone-aware current UTC timestamp."""
    return datetime.now(timezone.utc)


def normalize_email(email: str) -> str:
    """Normalize an email address for consistent storage and lookup."""
    return email.strip().lower()


def validate_password_policy(password: str) -> str:
    """Validate password length bounds without arbitrary character-class rules."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters long."
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(
            f"Password must not exceed {MAX_PASSWORD_LENGTH} characters."
        )
    return password


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    validate_password_policy(password)
    return _PASSWORD_HASHER.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    if not plain_password or len(plain_password) > MAX_PASSWORD_LENGTH:
        return False
    try:
        return _PASSWORD_HASHER.verify(password_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def generate_secure_token(num_bytes: int = 32) -> str:
    """Generate a URL-safe cryptographically secure random token."""
    return secrets.token_urlsafe(num_bytes)


def hash_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest of an opaque session, CSRF, or invitation token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def constant_time_equals(first: str, second: str) -> bool:
    """Compare two strings using constant-time comparison."""
    return hmac.compare_digest(first.encode("utf-8"), second.encode("utf-8"))
