"""Organization membership and RBAC dependencies."""

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import forbidden_error
from app.database.connection import get_db
from app.dependencies.auth import get_current_session
from app.models.membership import Membership, MembershipRole
from app.models.user_session import UserSession


def get_current_membership(
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> Membership:
    """Verify the current user holds an active membership in the session's active org."""
    if session.active_organization_id is None:
        raise forbidden_error("No active organization selected for this session.")

    stmt = (
        select(Membership)
        .options(joinedload(Membership.organization), joinedload(Membership.user))
        .where(
            Membership.user_id == session.user_id,
            Membership.organization_id == session.active_organization_id,
            Membership.is_active.is_(True),
        )
    )
    membership = db.scalars(stmt).first()
    if membership is None:
        raise forbidden_error(
            "You do not have an active membership in the active organization."
        )
    return membership


def require_organization_admin(
    membership: Membership = Depends(get_current_membership),
) -> Membership:
    """Require the current active membership to hold organization_admin privileges."""
    if membership.role != MembershipRole.ORGANIZATION_ADMIN.value:
        raise forbidden_error("Organization administrator privileges are required.")
    return membership
