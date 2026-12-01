"""Organization invitation creation, listing, revocation, and acceptance services."""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import (
    bad_request_error,
    conflict_error,
    forbidden_error,
    not_found_error,
    unauthorized_error,
)
from app.core.security import (
    generate_secure_token,
    hash_password,
    hash_token,
    normalize_email,
    utcnow,
)
from app.models.membership import Membership, MembershipRole
from app.models.organization_invitation import OrganizationInvitation
from app.models.user import User
from app.models.user_session import UserSession
from app.schemas.auth import AcceptInvitationRequest, MeResponse
from app.schemas.invitation import (
    CreateInvitationRequest,
    CreateInvitationResponse,
    InvitationItem,
    InvitationListResponse,
)
from app.services.auth_service import build_me_response, create_session_record

logger = logging.getLogger(__name__)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def create_invitation(
    db: Session,
    settings: Settings,
    actor_membership: Membership,
    payload: CreateInvitationRequest,
) -> CreateInvitationResponse:
    """Create a single-use invitation and return the raw token once."""
    normalized_email = normalize_email(str(payload.email))

    existing_user = db.scalars(
        select(User).where(User.email == normalized_email)
    ).first()
    if existing_user is not None:
        existing_membership = db.scalars(
            select(Membership).where(
                Membership.organization_id == actor_membership.organization_id,
                Membership.user_id == existing_user.id,
            )
        ).first()
        if existing_membership is not None:
            raise conflict_error(
                "A user with this email already has a membership in this organization."
            )

    raw_token = generate_secure_token(32)
    now = utcnow()
    invitation = OrganizationInvitation(
        organization_id=actor_membership.organization_id,
        email=normalized_email,
        role=payload.role.value,
        invitation_token_hash=hash_token(raw_token),
        created_by_membership_id=actor_membership.id,
        expires_at=now + timedelta(hours=settings.invitation_expire_hours),
        created_at=now,
    )
    db.add(invitation)
    db.commit()
    db.refresh(invitation)

    logger.info(
        "Created invitation %s for organization %s (role=%s)",
        invitation.id,
        actor_membership.organization_id,
        invitation.role,
    )
    return CreateInvitationResponse(
        id=invitation.id,
        organization_id=invitation.organization_id,
        email=invitation.email,
        role=MembershipRole(invitation.role),
        expires_at=invitation.expires_at,
        created_at=invitation.created_at,
        invitation_token=raw_token,
    )


def list_invitations(
    db: Session,
    organization_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
) -> InvitationListResponse:
    """Return invitations scoped strictly to organization_id without token hashes."""
    total = db.scalar(
        select(func.count(OrganizationInvitation.id)).where(
            OrganizationInvitation.organization_id == organization_id
        )
    ) or 0

    stmt = (
        select(OrganizationInvitation)
        .where(OrganizationInvitation.organization_id == organization_id)
        .order_by(OrganizationInvitation.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = list(db.scalars(stmt).all())
    return InvitationListResponse(
        items=[InvitationItem.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def revoke_invitation(
    db: Session,
    organization_id: uuid.UUID,
    invitation_id: uuid.UUID,
) -> InvitationItem:
    """Revoke a pending invitation belonging to organization_id."""
    invitation = db.scalars(
        select(OrganizationInvitation)
        .where(
            OrganizationInvitation.id == invitation_id,
            OrganizationInvitation.organization_id == organization_id,
        )
        .with_for_update()
    ).first()
    if invitation is None:
        raise not_found_error("Invitation not found in the active organization.")
    if invitation.accepted_at is not None:
        raise bad_request_error("Accepted invitations cannot be revoked.")
    if invitation.revoked_at is not None:
        raise bad_request_error("Invitation has already been revoked.")

    invitation.revoked_at = utcnow()
    db.commit()
    db.refresh(invitation)

    logger.info(
        "Revoked invitation %s in organization %s",
        invitation.id,
        organization_id,
    )
    return InvitationItem.model_validate(invitation)


def accept_invitation(
    db: Session,
    settings: Settings,
    payload: AcceptInvitationRequest,
    current_session: UserSession | None,
) -> tuple[MeResponse, str | None, str]:
    """Validate and accept an organization invitation transactionally."""
    token_digest = hash_token(payload.invitation_token)
    now = utcnow()

    invitation = db.scalars(
        select(OrganizationInvitation)
        .where(OrganizationInvitation.invitation_token_hash == token_digest)
        .with_for_update()
    ).first()

    if invitation is None:
        raise bad_request_error("Invalid invitation token.")
    if invitation.revoked_at is not None:
        raise bad_request_error("Invitation has been revoked.")
    if invitation.accepted_at is not None:
        raise bad_request_error("Invitation has already been accepted.")
    if _ensure_utc(invitation.expires_at) <= now:
        raise bad_request_error("Invitation has expired.")

    try:
        user = db.scalars(select(User).where(User.email == invitation.email)).first()

        if user is not None:
            if current_session is None:
                raise unauthorized_error(
                    "An account with this email already exists. Please log in before accepting the invitation."
                )
            if current_session.user.email != invitation.email:
                raise forbidden_error(
                    "Invitation email does not match the authenticated account."
                )
            if not user.is_active:
                raise forbidden_error("Account is inactive.")
        else:
            if current_session is not None:
                raise forbidden_error(
                    "Invitation email does not match the authenticated account."
                )
            if not payload.full_name or not payload.password:
                raise bad_request_error(
                    "Full name and password are required to accept this invitation."
                )
            user = User(
                email=invitation.email,
                full_name=payload.full_name,
                password_hash=hash_password(payload.password),
                is_active=True,
            )
            db.add(user)
            db.flush()

        existing_membership = db.scalars(
            select(Membership).where(
                Membership.organization_id == invitation.organization_id,
                Membership.user_id == user.id,
            )
        ).first()
        if existing_membership is not None:
            raise conflict_error(
                "User is already a member of this organization."
            )

        membership = Membership(
            organization_id=invitation.organization_id,
            user_id=user.id,
            role=invitation.role,
            is_active=True,
        )
        db.add(membership)
        invitation.accepted_at = now
        db.flush()

        raw_session_token: str | None = None
        if current_session is not None:
            raw_csrf_token = generate_secure_token(32)
            current_session.active_organization_id = invitation.organization_id
            current_session.csrf_token_hash = hash_token(raw_csrf_token)
            session = current_session
        else:
            session, raw_session_token, raw_csrf_token = create_session_record(
                db=db,
                settings=settings,
                user=user,
                active_organization_id=invitation.organization_id,
            )

        db.commit()
        db.refresh(session)
    except IntegrityError:
        db.rollback()
        raise conflict_error("Invitation could not be accepted due to a conflicting record.")
    except Exception:
        db.rollback()
        raise

    logger.info(
        "Accepted invitation %s for user %s in organization %s",
        invitation.id,
        user.id,
        invitation.organization_id,
    )
    return build_me_response(db, session), raw_session_token, raw_csrf_token
