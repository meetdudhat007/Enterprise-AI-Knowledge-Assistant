"""Database schema, constraints, and ORM relationship tests."""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import generate_secure_token, hash_password, hash_token, utcnow
from app.models.membership import Membership, MembershipRole
from app.models.organization import Organization
from app.models.organization_invitation import OrganizationInvitation
from app.models.user import User
from app.models.user_session import UserSession


def test_model_creation_and_relationships(db_session: Session) -> None:
    """Create all Phase 3 models and verify UUID PKs, UTC timestamps, and relationships."""
    org = Organization(name="Acme Corp")
    user = User(
        email="owner@acme.test",
        full_name="Alice Owner",
        password_hash=hash_password("acme-secure-passphrase"),
    )
    db_session.add_all([org, user])
    db_session.flush()

    membership = Membership(
        organization_id=org.id,
        user_id=user.id,
        role=MembershipRole.ORGANIZATION_ADMIN.value,
    )
    db_session.add(membership)
    db_session.flush()

    now = utcnow()
    session_record = UserSession(
        user_id=user.id,
        active_organization_id=org.id,
        session_token_hash=hash_token(generate_secure_token()),
        csrf_token_hash=hash_token(generate_secure_token()),
        expires_at=now + timedelta(hours=24),
    )
    invitation = OrganizationInvitation(
        organization_id=org.id,
        email="invitee@acme.test",
        role=MembershipRole.MEMBER.value,
        invitation_token_hash=hash_token(generate_secure_token()),
        created_by_membership_id=membership.id,
        expires_at=now + timedelta(hours=48),
    )
    db_session.add_all([session_record, invitation])
    db_session.commit()

    db_session.refresh(org)
    db_session.refresh(user)
    db_session.refresh(membership)

    assert isinstance(org.id, uuid.UUID)
    assert org.created_at.tzinfo is not None
    assert len(org.memberships) == 1
    assert len(org.invitations) == 1
    assert len(user.memberships) == 1
    assert len(user.sessions) == 1
    assert len(membership.created_invitations) == 1
    assert session_record.expires_at > session_record.created_at


def test_unique_email_and_membership_constraints(db_session: Session) -> None:
    """Enforce unique user email and unique (organization_id, user_id) membership."""
    org = Organization(name="Beta LLC")
    user1 = User(
        email="dup@beta.test",
        full_name="First User",
        password_hash=hash_password("beta-secure-passphrase"),
    )
    db_session.add_all([org, user1])
    db_session.commit()

    user_dup = User(
        email="dup@beta.test",
        full_name="Duplicate Email",
        password_hash=hash_password("beta-secure-passphrase"),
    )
    db_session.add(user_dup)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    m1 = Membership(
        organization_id=org.id,
        user_id=user1.id,
        role=MembershipRole.MEMBER.value,
    )
    db_session.add(m1)
    db_session.commit()

    m2 = Membership(
        organization_id=org.id,
        user_id=user1.id,
        role=MembershipRole.ORGANIZATION_ADMIN.value,
    )
    db_session.add(m2)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_invalid_role_foreign_key_and_invitation_hash_uniqueness(
    db_session: Session,
) -> None:
    """Enforce role check constraint, FK integrity, and invitation token hash uniqueness."""
    org = Organization(name="Gamma Inc")
    user = User(
        email="gamma@gamma.test",
        full_name="Gamma User",
        password_hash=hash_password("gamma-secure-passphrase"),
    )
    db_session.add_all([org, user])
    db_session.commit()

    bad_role = Membership(
        organization_id=org.id,
        user_id=user.id,
        role="superadmin",
    )
    db_session.add(bad_role)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    bad_fk = Membership(
        organization_id=uuid.uuid4(),
        user_id=user.id,
        role=MembershipRole.MEMBER.value,
    )
    db_session.add(bad_fk)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    valid_m = Membership(
        organization_id=org.id,
        user_id=user.id,
        role=MembershipRole.ORGANIZATION_ADMIN.value,
    )
    db_session.add(valid_m)
    db_session.flush()

    dup_hash = hash_token("fixed-test-invitation-token")
    inv1 = OrganizationInvitation(
        organization_id=org.id,
        email="a@gamma.test",
        role=MembershipRole.MEMBER.value,
        invitation_token_hash=dup_hash,
        created_by_membership_id=valid_m.id,
        expires_at=utcnow() + timedelta(hours=24),
    )
    inv2 = OrganizationInvitation(
        organization_id=org.id,
        email="b@gamma.test",
        role=MembershipRole.MEMBER.value,
        invitation_token_hash=dup_hash,
        created_by_membership_id=valid_m.id,
        expires_at=utcnow() + timedelta(hours=24),
    )
    db_session.add(inv1)
    db_session.commit()

    db_session.add(inv2)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
