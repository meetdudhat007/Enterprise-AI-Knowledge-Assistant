"""Multi-tenant isolation, RBAC, and last-admin protection tests."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.membership import Membership
from app.models.user import User


def _create_org_with_admin_and_member(
    app,
    prefix: str,
):
    """Register Admin and invite+accept Member in a dedicated organization."""
    settings = get_settings()
    admin_client = TestClient(app)
    reg = admin_client.post(
        "/api/auth/register",
        json={
            "email": f"admin-{prefix}@example.com",
            "full_name": f"Admin {prefix}",
            "password": f"admin-passphrase-{prefix}-123",
            "organization_name": f"Organization {prefix}",
        },
    )
    assert reg.status_code == 201
    org_id = reg.json()["active_organization"]["id"]
    admin_membership_id = reg.json()["memberships"][0]["membership_id"]
    admin_csrf = admin_client.cookies.get(settings.csrf_cookie_name)

    inv = admin_client.post(
        "/api/organizations/current/invitations",
        json={"email": f"member-{prefix}@example.com", "role": "member"},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert inv.status_code == 201
    raw_token = inv.json()["invitation_token"]

    member_client = TestClient(app)
    acc = member_client.post(
        "/api/auth/accept-invitation",
        json={
            "invitation_token": raw_token,
            "full_name": f"Member {prefix}",
            "password": f"member-passphrase-{prefix}-123",
        },
    )
    assert acc.status_code == 200
    member_membership_id = acc.json()["memberships"][0]["membership_id"]
    member_csrf = member_client.cookies.get(settings.csrf_cookie_name)

    return {
        "org_id": org_id,
        "admin_client": admin_client,
        "admin_membership_id": admin_membership_id,
        "admin_csrf": admin_csrf,
        "member_client": member_client,
        "member_membership_id": member_membership_id,
        "member_csrf": member_csrf,
    }


def test_cross_organization_isolation_and_rbac(
    client: TestClient, db_session: Session
) -> None:
    """Enforce tenant isolation, member restrictions, and last-admin protection."""
    settings = get_settings()
    org_a = _create_org_with_admin_and_member(client.app, "a")
    org_b = _create_org_with_admin_and_member(client.app, "b")

    try:
        # Member A can read active org & member list, but cannot manage memberships
        assert org_a["member_client"].get("/api/organizations/current").status_code == 200
        members_resp = org_a["member_client"].get("/api/organizations/current/members")
        assert members_resp.status_code == 200
        assert members_resp.json()["total"] == 2

        # Member A cannot promote themselves
        self_promote = org_a["member_client"].patch(
            f"/api/organizations/current/members/{org_a['member_membership_id']}",
            json={"role": "organization_admin"},
            headers={"X-CSRF-Token": org_a["member_csrf"]},
        )
        assert self_promote.status_code == 403

        # Admin A cannot manage Organization B membership (IDOR returns 404)
        cross_org_patch = org_a["admin_client"].patch(
            f"/api/organizations/current/members/{org_b['member_membership_id']}",
            json={"is_active": False},
            headers={"X-CSRF-Token": org_a["admin_csrf"]},
        )
        assert cross_org_patch.status_code == 404

        # Member A cannot switch to Organization B
        bad_switch = org_a["member_client"].post(
            "/api/auth/switch-organization",
            json={"organization_id": org_b["org_id"]},
            headers={"X-CSRF-Token": org_a["member_csrf"]},
        )
        assert bad_switch.status_code == 403

        # Last active admin in Org A cannot demote or deactivate themselves
        demote_last = org_a["admin_client"].patch(
            f"/api/organizations/current/members/{org_a['admin_membership_id']}",
            json={"role": "member"},
            headers={"X-CSRF-Token": org_a["admin_csrf"]},
        )
        assert demote_last.status_code == 400

        deactivate_last = org_a["admin_client"].patch(
            f"/api/organizations/current/members/{org_a['admin_membership_id']}",
            json={"is_active": False},
            headers={"X-CSRF-Token": org_a["admin_csrf"]},
        )
        assert deactivate_last.status_code == 400

        # Admin A promotes Member A to admin -> now Admin A can step down
        promote_member = org_a["admin_client"].patch(
            f"/api/organizations/current/members/{org_a['member_membership_id']}",
            json={"role": "organization_admin"},
            headers={"X-CSRF-Token": org_a["admin_csrf"]},
        )
        assert promote_member.status_code == 200
        assert promote_member.json()["role"] == "organization_admin"

        demote_first_admin = org_a["admin_client"].patch(
            f"/api/organizations/current/members/{org_a['admin_membership_id']}",
            json={"role": "member"},
            headers={"X-CSRF-Token": org_a["admin_csrf"]},
        )
        assert demote_first_admin.status_code == 200
        assert demote_first_admin.json()["role"] == "member"

        # Now Member A (now admin) deactivates Admin A's membership -> Admin A loses org access
        member_a_csrf = org_a["member_client"].cookies.get(settings.csrf_cookie_name)
        assert member_a_csrf is not None
        deactivate_user = org_a["member_client"].patch(
            f"/api/organizations/current/members/{org_a['admin_membership_id']}",
            json={"is_active": False},
            headers={"X-CSRF-Token": member_a_csrf},
        )
        assert deactivate_user.status_code == 200
        assert deactivate_user.json()["is_active"] is False

        # Deactivated membership cannot access Org A, and user account remains active
        assert org_a["admin_client"].get("/api/organizations/current").status_code == 403
        admin_user = db_session.scalars(
            select(User).where(User.email == "admin-a@example.com")
        ).one()
        assert admin_user.is_active is True

        # Cannot switch to an inactive membership
        inactive_switch = org_a["admin_client"].post(
            "/api/auth/switch-organization",
            json={"organization_id": org_a["org_id"]},
            headers={"X-CSRF-Token": org_a["admin_csrf"]},
        )
        assert inactive_switch.status_code == 403

        # Verify Org B membership is unaffected
        org_b_member_row = db_session.scalars(
            select(Membership).where(Membership.id == org_b["member_membership_id"])
        ).one()
        assert org_b_member_row.is_active is True
    finally:
        org_a["admin_client"].close()
        org_a["member_client"].close()
        org_b["admin_client"].close()
        org_b["member_client"].close()
