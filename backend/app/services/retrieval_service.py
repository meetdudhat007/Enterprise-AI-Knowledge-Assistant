"""Authorized pgvector semantic retrieval engine scoped strictly by tenant and owner."""

import logging
import math
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import forbidden_error
from app.models.document import Document, DocumentStatus
from app.models.document_chunk import DocumentChunk
from app.models.membership import Membership
from app.services.embedding_service import EmbeddingGenerationError, EmbeddingService

logger = logging.getLogger(__name__)


class RetrievalValidationError(Exception):
    """Raised when the user question fails input or embedding validation."""


@dataclass(frozen=True)
class RetrievedChunk:
    """Authorized document chunk candidate returned from PostgreSQL pgvector."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_name: str
    chunk_index: int
    page_start: int | None
    page_end: int | None
    content: str
    character_count: int
    distance: float
    similarity_score: float


def validate_question(question: str, max_chars: int) -> str:
    """Validate and normalize a user's natural-language question."""
    if not isinstance(question, str):
        raise RetrievalValidationError("Question must be a non-empty string.")
    cleaned = question.strip()
    if not cleaned:
        raise RetrievalValidationError("Question must not be empty.")
    if len(cleaned) > max_chars:
        raise RetrievalValidationError(
            f"Question exceeds the maximum length of {max_chars} characters."
        )
    return cleaned


def embed_query_text(
    question: str,
    embedding_service: EmbeddingService,
    expected_dimension: int,
) -> list[float]:
    """Generate and validate a normalized query vector matching stored chunk dimensions."""
    if embedding_service.expected_dimension != expected_dimension:
        raise EmbeddingGenerationError(
            f"Embedding dimension mismatch: expected {expected_dimension}, "
            f"got {embedding_service.expected_dimension}."
        )
    vectors = embedding_service.embed_texts([question])
    if len(vectors) != 1 or len(vectors[0]) != expected_dimension:
        raise EmbeddingGenerationError(
            f"Query embedding must have exactly {expected_dimension} dimensions."
        )
    vector = vectors[0]
    if not all(math.isfinite(float(val)) for val in vector):
        raise EmbeddingGenerationError("Query embedding contains non-finite values.")
    return vector


def retrieve_authorized_chunks(
    db: Session,
    membership: Membership,
    query_vector: list[float],
    settings: Settings,
    top_k: int | None = None,
) -> list[RetrievedChunk]:
    """Query pgvector strictly within the caller's active organization and owned completed documents."""
    if not membership.is_active:
        raise forbidden_error("Active organization membership is required for retrieval.")

    if len(query_vector) != settings.embedding_dimension:
        raise RetrievalValidationError(
            f"Query vector dimension must equal {settings.embedding_dimension}."
        )

    candidate_limit = top_k if top_k is not None else settings.retrieval_top_k
    if candidate_limit < 1:
        raise RetrievalValidationError("Retrieval limit must be at least 1.")

    distance_expr = DocumentChunk.embedding.cosine_distance(query_vector)

    # Authorization is enforced directly in SQL before any chunk leaves PostgreSQL:
    # - Active organization scope (organization_id)
    # - Strict owner-only document access (owner_id; org admins cannot read others' docs)
    # - Only successfully processed documents (processing_status == 'completed')
    stmt = (
        select(
            DocumentChunk.id,
            DocumentChunk.document_id,
            Document.original_filename,
            DocumentChunk.chunk_index,
            DocumentChunk.page_start,
            DocumentChunk.page_end,
            DocumentChunk.content,
            DocumentChunk.character_count,
            distance_expr.label("distance"),
        )
        .join(
            Document,
            (Document.id == DocumentChunk.document_id)
            & (Document.organization_id == DocumentChunk.organization_id)
            & (Document.owner_id == DocumentChunk.owner_id),
        )
        .where(
            Document.organization_id == membership.organization_id,
            Document.owner_id == membership.user_id,
            Document.processing_status == DocumentStatus.COMPLETED.value,
            DocumentChunk.organization_id == membership.organization_id,
            DocumentChunk.owner_id == membership.user_id,
        )
        .order_by(distance_expr.asc(), DocumentChunk.chunk_index.asc())
        .limit(candidate_limit)
    )

    rows = db.execute(stmt).all()
    results: list[RetrievedChunk] = []
    for row in rows:
        distance = float(row.distance)
        similarity = max(0.0, min(1.0, 1.0 - distance))
        results.append(
            RetrievedChunk(
                chunk_id=row.id,
                document_id=row.document_id,
                document_name=row.original_filename,
                chunk_index=row.chunk_index,
                page_start=row.page_start,
                page_end=row.page_end,
                content=row.content,
                character_count=row.character_count,
                distance=distance,
                similarity_score=round(similarity, 6),
            )
        )

    logger.debug(
        "Retrieved %d authorized chunk candidates for user=%s org=%s",
        len(results),
        membership.user_id,
        membership.organization_id,
    )
    return results
