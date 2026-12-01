"""OrganizationInvitation ORM model."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import utcnow
from app.database.connection import Base

if TYPE_CHECKING:
    from app.models.membership import Membership
    from app.models.organization import Organization


class OrganizationInvitation(Base):
    """Represents a single-use, expiring invitation to join an organization."""

    __tablename__ = "organization_invitations"
    __table_args__ = (
        CheckConstraint(
            "role IN ('organization_admin', 'member')",
            name="ck_org_invitations_valid_role",
        ),
        CheckConstraint(
            "email = lower(email)",
            name="ck_org_invitations_email_lowercase",
        ),
        Index("ix_org_invitations_organization_id", "organization_id"),
        Index("ix_org_invitations_email", "email"),
        Index("ix_org_invitations_expires_at", "expires_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    invitation_token_hash: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True
    )
    created_by_membership_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("memberships.id", ondelete="RESTRICT"),
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    organization: Mapped["Organization"] = relationship(
        back_populates="invitations"
    )
    created_by_membership: Mapped["Membership"] = relationship(
        back_populates="created_invitations"
    )
