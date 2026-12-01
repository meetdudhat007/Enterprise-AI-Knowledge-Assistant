"""Session authentication and CSRF protection dependencies."""

from datetime import datetime, timedelta, timezone

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings, get_settings
from app.core.exceptions import forbidden_error, unauthorized_error
from app.core.security import constant_time_equals, hash_token, utcnow
from app.database.connection import get_db
from app.models.user import User
from app.models.user_session import UserSession

_LAST_SEEN_UPDATE_INTERVAL = timedelta(minutes=5)


def _ensure_utc(dt: datetime) -> datetime:
    """Ensure datetime is timezone-aware UTC for comparison."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _load_valid_session(
    request: Request,
    db: Session,
    settings: Settings,
) -> UserSession | None:
    """Resolve and validate the session cookie against user_sessions and users."""
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        return None

    token_digest = hash_token(raw_token)
    stmt = (
        select(UserSession)
        .options(joinedload(UserSession.user), joinedload(UserSession.active_organization))
        .where(UserSession.session_token_hash == token_digest)
    )
    session = db.scalars(stmt).first()
    if session is None:
        return None

    now = utcnow()
    if session.revoked_at is not None:
        return None
    if _ensure_utc(session.expires_at) <= now:
        return None
    if session.user is None or not session.user.is_active:
        return None

    if now - _ensure_utc(session.last_seen_at) >= _LAST_SEEN_UPDATE_INTERVAL:
        session.last_seen_at = now
        db.commit()

    return session


def _assert_valid_csrf(
    request: Request,
    session: UserSession,
    settings: Settings,
) -> None:
    """Verify X-CSRF-Token header matches both CSRF cookie and stored session hash."""
    header_token = request.headers.get("X-CSRF-Token")
    cookie_token = request.cookies.get(settings.csrf_cookie_name)

    if not header_token or not cookie_token:
        raise forbidden_error("CSRF token is missing.")
    if not constant_time_equals(header_token, cookie_token):
        raise forbidden_error("CSRF token mismatch.")
    if not constant_time_equals(hash_token(header_token), session.csrf_token_hash):
        raise forbidden_error("CSRF token is invalid.")


def get_optional_session(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserSession | None:
    """Return the authenticated UserSession if a valid cookie is present, else None."""
    return _load_valid_session(request, db, settings)


def get_current_session(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserSession:
    """Require a valid, non-expired, non-revoked session for an active user."""
    session = _load_valid_session(request, db, settings)
    if session is None:
        raise unauthorized_error("Not authenticated or session has expired.")
    return session


def get_current_user(
    session: UserSession = Depends(get_current_session),
) -> User:
    """Return the currently authenticated active user."""
    return session.user


def verify_csrf_token(
    request: Request,
    session: UserSession = Depends(get_current_session),
    settings: Settings = Depends(get_settings),
) -> UserSession:
    """Validate X-CSRF-Token header against both CSRF cookie and stored hash."""
    _assert_valid_csrf(request, session, settings)
    return session


def verify_optional_session_csrf(
    request: Request,
    session: UserSession | None = Depends(get_optional_session),
    settings: Settings = Depends(get_settings),
) -> UserSession | None:
    """Enforce CSRF when an authenticated session cookie is present."""
    if session is not None:
        _assert_valid_csrf(request, session, settings)
    return session
