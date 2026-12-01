"""HTTP cookie helpers for session and CSRF tokens."""

from fastapi import Response

from app.core.config import Settings


def set_auth_cookies(
    response: Response,
    settings: Settings,
    raw_session_token: str,
    raw_csrf_token: str,
) -> None:
    """Attach HttpOnly session cookie and readable CSRF cookie to a response."""
    max_age_seconds = settings.session_expire_hours * 3600
    cookie_kwargs: dict[str, object] = {
        "max_age": max_age_seconds,
        "path": "/",
        "secure": settings.effective_cookie_secure,
        "samesite": settings.cookie_samesite,
    }
    if settings.cookie_domain:
        cookie_kwargs["domain"] = settings.cookie_domain

    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_session_token,
        httponly=True,
        **cookie_kwargs,  # type: ignore[arg-type]
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=raw_csrf_token,
        httponly=False,
        **cookie_kwargs,  # type: ignore[arg-type]
    )


def set_csrf_cookie(
    response: Response,
    settings: Settings,
    raw_csrf_token: str,
) -> None:
    """Rotate only the readable CSRF cookie."""
    max_age_seconds = settings.session_expire_hours * 3600
    cookie_kwargs: dict[str, object] = {
        "max_age": max_age_seconds,
        "path": "/",
        "secure": settings.effective_cookie_secure,
        "samesite": settings.cookie_samesite,
    }
    if settings.cookie_domain:
        cookie_kwargs["domain"] = settings.cookie_domain

    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=raw_csrf_token,
        httponly=False,
        **cookie_kwargs,  # type: ignore[arg-type]
    )


def clear_auth_cookies(response: Response, settings: Settings) -> None:
    """Expire both session and CSRF cookies on logout or session invalidation."""
    delete_kwargs: dict[str, object] = {
        "path": "/",
        "secure": settings.effective_cookie_secure,
        "samesite": settings.cookie_samesite,
    }
    if settings.cookie_domain:
        delete_kwargs["domain"] = settings.cookie_domain

    response.delete_cookie(
        key=settings.session_cookie_name,
        httponly=True,
        **delete_kwargs,  # type: ignore[arg-type]
    )
    response.delete_cookie(
        key=settings.csrf_cookie_name,
        httponly=False,
        **delete_kwargs,  # type: ignore[arg-type]
    )
