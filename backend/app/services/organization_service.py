"""Organization and membership management services."""

import logging
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import bad_request_error, not_found_error
from app.models.membership import Membership, MembershipRole
from app.schemas.membership import (
    OrganizationMemberItem,
    PaginatedMembersResponse,
    UpdateMembershipRequest,
)
from app.schemas.organization import OrganizationSummary

logger = logging.getLogger(__name__)


def get_current_organization(membership: Membership) -> OrganizationSummary:
    """Return metadata for the active organization."""
    return OrganizationSummary.model_validate(membership.organization)


def list_organization_members(
    db: Session,
    organization_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
) -> PaginatedMembersResponse:
    """Return paginated memberships scoped strictly to organization_id."""
    total = db.scalar(
        select(func.count(Membership.id)).where(
            Membership.organization_id == organization_id
        )
    ) or 0

    stmt = (
        select(Membership)
        .options(joinedload(Membership.user))
        .where(Membership.organization_id == organization_id)
        .order_by(Membership.created_at.asc())
        .limit(limit)
        .offset(offset)
    )
    rows = list(db.scalars(stmt).all())

    items = [
        OrganizationMemberItem(
            membership_id=m.id,
            user_id=m.user_id,
            full_name=m.user.full_name,
            email=m.user.email,
            role=MembershipRole(m.role),
            is_active=m.is_active,
            created_at=m.created_at,
        )
        for m in rows
    ]
    return PaginatedMembersResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


def update_membership(
    db: Session,
    organization_id: uuid.UUID,
    target_membership_id: uuid.UUID,
    payload: UpdateMembershipRequest,
) -> OrganizationMemberItem:
    """Update a membership's role or active status while protecting the last admin."""
    stmt = (
        select(Membership)
        .where(
            Membership.id == target_membership_id,
            Membership.organization_id == organization_id,
        )
        .with_for_update()
    )
    target = db.scalars(stmt).first()
    if target is None:
        raise not_found_error("Membership not found in the active organization.")

    new_role = payload.role.value if payload.role is not None else target.role
    new_is_active = (
        payload.is_active if payload.is_active is not None else target.is_active
    )

    was_active_admin = (
        target.role == MembershipRole.ORGANIZATION_ADMIN.value and target.is_active
    )
    will_remain_active_admin = (
        new_role == MembershipRole.ORGANIZATION_ADMIN.value and new_is_active
    )

    if was_active_admin and not will_remain_active_admin:
        # Lock other active admins in this org to avoid concurrent removal races
        other_admins = list(
            db.scalars(
                select(Membership)
                .where(
                    Membership.organization_id == organization_id,
                    Membership.role == MembershipRole.ORGANIZATION_ADMIN.value,
                    Membership.is_active.is_(True),
                    Membership.id != target.id,
                )
                .with_for_update()
            ).all()
        )
        if not other_admins:
            raise bad_request_error(
                "Cannot demote or deactivate the last active organization administrator."
            )

    target.role = new_role
    target.is_active = new_is_active
    db.commit()
    db.refresh(target)

    logger.info(
        "Updated membership %s in organization %s (role=%s, is_active=%s)",
        target.id,
        organization_id,
        target.role,
        target.is_active,
    )
    return OrganizationMemberItem(
        membership_id=target.id,
        user_id=target.user_id,
        full_name=target.user.full_name,
        email=target.user.email,
        role=MembershipRole(target.role),
        is_active=target.is_active,
        created_at=target.created_at,
    )
