"""Authentication, session lifecycle, and organization-switching services."""

import logging
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.core.exceptions import (
    bad_request_error,
    conflict_error,
    forbidden_error,
    unauthorized_error,
)
from app.core.security import (
    generate_secure_token,
    hash_password,
    hash_token,
    normalize_email,
    utcnow,
    verify_password,
)
from app.models.membership import Membership, MembershipRole
from app.models.organization import Organization
from app.models.user import User
from app.models.user_session import UserSession
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    MeResponse,
    RegisterRequest,
)
from app.schemas.membership import MembershipSummary
from app.schemas.organization import OrganizationSummary
from app.schemas.user import UserSummary

logger = logging.getLogger(__name__)

# Pre-hashed dummy Argon2id value used to keep failed login timing consistent
_DUMMY_PASSWORD_HASH = hash_password("dummy-password-for-timing-mitigation")


def create_session_record(
    db: Session,
    settings: Settings,
    user: User,
    active_organization_id,
) -> tuple[UserSession, str, str]:
    """Create a new database-backed session and return (model, raw_session, raw_csrf)."""
    raw_session_token = generate_secure_token(32)
    raw_csrf_token = generate_secure_token(32)
    now = utcnow()

    session = UserSession(
        user_id=user.id,
        active_organization_id=active_organization_id,
        session_token_hash=hash_token(raw_session_token),
        csrf_token_hash=hash_token(raw_csrf_token),
        created_at=now,
        expires_at=now + timedelta(hours=settings.session_expire_hours),
        last_seen_at=now,
    )
    db.add(session)
    return session, raw_session_token, raw_csrf_token


def build_me_response(db: Session, session: UserSession) -> MeResponse:
    """Build safe user profile, memberships, and verified active organization."""
    stmt = (
        select(Membership)
        .options(joinedload(Membership.organization))
        .where(Membership.user_id == session.user_id)
        .order_by(Membership.created_at.asc())
    )
    memberships = list(db.scalars(stmt).all())

    membership_items = [
        MembershipSummary(
            membership_id=m.id,
            organization_id=m.organization_id,
            organization_name=m.organization.name,
            role=MembershipRole(m.role),
            is_active=m.is_active,
            created_at=m.created_at,
        )
        for m in memberships
    ]

    active_org_summary: OrganizationSummary | None = None
    if session.active_organization_id is not None:
        for m in memberships:
            if m.organization_id == session.active_organization_id and m.is_active:
                active_org_summary = OrganizationSummary.model_validate(m.organization)
                break

    return MeResponse(
        user=UserSummary.model_validate(session.user),
        active_organization=active_org_summary,
        memberships=membership_items,
    )


def register_organization_admin(
    db: Session,
    settings: Settings,
    payload: RegisterRequest,
) -> tuple[MeResponse, str, str]:
    """Atomically create an organization, admin user, membership, and session."""
    normalized_email = normalize_email(str(payload.email))
    existing = db.scalars(select(User).where(User.email == normalized_email)).first()
    if existing is not None:
        raise conflict_error("An account with this email already exists.")

    try:
        organization = Organization(name=payload.organization_name)
        db.add(organization)
        db.flush()

        user = User(
            email=normalized_email,
            full_name=payload.full_name,
            password_hash=hash_password(payload.password),
            is_active=True,
        )
        db.add(user)
        db.flush()

        membership = Membership(
            organization_id=organization.id,
            user_id=user.id,
            role=MembershipRole.ORGANIZATION_ADMIN.value,
            is_active=True,
        )
        db.add(membership)
        db.flush()

        session, raw_session_token, raw_csrf_token = create_session_record(
            db=db,
            settings=settings,
            user=user,
            active_organization_id=organization.id,
        )
        db.commit()
        db.refresh(session)
    except IntegrityError:
        db.rollback()
        raise conflict_error("An account with this email already exists.")
    except Exception:
        db.rollback()
        raise

    logger.info("Registered new organization %s and admin user %s", organization.id, user.id)
    return build_me_response(db, session), raw_session_token, raw_csrf_token


def login_user(
    db: Session,
    settings: Settings,
    payload: LoginRequest,
) -> tuple[MeResponse, str, str]:
    """Authenticate credentials and create a database-backed session."""
    normalized_email = normalize_email(str(payload.email))
    user = db.scalars(select(User).where(User.email == normalized_email)).first()

    if user is None:
        verify_password(payload.password, _DUMMY_PASSWORD_HASH)
        raise unauthorized_error("Invalid email or password.")

    if not verify_password(payload.password, user.password_hash):
        raise unauthorized_error("Invalid email or password.")

    if not user.is_active:
        raise unauthorized_error("Invalid email or password.")

    active_membership = db.scalars(
        select(Membership)
        .where(Membership.user_id == user.id, Membership.is_active.is_(True))
        .order_by(Membership.created_at.asc())
    ).first()

    active_org_id = active_membership.organization_id if active_membership else None
    session, raw_session_token, raw_csrf_token = create_session_record(
        db=db,
        settings=settings,
        user=user,
        active_organization_id=active_org_id,
    )
    db.commit()
    db.refresh(session)

    logger.info("Authenticated user %s with session %s", user.id, session.id)
    return build_me_response(db, session), raw_session_token, raw_csrf_token


def logout_session(db: Session, session: UserSession) -> None:
    """Revoke the current session."""
    session.revoked_at = utcnow()
    db.commit()
    logger.info("Revoked session %s for user %s", session.id, session.user_id)


def switch_organization(
    db: Session,
    session: UserSession,
    organization_id,
) -> tuple[MeResponse, str]:
    """Switch the session's active organization after verifying active membership."""
    membership = db.scalars(
        select(Membership).where(
            Membership.user_id == session.user_id,
            Membership.organization_id == organization_id,
            Membership.is_active.is_(True),
        )
    ).first()
    if membership is None:
        raise forbidden_error(
            "You do not have an active membership in the requested organization."
        )

    new_csrf_token = generate_secure_token(32)
    session.active_organization_id = membership.organization_id
    session.csrf_token_hash = hash_token(new_csrf_token)
    db.commit()
    db.refresh(session)

    logger.info(
        "Switched active organization for user %s to %s",
        session.user_id,
        membership.organization_id,
    )
    return build_me_response(db, session), new_csrf_token


def change_password(
    db: Session,
    session: UserSession,
    payload: ChangePasswordRequest,
) -> None:
    """Verify current password, store new Argon2id hash, and revoke all user sessions."""
    if not verify_password(payload.current_password, session.user.password_hash):
        raise bad_request_error("Current password is incorrect.")

    now = utcnow()
    session.user.password_hash = hash_password(payload.new_password)
    db.execute(
        update(UserSession)
        .where(UserSession.user_id == session.user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.commit()
    logger.info("Password updated and all active sessions revoked for user %s", session.user_id)
