"""Authentication, session lifecycle, and invitation acceptance endpoints."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.cookies import clear_auth_cookies, set_auth_cookies, set_csrf_cookie
from app.database.connection import get_db
from app.dependencies.auth import (
    get_current_session,
    verify_csrf_token,
    verify_optional_session_csrf,
)
from app.models.user_session import UserSession
from app.schemas.auth import (
    AcceptInvitationRequest,
    ChangePasswordRequest,
    LoginRequest,
    MeResponse,
    MessageResponse,
    RegisterRequest,
    SwitchOrganizationRequest,
)
from app.services import auth_service, invitation_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=MeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register initial organization and administrator",
    description=(
        "Creates a new organization, registers the first user as `organization_admin`, "
        "creates a database-backed session, and sets HttpOnly session and readable CSRF cookies."
    ),
)
def register(
    payload: RegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MeResponse:
    """Register a new organization and its initial administrator account."""
    me, raw_session_token, raw_csrf_token = auth_service.register_organization_admin(
        db=db, settings=settings, payload=payload
    )
    set_auth_cookies(
        response=response,
        settings=settings,
        raw_session_token=raw_session_token,
        raw_csrf_token=raw_csrf_token,
    )
    return me


@router.post(
    "/login",
    response_model=MeResponse,
    summary="Authenticate user and start session",
    description=(
        "Verifies email and Argon2id password, sets HttpOnly session and readable CSRF cookies, "
        "and returns the user's safe profile and organization memberships."
    ),
)
def login(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MeResponse:
    """Authenticate an existing active user and issue session + CSRF cookies."""
    me, raw_session_token, raw_csrf_token = auth_service.login_user(
        db=db, settings=settings, payload=payload
    )
    set_auth_cookies(
        response=response,
        settings=settings,
        raw_session_token=raw_session_token,
        raw_csrf_token=raw_csrf_token,
    )
    return me


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Revoke current session and clear cookies",
    description=(
        "Requires an authenticated session cookie and matching `X-CSRF-Token` header. "
        "Revokes the database session and clears session and CSRF cookies."
    ),
)
def logout(
    response: Response,
    session: UserSession = Depends(verify_csrf_token),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    """Revoke the current session and expire auth cookies."""
    auth_service.logout_session(db=db, session=session)
    clear_auth_cookies(response=response, settings=settings)
    return MessageResponse(message="Logged out successfully.")


@router.get(
    "/me",
    response_model=MeResponse,
    summary="Get current user and active organization",
    description="Returns the authenticated user's profile, memberships, and active organization.",
)
def get_me(
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> MeResponse:
    """Return authenticated user profile and organization memberships."""
    return auth_service.build_me_response(db=db, session=session)


@router.post(
    "/switch-organization",
    response_model=MeResponse,
    summary="Switch active organization on current session",
    description=(
        "Requires an authenticated session and `X-CSRF-Token` header. Verifies active membership "
        "in the target organization, updates the session, and rotates the CSRF cookie."
    ),
)
def switch_organization(
    payload: SwitchOrganizationRequest,
    response: Response,
    session: UserSession = Depends(verify_csrf_token),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MeResponse:
    """Switch the active organization for the current session and rotate CSRF token."""
    me, new_csrf_token = auth_service.switch_organization(
        db=db, session=session, organization_id=payload.organization_id
    )
    set_csrf_cookie(response=response, settings=settings, raw_csrf_token=new_csrf_token)
    return me


@router.post(
    "/change-password",
    response_model=MessageResponse,
    summary="Change password and revoke active sessions",
    description=(
        "Requires an authenticated session and `X-CSRF-Token` header. Verifies current password, "
        "updates the Argon2id hash, revokes all active sessions for the user, and clears cookies."
    ),
)
def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    session: UserSession = Depends(verify_csrf_token),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    """Update user password, revoke all active sessions, and clear cookies."""
    auth_service.change_password(db=db, session=session, payload=payload)
    clear_auth_cookies(response=response, settings=settings)
    return MessageResponse(
        message="Password updated. All active sessions have been revoked; please log in again."
    )


@router.post(
    "/accept-invitation",
    response_model=MeResponse,
    summary="Accept an organization invitation",
    description=(
        "Accepts a single-use invitation token. New users provide `full_name` and `password`; "
        "existing users must authenticate first (with `X-CSRF-Token`) using the matching email."
    ),
)
def accept_invitation(
    payload: AcceptInvitationRequest,
    response: Response,
    current_session: UserSession | None = Depends(verify_optional_session_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MeResponse:
    """Accept an organization invitation for a new or authenticated existing user."""
    me, raw_session_token, raw_csrf_token = invitation_service.accept_invitation(
        db=db,
        settings=settings,
        payload=payload,
        current_session=current_session,
    )
    if raw_session_token is not None:
        set_auth_cookies(
            response=response,
            settings=settings,
            raw_session_token=raw_session_token,
            raw_csrf_token=raw_csrf_token,
        )
    else:
        set_csrf_cookie(
            response=response,
            settings=settings,
            raw_csrf_token=raw_csrf_token,
        )
    return me
