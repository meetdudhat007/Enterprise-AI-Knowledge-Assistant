"""Organization invitation request and response schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr

from app.models.membership import MembershipRole


class CreateInvitationRequest(BaseModel):
    """Request payload to invite a user to the active organization."""

    email: EmailStr
    role: MembershipRole = MembershipRole.MEMBER


class CreateInvitationResponse(BaseModel):
    """Response returned once upon invitation creation, including raw token."""

    id: uuid.UUID
    organization_id: uuid.UUID
    email: str
    role: MembershipRole
    expires_at: datetime
    created_at: datetime
    invitation_token: str


class InvitationItem(BaseModel):
    """Safe invitation metadata (never exposes stored token hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    email: str
    role: MembershipRole
    expires_at: datetime
    accepted_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class InvitationListResponse(BaseModel):
    """Paginated list of organization invitations."""

    items: list[InvitationItem]
    total: int
    limit: int
    offset: int
