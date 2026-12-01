"""API tests for registration, login, logout, session expiry/revocation, and password change."""

from datetime import timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_token, utcnow
from app.models.organization import Organization
from app.models.user import User
from app.models.user_session import UserSession


def _register_user(
    client: TestClient,
    email: str = "Admin@Acme.example.com",
    full_name: str = "Alice Admin",
    password: str = "secure-passphrase-123",
    org_name: str = "Acme Corp",
):
    return client.post(
        "/api/auth/register",
        json={
            "email": email,
            "full_name": full_name,
            "password": password,
            "organization_name": org_name,
        },
    )


def test_registration_success_and_atomic_creation(
    client: TestClient, db_session: Session
) -> None:
    """Register creates org, admin membership, session cookies, and hides secrets."""
    settings = get_settings()
    response = _register_user(client)

    assert response.status_code == 201
    data = response.json()
    assert data["user"]["email"] == "admin@acme.example.com"
    assert data["user"]["full_name"] == "Alice Admin"
    assert "password_hash" not in data["user"]
    assert data["active_organization"]["name"] == "Acme Corp"
    assert len(data["memberships"]) == 1
    assert data["memberships"][0]["role"] == "organization_admin"
    assert settings.session_cookie_name in response.cookies
    assert settings.csrf_cookie_name in response.cookies
    assert "session_token" not in str(data)

    # DB stores Argon2id hash, never plaintext
    stored_user = db_session.scalars(
        select(User).where(User.email == "admin@acme.example.com")
    ).one()
    assert stored_user.password_hash.startswith("$argon2id$")
    assert stored_user.password_hash != "secure-passphrase-123"


def test_registration_validation_and_duplicate_email(client: TestClient) -> None:
    """Reject duplicate emails (case-insensitive), invalid emails, weak passwords, and blanks."""
    first = _register_user(client, email="dup@example.com")
    assert first.status_code == 201

    dup = _register_user(client, email="  DUP@Example.COM ", org_name="Other Org")
    assert dup.status_code == 409

    bad_email = _register_user(client, email="not-an-email")
    assert bad_email.status_code == 422

    weak_pw = _register_user(client, email="weak@example.com", password="short")
    assert weak_pw.status_code == 422

    blank_org = _register_user(client, email="blank@example.com", org_name="   ")
    assert blank_org.status_code == 422


def test_registration_rolls_back_on_internal_failure(
    client: TestClient, db_session: Session
) -> None:
    """If any step in registration fails, organization and user creation roll back."""
    with patch(
        "app.services.auth_service.create_session_record",
        side_effect=RuntimeError("Simulated session creation failure"),
    ):
        try:
            client.post(
                "/api/auth/register",
                json={
                    "email": "rollback@example.com",
                    "full_name": "Rollback User",
                    "password": "secure-passphrase-123",
                    "organization_name": "Rollback Org",
                },
            )
        except RuntimeError:
            pass

    org_count = db_session.scalar(select(func.count(Organization.id)))
    user_count = db_session.scalar(select(func.count(User.id)))
    assert org_count == 0
    assert user_count == 0


def test_login_failures_are_generic_and_reject_inactive_user(
    client: TestClient, db_session: Session
) -> None:
    """Unknown email, wrong password, and inactive accounts return identical 401 message."""
    _register_user(client, email="user@example.com", password="valid-passphrase-123")
    client.cookies.clear()

    unknown = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "valid-passphrase-123"},
    )
    wrong_pw = client.post(
        "/api/auth/login",
        json={"email": "user@example.com", "password": "wrong-passphrase-123"},
    )

    assert unknown.status_code == 401
    assert wrong_pw.status_code == 401
    assert unknown.json()["detail"] == wrong_pw.json()["detail"]

    user = db_session.scalars(select(User).where(User.email == "user@example.com")).one()
    user.is_active = False
    db_session.commit()

    inactive_login = client.post(
        "/api/auth/login",
        json={"email": "user@example.com", "password": "valid-passphrase-123"},
    )
    assert inactive_login.status_code == 401
    assert inactive_login.json()["detail"] == unknown.json()["detail"]


def test_session_expiry_revocation_and_logout(
    client: TestClient, db_session: Session
) -> None:
    """Missing cookie, expired session, revoked session, and post-logout access fail with 401."""
    settings = get_settings()
    assert client.get("/api/auth/me").status_code == 401

    _register_user(client, email="sess@example.com")
    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 200

    raw_session = client.cookies.get(settings.session_cookie_name)
    raw_csrf = client.cookies.get(settings.csrf_cookie_name)
    assert raw_session is not None
    assert raw_csrf is not None

    # Expire session in DB -> rejected
    session_row = db_session.scalars(
        select(UserSession).where(
            UserSession.session_token_hash == hash_token(raw_session)
        )
    ).one()
    original_expiry = session_row.expires_at
    session_row.expires_at = utcnow() - timedelta(minutes=1)
    db_session.commit()

    assert client.get("/api/auth/me").status_code == 401

    # Restore expiry, test logout revocation
    session_row.expires_at = original_expiry
    db_session.commit()

    logout_resp = client.post(
        "/api/auth/logout",
        headers={"X-CSRF-Token": raw_csrf},
    )
    assert logout_resp.status_code == 200

    db_session.refresh(session_row)
    assert session_row.revoked_at is not None

    # Replaying old raw session cookie after logout must fail
    client.cookies.set(settings.session_cookie_name, raw_session)
    assert client.get("/api/auth/me").status_code == 401


def test_change_password_invalidates_all_sessions(
    client: TestClient, db_session: Session
) -> None:
    """Changing password requires current password and revokes all active user sessions."""
    settings = get_settings()
    _register_user(client, email="pwchange@example.com", password="old-passphrase-12345")
    session1_token = client.cookies.get(settings.session_cookie_name)
    session1_csrf = client.cookies.get(settings.csrf_cookie_name)
    assert session1_token and session1_csrf

    # Open a second session via a separate TestClient
    with TestClient(client.app) as client2:
        login2 = client2.post(
            "/api/auth/login",
            json={"email": "pwchange@example.com", "password": "old-passphrase-12345"},
        )
        assert login2.status_code == 200
        assert client2.get("/api/auth/me").status_code == 200

        # Wrong current password rejected
        bad_change = client.post(
            "/api/auth/change-password",
            json={
                "current_password": "incorrect-current-password",
                "new_password": "new-passphrase-67890",
            },
            headers={"X-CSRF-Token": session1_csrf},
        )
        assert bad_change.status_code == 400

        # Valid password change succeeds and revokes all sessions
        good_change = client.post(
            "/api/auth/change-password",
            json={
                "current_password": "old-passphrase-12345",
                "new_password": "new-passphrase-67890",
            },
            headers={"X-CSRF-Token": session1_csrf},
        )
        assert good_change.status_code == 200

        # Both session 1 and session 2 must now be rejected
        assert client.get("/api/auth/me").status_code == 401
        client.cookies.set(settings.session_cookie_name, session1_token)
        assert client.get("/api/auth/me").status_code == 401
        assert client2.get("/api/auth/me").status_code == 401

        # Old password no longer works; new password works
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "pwchange@example.com", "password": "old-passphrase-12345"},
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "pwchange@example.com", "password": "new-passphrase-67890"},
            ).status_code
            == 200
        )
