"""Pydantic schemas for document metadata, upload responses, and processing status."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.document import DocumentStatus


class DocumentResponse(BaseModel):
    """Safe document metadata returned only to the authorized owner."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    owner_id: uuid.UUID
    original_filename: str
    file_extension: str
    mime_type: str
    file_size_bytes: int
    file_hash: str
    processing_status: DocumentStatus
    processing_error_code: str | None
    processing_error_message: str | None
    page_count: int | None
    chunk_count: int
    embedding_model: str | None
    created_at: datetime
    updated_at: datetime
    processing_started_at: datetime | None
    processing_completed_at: datetime | None


class DocumentUploadResponse(BaseModel):
    """Response returned after document upload or duplicate detection."""

    document: DocumentResponse
    is_duplicate: bool = False
    message: str


class DocumentListResponse(BaseModel):
    """Paginated list of documents owned by the authenticated user."""

    items: list[DocumentResponse]
    total: int
    limit: int
    offset: int


class DocumentStatusResponse(BaseModel):
    """Lightweight processing status response for polling."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    processing_status: DocumentStatus
    processing_error_code: str | None
    processing_error_message: str | None
    page_count: int | None
    chunk_count: int
    embedding_model: str | None
    processing_started_at: datetime | None
    processing_completed_at: datetime | None
