"""DocumentChunk ORM model with pgvector embedding storage."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import utcnow
from app.database.connection import Base

if TYPE_CHECKING:
    from app.models.document import Document

# Fixed vector dimension matching sentence-transformers/all-MiniLM-L6-v2
DEFAULT_EMBEDDING_DIMENSION = 384


class DocumentChunk(Base):
    """Represents a cleaned, indexed text chunk and its embedding vector."""

    __tablename__ = "document_chunks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["document_id", "organization_id", "owner_id"],
            ["documents.id", "documents.organization_id", "documents.owner_id"],
            ondelete="CASCADE",
            name="fk_document_chunks_doc_org_owner",
        ),
        UniqueConstraint(
            "document_id",
            "chunk_index",
            name="uq_document_chunks_doc_index",
        ),
        CheckConstraint("chunk_index >= 0", name="ck_document_chunks_non_neg_index"),
        CheckConstraint("character_count > 0", name="ck_document_chunks_positive_chars"),
        CheckConstraint(
            "length(btrim(content)) > 0",
            name="ck_document_chunks_content_not_empty",
        ),
        CheckConstraint(
            "(page_start IS NULL AND page_end IS NULL) OR "
            "(page_start >= 1 AND page_end >= page_start)",
            name="ck_document_chunks_valid_pages",
        ),
        Index("ix_document_chunks_document_id", "document_id"),
        Index("ix_document_chunks_org_owner", "organization_id", "owner_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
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
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    page_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    character_count: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(
        Vector(DEFAULT_EMBEDDING_DIMENSION), nullable=False
    )
    embedding_model: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    document: Mapped["Document"] = relationship(
        back_populates="chunks",
        foreign_keys=[document_id],
    )
