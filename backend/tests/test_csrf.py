"""CSRF protection tests for cookie-authenticated endpoints."""

from fastapi.testclient import TestClient

from app.core.config import get_settings


def test_csrf_protection_rules(client: TestClient) -> None:
    """State-changing routes require matching CSRF cookie and X-CSRF-Token header."""
    settings = get_settings()
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "csrf@example.com",
            "full_name": "CSRF Tester",
            "password": "csrf-passphrase-12345",
            "organization_name": "CSRF Org",
        },
    )
    assert reg.status_code == 201
    csrf_cookie = client.cookies.get(settings.csrf_cookie_name)
    assert csrf_cookie is not None

    # Safe GET works without X-CSRF-Token
    assert client.get("/api/auth/me").status_code == 200
    assert client.get("/api/organizations/current").status_code == 200

    # Missing X-CSRF-Token header rejected
    missing = client.post(
        "/api/organizations/current/invitations",
        json={"email": "invitee@example.com", "role": "member"},
    )
    assert missing.status_code == 403

    # Incorrect X-CSRF-Token header rejected
    wrong = client.post(
        "/api/organizations/current/invitations",
        json={"email": "invitee@example.com", "role": "member"},
        headers={"X-CSRF-Token": "wrong-csrf-token"},
    )
    assert wrong.status_code == 403

    # Cookie and header mismatch rejected even if cookie is swapped
    client.cookies.set(settings.csrf_cookie_name, "tampered-cookie-value")
    mismatch = client.post(
        "/api/organizations/current/invitations",
        json={"email": "invitee@example.com", "role": "member"},
        headers={"X-CSRF-Token": "tampered-cookie-value"},
    )
    assert mismatch.status_code == 403

    # Restore valid CSRF cookie and pass matching X-CSRF-Token -> accepted
    client.cookies.set(settings.csrf_cookie_name, csrf_cookie)
    valid = client.post(
        "/api/organizations/current/invitations",
        json={"email": "invitee@example.com", "role": "member"},
        headers={"X-CSRF-Token": csrf_cookie},
    )
    assert valid.status_code == 201
