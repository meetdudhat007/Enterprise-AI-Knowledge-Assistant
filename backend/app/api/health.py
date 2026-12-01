"""Health and connectivity check endpoints."""

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.config import get_settings
from app.database.connection import check_database_connection

router = APIRouter(prefix="/health", tags=["Health"])


class HealthResponse(BaseModel):
    """Response model for application health endpoint."""

    status: str
    application: str


class DatabaseHealthResponse(BaseModel):
    """Response model for database connectivity endpoint."""

    status: str
    database: str


@router.get("", response_model=HealthResponse, summary="Application health check")
def get_health() -> HealthResponse:
    """Return basic application availability status."""
    settings = get_settings()
    return HealthResponse(status="ok", application=settings.app_name)


@router.get(
    "/database",
    response_model=DatabaseHealthResponse,
    summary="Database connectivity check",
)
def get_database_health() -> DatabaseHealthResponse | JSONResponse:
    """Verify PostgreSQL connectivity using a lightweight SELECT 1 query."""
    if check_database_connection():
        return DatabaseHealthResponse(status="ok", database="connected")

    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"status": "error", "database": "disconnected"},
    )

