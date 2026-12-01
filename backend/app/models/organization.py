"""Organization ORM model."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import utcnow
from app.database.connection import Base

if TYPE_CHECKING:
    from app.models.membership import Membership
    from app.models.organization_invitation import OrganizationInvitation


class Organization(Base):
    """Represents an isolated tenant workspace/organization."""

    __tablename__ = "organizations"
    __table_args__ = (
        CheckConstraint(
            "length(btrim(name)) > 0",
            name="ck_organizations_name_not_empty",
        ),
        Index("ix_organizations_name", "name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    memberships: Mapped[list["Membership"]] = relationship(
        back_populates="organization",
        cascade="save-update, merge",
        passive_deletes=True,
    )
    invitations: Mapped[list["OrganizationInvitation"]] = relationship(
        back_populates="organization",
        cascade="save-update, merge",
        passive_deletes=True,
    )
