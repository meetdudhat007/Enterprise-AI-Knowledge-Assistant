"""Organization invitation lifecycle and security tests."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_token, utcnow
from app.models.organization_invitation import OrganizationInvitation


def _setup_admin(client: TestClient, email: str, org_name: str) -> tuple[str, str]:
    settings = get_settings()
    reg = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "full_name": "Org Admin",
            "password": "admin-passphrase-12345",
            "organization_name": org_name,
        },
    )
    assert reg.status_code == 201
    org_id = reg.json()["active_organization"]["id"]
    csrf = client.cookies.get(settings.csrf_cookie_name)
    assert csrf is not None
    return org_id, csrf


def test_invitation_creation_hashing_listing_and_acceptance(
    client: TestClient, db_session: Session
) -> None:
    """Admin creates invite, hash is stored, new user accepts, and reuse is rejected."""
    _, admin_csrf = _setup_admin(client, "admin1@org1.example.com", "Org One")

    inv_resp = client.post(
        "/api/organizations/current/invitations",
        json={"email": "  NewUser@Org1.EXAMPLE.COM ", "role": "organization_admin"},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert inv_resp.status_code == 201
    inv_data = inv_resp.json()
    raw_token = inv_data["invitation_token"]
    assert inv_data["email"] == "newuser@org1.example.com"

    # Stored hash differs from raw token; listing never returns raw token or hash
    db_inv = db_session.scalars(
        select(OrganizationInvitation).where(OrganizationInvitation.id == inv_data["id"])
    ).one()
    assert db_inv.invitation_token_hash == hash_token(raw_token)
    assert db_inv.invitation_token_hash != raw_token

    list_resp = client.get("/api/organizations/current/invitations")
    assert list_resp.status_code == 200
    listed_item = list_resp.json()["items"][0]
    assert "invitation_token" not in listed_item
    assert "invitation_token_hash" not in listed_item

    # New user accepts invitation in separate client
    with TestClient(client.app) as invitee_client:
        accept_resp = invitee_client.post(
            "/api/auth/accept-invitation",
            json={
                "invitation_token": raw_token,
                "full_name": "New Admin",
                "password": "new-user-passphrase-123",
            },
        )
        assert accept_resp.status_code == 200
        assert accept_resp.json()["memberships"][0]["role"] == "organization_admin"

        # Reusing the same invitation token must fail
        reuse_resp = invitee_client.post(
            "/api/auth/accept-invitation",
            json={
                "invitation_token": raw_token,
                "full_name": "Reuse Attempt",
                "password": "new-user-passphrase-123",
            },
        )
        assert reuse_resp.status_code in (400, 403)


def test_expired_and_revoked_invitations_rejected_and_member_blocked(
    client: TestClient, db_session: Session
) -> None:
    """Expired/revoked invites cannot be accepted; non-admins cannot create/list/revoke."""
    settings = get_settings()
    _, admin_csrf = _setup_admin(client, "admin2@org2.example.com", "Org Two")

    # Create two invitations: one to expire, one to revoke
    inv_exp = client.post(
        "/api/organizations/current/invitations",
        json={"email": "expired@org2.example.com", "role": "member"},
        headers={"X-CSRF-Token": admin_csrf},
    ).json()
    inv_rev = client.post(
        "/api/organizations/current/invitations",
        json={"email": "revoked@org2.example.com", "role": "member"},
        headers={"X-CSRF-Token": admin_csrf},
    ).json()
    inv_member = client.post(
        "/api/organizations/current/invitations",
        json={"email": "member@org2.example.com", "role": "member"},
        headers={"X-CSRF-Token": admin_csrf},
    ).json()

    # Force expiration on first invite
    db_inv_exp = db_session.scalars(
        select(OrganizationInvitation).where(OrganizationInvitation.id == inv_exp["id"])
    ).one()
    db_inv_exp.expires_at = utcnow() - timedelta(minutes=5)
    db_session.commit()

    # Revoke second invite via API
    revoke_resp = client.delete(
        f"/api/organizations/current/invitations/{inv_rev['id']}",
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert revoke_resp.status_code == 200
    assert revoke_resp.json()["revoked_at"] is not None

    with TestClient(client.app) as anon:
        assert (
            anon.post(
                "/api/auth/accept-invitation",
                json={
                    "invitation_token": inv_exp["invitation_token"],
                    "full_name": "Expired User",
                    "password": "valid-passphrase-12345",
                },
            ).status_code
            == 400
        )
        assert (
            anon.post(
                "/api/auth/accept-invitation",
                json={
                    "invitation_token": inv_rev["invitation_token"],
                    "full_name": "Revoked User",
                    "password": "valid-passphrase-12345",
                },
            ).status_code
            == 400
        )

        # Accept valid member invite and check member cannot manage invitations
        acc_member = anon.post(
            "/api/auth/accept-invitation",
            json={
                "invitation_token": inv_member["invitation_token"],
                "full_name": "Regular Member",
                "password": "member-passphrase-12345",
            },
        )
        assert acc_member.status_code == 200
        member_csrf = anon.cookies.get(settings.csrf_cookie_name)
        assert member_csrf is not None

        assert (
            anon.post(
                "/api/organizations/current/invitations",
                json={"email": "other@org2.example.com", "role": "member"},
                headers={"X-CSRF-Token": member_csrf},
            ).status_code
            == 403
        )
        assert anon.get("/api/organizations/current/invitations").status_code == 403


def test_existing_user_invitation_requires_matching_auth_and_enables_org_switch(
    client: TestClient,
) -> None:
    """Existing user must authenticate with matching email to accept invite into second org."""
    settings = get_settings()

    # User A registers Org 1
    org1_id, org1_csrf = _setup_admin(client, "multi@example.com", "Org Alpha")

    with TestClient(client.app) as org2_admin, TestClient(client.app) as wrong_user:
        org2_id, org2_csrf = _setup_admin(org2_admin, "boss@beta.example.com", "Org Beta")
        _setup_admin(wrong_user, "intruder@evil.example.com", "Org Evil")
        wrong_csrf = wrong_user.cookies.get(settings.csrf_cookie_name)
        assert wrong_csrf is not None

        inv = org2_admin.post(
            "/api/organizations/current/invitations",
            json={"email": "multi@example.com", "role": "member"},
            headers={"X-CSRF-Token": org2_csrf},
        )
        assert inv.status_code == 201
        raw_token = inv.json()["invitation_token"]

        # Unauthenticated acceptance for existing user -> 401
        with TestClient(client.app) as anon:
            assert (
                anon.post(
                    "/api/auth/accept-invitation",
                    json={"invitation_token": raw_token},
                ).status_code
                == 401
            )

        # Authenticated as different email -> 403
        assert (
            wrong_user.post(
                "/api/auth/accept-invitation",
                json={"invitation_token": raw_token},
                headers={"X-CSRF-Token": wrong_csrf},
            ).status_code
            == 403
        )

        # Authenticated as matching email -> 200 and active org switches to Org Beta
        accept = client.post(
            "/api/auth/accept-invitation",
            json={"invitation_token": raw_token},
            headers={"X-CSRF-Token": org1_csrf},
        )
        assert accept.status_code == 200
        body = accept.json()
        assert body["active_organization"]["id"] == org2_id
        assert len(body["memberships"]) == 2

        # Duplicate invite to existing member fails with 409
        dup_inv = org2_admin.post(
            "/api/organizations/current/invitations",
            json={"email": "multi@example.com", "role": "member"},
            headers={"X-CSRF-Token": org2_csrf},
        )
        assert dup_inv.status_code == 409

        # User can switch back to Org Alpha using rotated CSRF cookie
        rotated_csrf = client.cookies.get(settings.csrf_cookie_name)
        assert rotated_csrf is not None
        switch_back = client.post(
            "/api/auth/switch-organization",
            json={"organization_id": org1_id},
            headers={"X-CSRF-Token": rotated_csrf},
        )
        assert switch_back.status_code == 200
        assert switch_back.json()["active_organization"]["id"] == org1_id
