"""Tests for health and database connectivity endpoints."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint_returns_ok() -> None:
    """GET /api/health returns application status and name."""
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "application": "Enterprise AI Knowledge Assistant",
    }


def test_database_health_endpoint_when_connected() -> None:
    """GET /api/health/database returns 200 when database is reachable."""
    with patch("app.api.health.check_database_connection", return_value=True):
        response = client.get("/api/health/database")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "database": "connected",
    }


def test_database_health_endpoint_when_disconnected() -> None:
    """GET /api/health/database returns 503 without leaking credentials on failure."""
    with patch("app.api.health.check_database_connection", return_value=False):
        response = client.get("/api/health/database")

    assert response.status_code == 503
    payload = response.json()
    assert payload == {
        "status": "error",
        "database": "disconnected",
    }
    assert "postgresql" not in str(payload).lower()
    assert "password" not in str(payload).lower()

