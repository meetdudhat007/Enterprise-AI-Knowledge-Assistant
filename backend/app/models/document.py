"""Document ORM model and processing status enumeration."""

import uuid
from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import utcnow
from app.database.connection import Base

if TYPE_CHECKING:
    from app.models.document_chunk import DocumentChunk
    from app.models.organization import Organization
    from app.models.user import User


class DocumentStatus(str, Enum):
    """Explicit document ingestion lifecycle states."""

    UPLOADED = "uploaded"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class Document(Base):
    """Represents a private uploaded document scoped to an owner and organization."""

    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "owner_id",
            "file_hash",
            name="uq_documents_org_owner_hash",
        ),
        UniqueConstraint(
            "id",
            "organization_id",
            "owner_id",
            name="uq_documents_id_org_owner",
        ),
        CheckConstraint(
            "length(btrim(original_filename)) > 0",
            name="ck_documents_filename_not_empty",
        ),
        CheckConstraint(
            "file_extension IN ('pdf', 'txt')",
            name="ck_documents_valid_extension",
        ),
        CheckConstraint(
            "file_size_bytes > 0",
            name="ck_documents_positive_size",
        ),
        CheckConstraint(
            "processing_status IN ('uploaded', 'processing', 'completed', 'failed')",
            name="ck_documents_valid_status",
        ),
        CheckConstraint(
            "page_count IS NULL OR page_count >= 0",
            name="ck_documents_non_negative_page_count",
        ),
        CheckConstraint(
            "chunk_count >= 0",
            name="ck_documents_non_negative_chunk_count",
        ),
        Index(
            "ix_documents_org_owner_created",
            "organization_id",
            "owner_id",
            "created_at",
        ),
        Index(
            "ix_documents_org_owner_status",
            "organization_id",
            "owner_id",
            "processing_status",
        ),
        Index("ix_documents_file_hash", "file_hash"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    file_extension: Mapped[str] = mapped_column(String(16), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    processing_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=DocumentStatus.UPLOADED.value
    )
    processing_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    processing_error_message: Mapped[str | None] = mapped_column(
        String(500), nullable=True
    )
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedding_model: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    processing_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    processing_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    organization: Mapped["Organization"] = relationship()
    owner: Mapped["User"] = relationship()
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
        foreign_keys="[DocumentChunk.document_id]",
    )
