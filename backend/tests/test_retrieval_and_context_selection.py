"""Tests for Phase 5 semantic retrieval, pgvector authorization, and context selection."""

import math
import uuid
from datetime import timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import hash_password, utcnow
from app.models.document import Document, DocumentStatus
from app.models.document_chunk import DocumentChunk
from app.models.membership import Membership, MembershipRole
from app.models.organization import Organization
from app.models.user import User
from app.services.context_selection_service import select_context_evidence
from app.services.embedding_service import EmbeddingGenerationError, EmbeddingService
from app.services.retrieval_service import (
    RetrievalValidationError,
    RetrievedChunk,
    embed_query_text,
    retrieve_authorized_chunks,
    validate_question,
)


class _DeterministicBasisEmbedder(EmbeddingService):
    """384-d unit-vector embedder using keyword topics for predictable pgvector ranking."""

    @property
    def model_name(self) -> str:
        return "test/deterministic-basis-384"

    @property
    def expected_dimension(self) -> int:
        return 384

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            lower = text.lower()
            v0 = 1.0 if "policy" in lower or "retention" in lower else 0.05
            v1 = 1.0 if "kubernetes" in lower or "deployment" in lower else 0.05
            v2 = 1.0 if "payroll" in lower or "salary" in lower else 0.05
            norm = math.sqrt(v0 * v0 + v1 * v1 + v2 * v2)
            vec = [0.0] * 384
            vec[0] = v0 / norm
            vec[1] = v1 / norm
            vec[2] = v2 / norm
            vectors.append(vec)
        return vectors


class _BadDimEmbedder(EmbeddingService):
    @property
    def model_name(self) -> str:
        return "test/bad-128"

    @property
    def expected_dimension(self) -> int:
        return 128

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[0.1] * 128 for _ in texts]


def _seed_doc_with_chunk(
    db: Session,
    *,
    org_id: uuid.UUID,
    owner_id: uuid.UUID,
    filename: str,
    content: str,
    status_value: str,
    embedding: list[float],
    chunk_index: int = 0,
    page_start: int | None = 1,
    page_end: int | None = 1,
) -> tuple[Document, DocumentChunk]:
    now = utcnow()
    doc = Document(
        organization_id=org_id,
        owner_id=owner_id,
        original_filename=filename,
        storage_key=f"{org_id}/{owner_id}/{uuid.uuid4()}.pdf",
        file_extension="pdf" if page_start is not None else "txt",
        mime_type="application/pdf" if page_start is not None else "text/plain",
        file_size_bytes=max(10, len(content)),
        file_hash=uuid.uuid4().hex + uuid.uuid4().hex,
        processing_status=status_value,
        page_count=1 if page_start is not None else None,
        chunk_count=1,
        embedding_model="test/deterministic-basis-384",
        created_at=now,
        updated_at=now,
    )
    db.add(doc)
    db.flush()

    chunk = DocumentChunk(
        document_id=doc.id,
        organization_id=org_id,
        owner_id=owner_id,
        chunk_index=chunk_index,
        content=content,
        page_start=page_start,
        page_end=page_end,
        character_count=len(content),
        embedding=embedding,
        embedding_model="test/deterministic-basis-384",
        created_at=now + timedelta(seconds=chunk_index),
    )
    db.add(chunk)
    db.commit()
    return doc, chunk


def test_question_and_embedding_validation() -> None:
    """Validate question emptiness, length limits, and 384-d query vector generation."""
    assert validate_question("  What is the retention policy?  ", max_chars=200) == (
        "What is the retention policy?"
    )

    with pytest.raises(RetrievalValidationError, match="empty"):
        validate_question("   \n\t ", max_chars=200)

    with pytest.raises(RetrievalValidationError, match="maximum length"):
        validate_question("x" * 201, max_chars=200)

    embedder = _DeterministicBasisEmbedder()
    q_vec = embed_query_text("retention policy", embedder, expected_dimension=384)
    assert len(q_vec) == 384
    assert all(math.isfinite(x) for x in q_vec)

    with pytest.raises(EmbeddingGenerationError, match="dimension mismatch"):
        embed_query_text("retention policy", _BadDimEmbedder(), expected_dimension=384)


def test_pgvector_retrieval_ranking_limits_and_authorization_isolation(
    db_session: Session,
) -> None:
    """Prove SQL pgvector enforces org, owner-only (even vs admin), and completed status."""
    settings = get_settings()
    embedder = _DeterministicBasisEmbedder()

    org_a = Organization(name="Org Alpha")
    org_b = Organization(name="Org Beta")
    admin_a = User(
        email="admin-alpha@example.com",
        full_name="Admin Alpha",
        password_hash=hash_password("secure-passphrase-12345"),
    )
    member_a = User(
        email="member-alpha@example.com",
        full_name="Member Alpha",
        password_hash=hash_password("secure-passphrase-12345"),
    )
    db_session.add_all([org_a, org_b, admin_a, member_a])
    db_session.flush()

    m_admin_a = Membership(
        organization_id=org_a.id,
        user_id=admin_a.id,
        role=MembershipRole.ORGANIZATION_ADMIN.value,
        is_active=True,
    )
    m_member_a = Membership(
        organization_id=org_a.id,
        user_id=member_a.id,
        role=MembershipRole.MEMBER.value,
        is_active=True,
    )
    m_admin_b = Membership(
        organization_id=org_b.id,
        user_id=admin_a.id,
        role=MembershipRole.ORGANIZATION_ADMIN.value,
        is_active=True,
    )
    db_session.add_all([m_admin_a, m_member_a, m_admin_b])
    db_session.commit()

    # Seed documents:
    # 1) Member A completed doc in Org A (matching topic -> MUST NOT be visible to Admin A!)
    member_doc, _ = _seed_doc_with_chunk(
        db_session,
        org_id=org_a.id,
        owner_id=member_a.id,
        filename="member-retention-secret.pdf",
        content="Member secret retention policy: keep for 99 years.",
        status_value=DocumentStatus.COMPLETED.value,
        embedding=embedder.embed_texts(["retention policy"])[0],
        page_start=3,
        page_end=3,
    )
    # 2) Admin A completed high-match & low-match docs in Org A
    admin_doc_hi, admin_chunk_hi = _seed_doc_with_chunk(
        db_session,
        org_id=org_a.id,
        owner_id=admin_a.id,
        filename="admin-policy.pdf",
        content="Corporate data retention policy is 7 years for audit logs.",
        status_value=DocumentStatus.COMPLETED.value,
        embedding=embedder.embed_texts(["retention policy"])[0],
        page_start=2,
        page_end=2,
    )
    admin_doc_lo, _ = _seed_doc_with_chunk(
        db_session,
        org_id=org_a.id,
        owner_id=admin_a.id,
        filename="admin-k8s.txt",
        content="Kubernetes deployment rolls out across 3 availability zones.",
        status_value=DocumentStatus.COMPLETED.value,
        embedding=embedder.embed_texts(["kubernetes deployment"])[0],
        page_start=None,
        page_end=None,
    )
    # 3) Admin A FAILED doc in Org A (matching topic -> MUST NOT be retrieved!)
    failed_doc, _ = _seed_doc_with_chunk(
        db_session,
        org_id=org_a.id,
        owner_id=admin_a.id,
        filename="failed-policy.pdf",
        content="Failed partial policy retention chunk.",
        status_value=DocumentStatus.FAILED.value,
        embedding=embedder.embed_texts(["retention policy"])[0],
    )
    # 4) Admin A completed doc in Org B (matching topic -> MUST NOT leak into Org A query!)
    org_b_doc, _ = _seed_doc_with_chunk(
        db_session,
        org_id=org_b.id,
        owner_id=admin_a.id,
        filename="org-beta-retention.pdf",
        content="Org Beta retention policy is 3 years.",
        status_value=DocumentStatus.COMPLETED.value,
        embedding=embedder.embed_texts(["retention policy"])[0],
    )

    q_vec = embed_query_text("What is the retention policy?", embedder, 384)

    # Admin A queries Org A: receives only Admin A's completed Org A chunks ranked by relevance.
    results = retrieve_authorized_chunks(db_session, m_admin_a, q_vec, settings, top_k=10)
    returned_doc_ids = {item.document_id for item in results}
    assert admin_doc_hi.id in returned_doc_ids
    assert admin_doc_lo.id in returned_doc_ids
    assert member_doc.id not in returned_doc_ids  # Admin cannot see employee doc!
    assert failed_doc.id not in returned_doc_ids  # Failed doc excluded!
    assert org_b_doc.id not in returned_doc_ids   # Cross-org doc excluded!

    assert results[0].chunk_id == admin_chunk_hi.id
    assert results[0].document_name == "admin-policy.pdf"
    assert results[0].page_start == 2
    assert results[0].similarity_score > results[1].similarity_score
    assert results[1].page_start is None  # Plain TXT preserves NULL page metadata

    # top_k=1 respects limit cleanly.
    top_one = retrieve_authorized_chunks(db_session, m_admin_a, q_vec, settings, top_k=1)
    assert len(top_one) == 1
    assert top_one[0].document_id == admin_doc_hi.id

    # Inactive membership rejected cleanly.
    m_admin_a.is_active = False
    with pytest.raises(HTTPException) as exc:
        retrieve_authorized_chunks(db_session, m_admin_a, q_vec, settings)
    assert exc.value.status_code == 403


def test_context_selection_ranking_dedup_diversity_and_budget() -> None:
    """Verify threshold filtering, deduplication, per-doc cap, and intact chunk budgeting."""
    cfg = Settings(
        _env_file=None,
        postgres_password="test-password",
        retrieval_min_similarity=0.5,
        retrieval_max_context_chunks=4,
        retrieval_max_chunks_per_document=2,
        rag_max_context_chars=1000,
    )
    doc_a = uuid.uuid4()
    doc_b = uuid.uuid4()

    candidates = [
        # Below threshold -> dropped
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=doc_b,
            document_name="low.txt",
            chunk_index=0,
            page_start=None,
            page_end=None,
            content="Irrelevant low-similarity text.",
            character_count=31,
            distance=0.6,
            similarity_score=0.40,
        ),
        # Top chunk from Doc A
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=doc_a,
            document_name="a.pdf",
            chunk_index=0,
            page_start=1,
            page_end=1,
            content="Alpha policy requires encryption at rest using AES-256.",
            character_count=55,
            distance=0.05,
            similarity_score=0.95,
        ),
        # Near-duplicate of Top chunk -> dropped as duplicate
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=doc_a,
            document_name="a.pdf",
            chunk_index=1,
            page_start=1,
            page_end=1,
            content="Alpha policy requires encryption at rest using AES-256.",
            character_count=55,
            distance=0.06,
            similarity_score=0.94,
        ),
        # Second distinct chunk from Doc A (hits per-doc cap=2)
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=doc_a,
            document_name="a.pdf",
            chunk_index=2,
            page_start=2,
            page_end=2,
            content="Key rotation schedules occur every ninety days.",
            character_count=47,
            distance=0.15,
            similarity_score=0.85,
        ),
        # Third distinct chunk from Doc A -> dropped by per-doc cap=2
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=doc_a,
            document_name="a.pdf",
            chunk_index=3,
            page_start=3,
            page_end=3,
            content="Additional audit log guidelines for compliance teams.",
            character_count=53,
            distance=0.20,
            similarity_score=0.80,
        ),
        # Doc B distinct chunk -> included
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=doc_b,
            document_name="b.txt",
            chunk_index=0,
            page_start=None,
            page_end=None,
            content="Backup snapshots are retained across secondary regions.",
            character_count=55,
            distance=0.25,
            similarity_score=0.75,
        ),
        # Oversized chunk exceeding 1000-char budget -> skipped without truncation
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=doc_b,
            document_name="b.txt",
            chunk_index=1,
            page_start=None,
            page_end=None,
            content="Z" * 950,
            character_count=950,
            distance=0.30,
            similarity_score=0.70,
        ),
    ]

    result = select_context_evidence(candidates, cfg)
    assert result.candidate_count == len(candidates)
    assert result.above_threshold_count == 6
    assert result.dropped_duplicates == 1
    assert result.dropped_per_doc_cap == 1
    assert result.dropped_budget == 1
    assert [e.citation_id for e in result.evidence_items] == ["S1", "S2", "S3"]
    assert result.evidence_items[0].document_name == "a.pdf"
    assert result.evidence_items[0].page_start == 1
    assert result.evidence_items[2].document_name == "b.txt"
    assert result.evidence_items[2].page_start is None
    assert result.total_chars <= 1000

    # Empty candidate set yields empty evidence
    empty_res = select_context_evidence([], cfg)
    assert empty_res.evidence_items == []
    assert empty_res.candidate_count == 0
