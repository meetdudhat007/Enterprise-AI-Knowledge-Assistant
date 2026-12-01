"""Authentication request and response schemas."""

import uuid

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.security import validate_password_policy
from app.schemas.membership import MembershipSummary
from app.schemas.organization import OrganizationSummary
from app.schemas.user import UserSummary


def _strip_non_empty(value: str, field_label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_label} must not be empty.")
    return cleaned


class RegisterRequest(BaseModel):
    """Register the initial organization administrator and organization."""

    email: EmailStr
    full_name: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=12, max_length=128)
    organization_name: str = Field(min_length=1, max_length=255)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        return _strip_non_empty(value, "Full name")

    @field_validator("organization_name")
    @classmethod
    def validate_organization_name(cls, value: str) -> str:
        return _strip_non_empty(value, "Organization name")

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_password_policy(value)


class LoginRequest(BaseModel):
    """Authenticate an existing user with email and password."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class SwitchOrganizationRequest(BaseModel):
    """Switch the active organization on the current session."""

    organization_id: uuid.UUID


class ChangePasswordRequest(BaseModel):
    """Update the authenticated user's password."""

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        return validate_password_policy(value)


class AcceptInvitationRequest(BaseModel):
    """Accept an organization invitation token."""

    invitation_token: str = Field(min_length=1, max_length=512)
    full_name: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, max_length=128)

    @field_validator("invitation_token")
    @classmethod
    def validate_token(cls, value: str) -> str:
        return _strip_non_empty(value, "Invitation token")

    @field_validator("full_name")
    @classmethod
    def validate_optional_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _strip_non_empty(value, "Full name")

    @field_validator("password")
    @classmethod
    def validate_optional_password(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_password_policy(value)


class MeResponse(BaseModel):
    """Authenticated user profile, memberships, and active organization context."""

    user: UserSummary
    active_organization: OrganizationSummary | None
    memberships: list[MembershipSummary]


class MessageResponse(BaseModel):
    """Generic status message response."""

    message: str
