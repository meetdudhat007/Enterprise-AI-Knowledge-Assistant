"""Active organization, membership management, and invitation endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.connection import get_db
from app.dependencies.auth import verify_csrf_token
from app.dependencies.permissions import (
    get_current_membership,
    require_organization_admin,
)
from app.models.membership import Membership
from app.models.user_session import UserSession
from app.schemas.invitation import (
    CreateInvitationRequest,
    CreateInvitationResponse,
    InvitationItem,
    InvitationListResponse,
)
from app.schemas.membership import (
    OrganizationMemberItem,
    PaginatedMembersResponse,
    UpdateMembershipRequest,
)
from app.schemas.organization import OrganizationSummary
from app.services import invitation_service, organization_service

router = APIRouter(prefix="/organizations", tags=["Organizations"])


@router.get(
    "/current",
    response_model=OrganizationSummary,
    summary="Get active organization details",
    description="Returns metadata for the authenticated session's verified active organization.",
)
def get_current_organization(
    membership: Membership = Depends(get_current_membership),
) -> OrganizationSummary:
    """Return active organization details for an authorized member."""
    return organization_service.get_current_organization(membership)


@router.get(
    "/current/members",
    response_model=PaginatedMembersResponse,
    summary="List members of the active organization",
    description="Returns bounded, paginated member metadata scoped to the active organization.",
)
def list_current_organization_members(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
) -> PaginatedMembersResponse:
    """List memberships belonging to the active organization."""
    return organization_service.list_organization_members(
        db=db,
        organization_id=membership.organization_id,
        limit=limit,
        offset=offset,
    )


@router.patch(
    "/current/members/{membership_id}",
    response_model=OrganizationMemberItem,
    summary="Update member role or active status",
    description=(
        "Administrator-only (requires `X-CSRF-Token`). Updates role or active status within the "
        "active organization while preventing removal of the last active administrator."
    ),
)
def update_current_organization_member(
    membership_id: uuid.UUID,
    payload: UpdateMembershipRequest,
    _csrf_session: UserSession = Depends(verify_csrf_token),
    admin_membership: Membership = Depends(require_organization_admin),
    db: Session = Depends(get_db),
) -> OrganizationMemberItem:
    """Update a membership's role or active state in the active organization."""
    return organization_service.update_membership(
        db=db,
        organization_id=admin_membership.organization_id,
        target_membership_id=membership_id,
        payload=payload,
    )


@router.post(
    "/current/invitations",
    response_model=CreateInvitationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an organization invitation",
    description=(
        "Administrator-only (requires `X-CSRF-Token`). Generates a single-use, expiring "
        "invitation token returned once in the response."
    ),
)
def create_organization_invitation(
    payload: CreateInvitationRequest,
    _csrf_session: UserSession = Depends(verify_csrf_token),
    admin_membership: Membership = Depends(require_organization_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CreateInvitationResponse:
    """Create an invitation for the active organization and return raw token once."""
    return invitation_service.create_invitation(
        db=db,
        settings=settings,
        actor_membership=admin_membership,
        payload=payload,
    )


@router.get(
    "/current/invitations",
    response_model=InvitationListResponse,
    summary="List active organization invitations",
    description="Administrator-only. Lists invitations for the active organization without token hashes.",
)
def list_organization_invitations(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    admin_membership: Membership = Depends(require_organization_admin),
    db: Session = Depends(get_db),
) -> InvitationListResponse:
    """List invitations belonging to the active organization."""
    return invitation_service.list_invitations(
        db=db,
        organization_id=admin_membership.organization_id,
        limit=limit,
        offset=offset,
    )


@router.delete(
    "/current/invitations/{invitation_id}",
    response_model=InvitationItem,
    summary="Revoke a pending organization invitation",
    description="Administrator-only (requires `X-CSRF-Token`). Marks a pending invitation as revoked.",
)
def revoke_organization_invitation(
    invitation_id: uuid.UUID,
    _csrf_session: UserSession = Depends(verify_csrf_token),
    admin_membership: Membership = Depends(require_organization_admin),
    db: Session = Depends(get_db),
) -> InvitationItem:
    """Revoke a pending invitation within the active organization."""
    return invitation_service.revoke_invitation(
        db=db,
        organization_id=admin_membership.organization_id,
        invitation_id=invitation_id,
    )
