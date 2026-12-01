"""Membership request and response schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, model_validator

from app.models.membership import MembershipRole


class MembershipSummary(BaseModel):
    """Summary of an authenticated user's membership in an organization."""

    membership_id: uuid.UUID
    organization_id: uuid.UUID
    organization_name: str
    role: MembershipRole
    is_active: bool
    created_at: datetime


class OrganizationMemberItem(BaseModel):
    """Safe organization member metadata for organization member listing."""

    membership_id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: str
    role: MembershipRole
    is_active: bool
    created_at: datetime


class PaginatedMembersResponse(BaseModel):
    """Paginated organization member list."""

    items: list[OrganizationMemberItem]
    total: int
    limit: int
    offset: int


class UpdateMembershipRequest(BaseModel):
    """Request payload for updating a member's role or active status."""

    role: MembershipRole | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_at_least_one_field(self) -> "UpdateMembershipRequest":
        """Require at least one field to update."""
        if self.role is None and self.is_active is None:
            raise ValueError("At least one of 'role' or 'is_active' must be provided.")
        return self
