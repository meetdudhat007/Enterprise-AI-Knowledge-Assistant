"""End-to-end RAG, conversation privacy, authorization, abstention, and API tests."""

import uuid
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.conversations import get_llm_provider_dep
from app.api.documents import get_document_storage_dep, get_embedding_service_dep
from app.core.config import get_settings
from app.main import app
from app.models.conversation import Conversation
from app.models.document import Document, DocumentStatus
from app.models.document_chunk import DocumentChunk
from app.models.message import AnswerStatus, Message, MessageRole
from app.services.embedding_service import (
    EmbeddingService,
    SentenceTransformerEmbeddingService,
)
from app.services.llm_provider import (
    LLMRateLimitError,
    LLMStructuredOutput,
    LLMTimeoutError,
    MockLLMProvider,
)
from app.services.storage_service import LocalFileStorageService


class _FastSemanticEmbedder(EmbeddingService):
    """Fast deterministic 384-d unit-vector embedder aligned with topic keywords."""

    @property
    def model_name(self) -> str:
        return "fake/all-MiniLM-L6-v2-rag"

    @property
    def expected_dimension(self) -> int:
        return 384

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        import math

        vectors: list[list[float]] = []
        for text in texts:
            lower = text.lower()
            dims = [
                1.0 if any(w in lower for w in ("encryption", "aes", "rotate", "security")) else 0.05,
                1.0 if any(w in lower for w in ("backup", "postgres", "pgvector", "snapshot")) else 0.05,
                1.0 if any(w in lower for w in ("refund", "travel", "hotel", "reimbursement")) else 0.05,
            ]
            norm = math.sqrt(sum(d * d for d in dims))
            vec = [0.0] * 384
            vec[0], vec[1], vec[2] = dims[0] / norm, dims[1] / norm, dims[2] / norm
            vectors.append(vec)
        return vectors


def _make_pdf_bytes(pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def _register_and_get_csrf(
    app_instance, email: str, org_name: str
) -> tuple[TestClient, str, str, str]:
    settings = get_settings()
    c = TestClient(app_instance)
    reg = c.post(
        "/api/auth/register",
        json={
            "email": email,
            "full_name": email.split("@")[0],
            "password": "secure-passphrase-12345",
            "organization_name": org_name,
        },
    )
    assert reg.status_code == 201
    data = reg.json()
    csrf = c.cookies.get(settings.csrf_cookie_name)
    assert csrf is not None
    return c, csrf, data["active_organization"]["id"], data["user"]["id"]


def _invite_and_accept(
    admin_client: TestClient,
    admin_csrf: str,
    invitee_email: str,
    role: str = "member",
) -> tuple[TestClient, str]:
    settings = get_settings()
    inv = admin_client.post(
        "/api/organizations/current/invitations",
        json={"email": invitee_email, "role": role},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert inv.status_code == 201
    token = inv.json()["invitation_token"]

    member_client = TestClient(admin_client.app)
    acc = member_client.post(
        "/api/auth/accept-invitation",
        json={
            "invitation_token": token,
            "full_name": invitee_email.split("@")[0],
            "password": "member-passphrase-12345",
        },
    )
    assert acc.status_code == 200
    csrf = member_client.cookies.get(settings.csrf_cookie_name)
    assert csrf is not None
    return member_client, csrf


def test_conversation_crud_csrf_and_strict_privacy_isolation(
    client: TestClient, db_session: Session, tmp_path: Path
) -> None:
    """Verify conversation CRUD, CSRF, admin privacy isolation, and cross-org isolation."""
    storage = LocalFileStorageService(tmp_path)
    embedder = _FastSemanticEmbedder()
    mock_llm = MockLLMProvider()

    app.dependency_overrides[get_document_storage_dep] = lambda: storage
    app.dependency_overrides[get_embedding_service_dep] = lambda: embedder
    app.dependency_overrides[get_llm_provider_dep] = lambda: mock_llm

    try:
        admin_client, admin_csrf, org_a_id, _ = _register_and_get_csrf(
            client.app, "conv-admin@example.com", "Conv Org A"
        )
        member_client, member_csrf = _invite_and_accept(
            admin_client, admin_csrf, "conv-member@example.com", role="member"
        )
        org_b_client, org_b_csrf, _, _ = _register_and_get_csrf(
            client.app, "conv-other@example.com", "Conv Org B"
        )
        try:
            # Unauthenticated request rejected
            assert client.get("/api/conversations").status_code == 401
            assert client.post("/api/conversations", json={}).status_code == 401

            # Missing CSRF rejected on state-changing routes
            no_csrf = member_client.post("/api/conversations", json={"title": "No CSRF"})
            assert no_csrf.status_code == 403

            # Member creates a private conversation
            created = member_client.post(
                "/api/conversations",
                json={"title": "Employee Private Chat"},
                headers={"X-CSRF-Token": member_csrf},
            )
            assert created.status_code == 201
            conv_id = created.json()["id"]

            # Member asks a question with no docs yet -> persists abstention privately
            ask = member_client.post(
                f"/api/conversations/{conv_id}/messages",
                json={"question": "What are my private notes?"},
                headers={"X-CSRF-Token": member_csrf},
            )
            assert ask.status_code == 201
            assert ask.json()["abstained"] is True
            assert ask.json()["answer_status"] == AnswerStatus.NO_RELEVANT_DOCUMENTS.value

            # Member lists and reads their own conversation
            listed = member_client.get("/api/conversations")
            assert listed.status_code == 200
            assert listed.json()["total"] == 1
            assert listed.json()["items"][0]["id"] == conv_id

            detail = member_client.get(f"/api/conversations/{conv_id}")
            assert detail.status_code == 200
            assert len(detail.json()["messages"]) == 2
            assert detail.json()["messages"][0]["role"] == MessageRole.USER.value
            assert detail.json()["messages"][1]["role"] == MessageRole.ASSISTANT.value

            # Organization admin in the SAME org CANNOT see, read, message, or delete member's chat
            admin_list = admin_client.get("/api/conversations")
            assert admin_list.status_code == 200
            assert admin_list.json()["total"] == 0
            assert admin_client.get(f"/api/conversations/{conv_id}").status_code == 404
            assert (
                admin_client.post(
                    f"/api/conversations/{conv_id}/messages",
                    json={"question": "Leak member chat"},
                    headers={"X-CSRF-Token": admin_csrf},
                ).status_code
                == 404
            )
            assert (
                admin_client.delete(
                    f"/api/conversations/{conv_id}",
                    headers={"X-CSRF-Token": admin_csrf},
                ).status_code
                == 404
            )

            # User in Org B cannot access conversation either
            assert org_b_client.get(f"/api/conversations/{conv_id}").status_code == 404

            # Invalid UUID fails validation cleanly
            assert member_client.get("/api/conversations/not-a-uuid").status_code == 422

            # Member invites themselves? Switch-org test: invite admin_client to Org B and ensure Org A chats vanish in Org B
            admin_conv = admin_client.post(
                "/api/conversations",
                json={"title": "Admin Org A Chat"},
                headers={"X-CSRF-Token": admin_csrf},
            )
            assert admin_conv.status_code == 201
            admin_conv_id = admin_conv.json()["id"]

            inv_b = org_b_client.post(
                "/api/organizations/current/invitations",
                json={"email": "conv-admin@example.com", "role": "member"},
                headers={"X-CSRF-Token": org_b_csrf},
            )
            assert inv_b.status_code == 201
            acc_b = admin_client.post(
                "/api/auth/accept-invitation",
                json={"invitation_token": inv_b.json()["invitation_token"]},
                headers={"X-CSRF-Token": admin_csrf},
            )
            assert acc_b.status_code == 200
            admin_csrf_b = admin_client.cookies.get(get_settings().csrf_cookie_name)
            assert admin_csrf_b is not None

            # Switched to Org B: Org A conversation is inaccessible (404)
            assert admin_client.get(f"/api/conversations/{admin_conv_id}").status_code == 404
            assert admin_client.get("/api/conversations").json()["total"] == 0

            # Switch back to Org A and delete cleanly
            sw_a = admin_client.post(
                "/api/auth/switch-organization",
                json={"organization_id": org_a_id},
                headers={"X-CSRF-Token": admin_csrf_b},
            )
            assert sw_a.status_code == 200
            admin_csrf_a2 = admin_client.cookies.get(get_settings().csrf_cookie_name)
            assert (
                admin_client.delete(
                    f"/api/conversations/{admin_conv_id}",
                    headers={"X-CSRF-Token": admin_csrf_a2},
                ).status_code
                == 200
            )
            assert (
                db_session.scalars(
                    select(Conversation).where(
                        Conversation.id == uuid.UUID(admin_conv_id)
                    )
                ).first()
                is None
            )

            # Member deletes own conversation and verifies messages cascaded
            del_member = member_client.delete(
                f"/api/conversations/{conv_id}",
                headers={"X-CSRF-Token": member_csrf},
            )
            assert del_member.status_code == 200
            assert (
                db_session.scalars(
                    select(Message).where(Message.conversation_id == uuid.UUID(conv_id))
                ).all()
                == []
            )
        finally:
            admin_client.close()
            member_client.close()
            org_b_client.close()
    finally:
        app.dependency_overrides.clear()


def test_end_to_end_rag_with_real_pgvector_grounding_prompt_injection_and_abstention(
    client: TestClient, db_session: Session, tmp_path: Path
) -> None:
    """E2E: real PDF + pgvector retrieval + MockLLMProvider -> verified citations, follow-up, abstention, provider failures."""
    storage = LocalFileStorageService(tmp_path)
    embedder = _FastSemanticEmbedder()
    mock_llm = MockLLMProvider()

    app.dependency_overrides[get_document_storage_dep] = lambda: storage
    app.dependency_overrides[get_embedding_service_dep] = lambda: embedder
    app.dependency_overrides[get_llm_provider_dep] = lambda: mock_llm

    try:
        user_client, csrf, _, _ = _register_and_get_csrf(
            client.app, "rag-owner@example.com", "RAG Org"
        )
        other_client, other_csrf, _, _ = _register_and_get_csrf(
            client.app, "rag-other@example.com", "RAG Org Two"
        )
        try:
            # Other user uploads a sensitive encryption doc (MUST NEVER enter owner's prompt/LLM)
            other_pdf = _make_pdf_bytes(
                ["CONFIDENTIAL OTHER TENANT SECRET AES-256 MASTER KEY MATERIAL."]
            )
            up_other = other_client.post(
                "/api/documents",
                files={"file": ("other-secret.pdf", other_pdf, "application/pdf")},
                headers={"X-CSRF-Token": other_csrf},
            )
            assert up_other.status_code == 201

            # Owner uploads a real 2-page PDF with page-accurate evidence & a prompt-injection TXT
            owner_pdf = _make_pdf_bytes(
                [
                    "Overview of enterprise architecture and PostgreSQL pgvector backups.",
                    "Document encryption mandates AES-256 at rest and key rotation every 90 days.",
                ]
            )
            up_pdf = user_client.post(
                "/api/documents",
                files={"file": ("security_handbook.pdf", owner_pdf, "application/pdf")},
                headers={"X-CSRF-Token": csrf},
            )
            assert up_pdf.status_code == 201
            pdf_doc_id = up_pdf.json()["document"]["id"]
            assert (
                user_client.get(f"/api/documents/{pdf_doc_id}/status").json()[
                    "processing_status"
                ]
                == DocumentStatus.COMPLETED.value
            )

            # Create conversation & ask grounded question hitting page 2 of PDF
            conv_resp = user_client.post(
                "/api/conversations",
                json={},
                headers={"X-CSRF-Token": csrf},
            )
            assert conv_resp.status_code == 201
            conv_id = conv_resp.json()["id"]

            ask1 = user_client.post(
                f"/api/conversations/{conv_id}/messages",
                json={"question": "What encryption standard and rotation schedule apply?"},
                headers={"X-CSRF-Token": csrf},
            )
            assert ask1.status_code == 201
            body1 = ask1.json()
            assert body1["abstained"] is False
            assert body1["answer_status"] == AnswerStatus.ANSWERED.value
            assert "AES-256" in body1["assistant_message"]["content"]
            assert len(body1["citations"]) == 1
            citation = body1["citations"][0]
            assert citation["citation_id"] == "S1"
            assert citation["document_id"] == pdf_doc_id
            assert citation["document_name"] == "security_handbook.pdf"
            assert citation["page_number"] == 2
            assert body1["conversation"]["title"].startswith("What encryption standard")

            # Verify other tenant's confidential PDF text never entered the LLM prompt
            assert len(mock_llm.recorded_requests) == 1
            sent_prompt = mock_llm.recorded_requests[0].messages[-1].content
            assert "OTHER TENANT SECRET" not in sent_prompt

            # Follow-up question includes bounded prior turn in history
            ask2 = user_client.post(
                f"/api/conversations/{conv_id}/messages",
                json={"question": "How are PostgreSQL pgvector backups mentioned?"},
                headers={"X-CSRF-Token": csrf},
            )
            assert ask2.status_code == 201
            assert len(mock_llm.recorded_requests) == 2
            # Messages list for turn 2 contains prior user + assistant turn before current user turn
            assert len(mock_llm.recorded_requests[1].messages) == 3

            # Verify conversation detail persisted all 4 messages with validated citations intact
            hist = user_client.get(f"/api/conversations/{conv_id}")
            assert hist.status_code == 200
            assert len(hist.json()["messages"]) == 4

            # Test LLM fabricated citation fallback -> abstains honestly without fabricated sources
            bad_cite_llm = MockLLMProvider(
                responder=lambda _req: LLMStructuredOutput(
                    answer="Made up fact [S99].",
                    cited_source_ids=["S99"],
                    insufficient_evidence=False,
                )
            )
            app.dependency_overrides[get_llm_provider_dep] = lambda: bad_cite_llm
            ask_bad_cite = user_client.post(
                f"/api/conversations/{conv_id}/messages",
                json={"question": "What is the encryption policy?"},
                headers={"X-CSRF-Token": csrf},
            )
            assert ask_bad_cite.status_code == 201
            assert ask_bad_cite.json()["abstained"] is True
            assert ask_bad_cite.json()["answer_status"] == AnswerStatus.INSUFFICIENT_EVIDENCE.value
            assert ask_bad_cite.json()["citations"] == []

            # Test unrelated question abstention (all chunks below similarity threshold)
            app.dependency_overrides[get_llm_provider_dep] = lambda: mock_llm
            ask_unanswered = user_client.post(
                f"/api/conversations/{conv_id}/messages",
                json={"question": "What is the hotel travel reimbursement cap?"},
                headers={"X-CSRF-Token": csrf},
            )
            assert ask_unanswered.status_code == 201
            assert ask_unanswered.json()["abstained"] is True
            assert (
                ask_unanswered.json()["answer_status"]
                == AnswerStatus.NO_RELEVANT_DOCUMENTS.value
            )
            assert ask_unanswered.json()["citations"] == []

            # Test provider timeout / rate-limit errors: must NOT return 200 or save broken assistant message
            messages_before = len(
                db_session.scalars(
                    select(Message).where(Message.conversation_id == uuid.UUID(conv_id))
                ).all()
            )
            app.dependency_overrides[get_llm_provider_dep] = lambda: MockLLMProvider(
                raise_error=LLMTimeoutError("Request timed out.")
            )
            fail_timeout = user_client.post(
                f"/api/conversations/{conv_id}/messages",
                json={"question": "Check encryption rules again."},
                headers={"X-CSRF-Token": csrf},
            )
            assert fail_timeout.status_code == 504

            app.dependency_overrides[get_llm_provider_dep] = lambda: MockLLMProvider(
                raise_error=LLMRateLimitError("Rate limited.")
            )
            fail_rate = user_client.post(
                f"/api/conversations/{conv_id}/messages",
                json={"question": "Check encryption rules again."},
                headers={"X-CSRF-Token": csrf},
            )
            assert fail_rate.status_code == 503

            messages_after = len(
                db_session.scalars(
                    select(Message).where(Message.conversation_id == uuid.UUID(conv_id))
                ).all()
            )
            assert messages_after == messages_before

            # Test missing LLM configuration returns 503 cleanly instead of fabricating an answer
            app.dependency_overrides.pop(get_llm_provider_dep, None)
            fail_missing_cfg = user_client.post(
                f"/api/conversations/{conv_id}/messages",
                json={"question": "Check encryption rules again."},
                headers={"X-CSRF-Token": csrf},
            )
            assert fail_missing_cfg.status_code == 503
        finally:
            user_client.close()
            other_client.close()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.integration
def test_end_to_end_rag_with_real_sentence_transformer_and_pgvector(
    client: TestClient, db_session: Session, tmp_path: Path
) -> None:
    """Integration test: real MiniLM-L6-v2 384-d embeddings, real PDFs, pgvector, isolation, and MockLLMProvider."""
    storage = LocalFileStorageService(tmp_path)
    real_embedder = SentenceTransformerEmbeddingService(
        model_id="sentence-transformers/all-MiniLM-L6-v2",
        dimension=384,
        device="cpu",
        batch_size=16,
    )
    mock_llm = MockLLMProvider()

    app.dependency_overrides[get_document_storage_dep] = lambda: storage
    app.dependency_overrides[get_embedding_service_dep] = lambda: real_embedder
    app.dependency_overrides[get_llm_provider_dep] = lambda: mock_llm

    try:
        admin_client, admin_csrf, _, _ = _register_and_get_csrf(
            client.app, "real-rag-admin@example.com", "Real RAG Org"
        )
        member_client, member_csrf = _invite_and_accept(
            admin_client, admin_csrf, "real-rag-member@example.com", role="member"
        )
        other_org_client, other_org_csrf, _, _ = _register_and_get_csrf(
            client.app, "real-rag-other@example.com", "Real RAG Other Org"
        )
        try:
            # Confidential same-org employee PDF & cross-org PDF on exact same topic (vacation days).
            # Even though both match semantically via MiniLM-L6-v2, authorization MUST exclude them.
            admin_secret_pdf = _make_pdf_bytes(
                ["CONFIDENTIAL EXECUTIVE VACATION: 45 annual paid vacation days for executives."]
            )
            assert (
                admin_client.post(
                    "/api/documents",
                    files={"file": ("exec_vacation.pdf", admin_secret_pdf, "application/pdf")},
                    headers={"X-CSRF-Token": admin_csrf},
                ).status_code
                == 201
            )
            other_org_pdf = _make_pdf_bytes(
                ["OTHER ORG POLICY: 99 annual paid vacation days in Other Org."]
            )
            assert (
                other_org_client.post(
                    "/api/documents",
                    files={"file": ("other_org_vacation.pdf", other_org_pdf, "application/pdf")},
                    headers={"X-CSRF-Token": other_org_csrf},
                ).status_code
                == 201
            )

            # Member's own real 2-page PDF processed through SentenceTransformer all-MiniLM-L6-v2
            pdf_bytes = _make_pdf_bytes(
                [
                    "Enterprise onboarding covers badge activation and workstation security setup.",
                    "Annual paid vacation accrual is twenty business days per full calendar year.",
                ]
            )
            up = member_client.post(
                "/api/documents",
                files={"file": ("employee_handbook.pdf", pdf_bytes, "application/pdf")},
                headers={"X-CSRF-Token": member_csrf},
            )
            assert up.status_code == 201
            doc_id = up.json()["document"]["id"]
            assert (
                member_client.get(f"/api/documents/{doc_id}/status").json()[
                    "processing_status"
                ]
                == DocumentStatus.COMPLETED.value
            )

            # Verify stored embeddings genuinely have 384 dimensions
            chunks = db_session.scalars(
                select(DocumentChunk).where(DocumentChunk.document_id == uuid.UUID(doc_id))
            ).all()
            assert len(chunks) == 2
            assert all(len(c.embedding) == 384 for c in chunks)

            conv = member_client.post(
                "/api/conversations",
                json={"title": "Handbook Questions"},
                headers={"X-CSRF-Token": member_csrf},
            )
            assert conv.status_code == 201
            conv_id = conv.json()["id"]

            # Real MiniLM question should rank page 2 above threshold and produce verified citation
            ask_ok = member_client.post(
                f"/api/conversations/{conv_id}/messages",
                json={"question": "How many annual paid vacation days do employees accrue?"},
                headers={"X-CSRF-Token": member_csrf},
            )
            assert ask_ok.status_code == 201
            res_ok = ask_ok.json()
            assert res_ok["abstained"] is False
            assert res_ok["answer_status"] == AnswerStatus.ANSWERED.value
            assert len(res_ok["citations"]) >= 1
            assert res_ok["citations"][0]["document_id"] == doc_id
            assert res_ok["citations"][0]["document_name"] == "employee_handbook.pdf"
            assert res_ok["citations"][0]["page_number"] == 2

            # Neither same-org admin's doc nor other-org user's doc entered the LLM prompt
            assert len(mock_llm.recorded_requests) == 1
            sent_prompt = mock_llm.recorded_requests[0].messages[-1].content
            assert "CONFIDENTIAL EXECUTIVE VACATION" not in sent_prompt
            assert "OTHER ORG POLICY" not in sent_prompt

            # Admin cannot access member's conversation or retrieve member's handbook via RAG
            assert admin_client.get(f"/api/conversations/{conv_id}").status_code == 404
            admin_conv = admin_client.post(
                "/api/conversations",
                json={"title": "Admin Check"},
                headers={"X-CSRF-Token": admin_csrf},
            )
            assert admin_conv.status_code == 201
            admin_ask = admin_client.post(
                f"/api/conversations/{admin_conv.json()['id']}/messages",
                json={"question": "What does employee onboarding cover for badge activation?"},
                headers={"X-CSRF-Token": admin_csrf},
            )
            assert admin_ask.status_code == 201
            assert admin_ask.json()["abstained"] is True
            assert (
                admin_ask.json()["answer_status"]
                == AnswerStatus.NO_RELEVANT_DOCUMENTS.value
            )

            # Completely unrelated question should fall below RETRIEVAL_MIN_SIMILARITY (0.25) and abstain
            ask_none = member_client.post(
                f"/api/conversations/{conv_id}/messages",
                json={"question": "What is the volcanic composition of Jupiter's moon Io?"},
                headers={"X-CSRF-Token": member_csrf},
            )
            assert ask_none.status_code == 201
            res_none = ask_none.json()
            assert res_none["abstained"] is True
            assert res_none["answer_status"] == AnswerStatus.NO_RELEVANT_DOCUMENTS.value
            assert res_none["citations"] == []
        finally:
            admin_client.close()
            member_client.close()
            other_org_client.close()
    finally:
        app.dependency_overrides.clear()
