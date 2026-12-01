"""API, authorization, multi-tenant isolation, consistency, and real-model E2E tests."""

import math
import uuid
from pathlib import Path
from unittest.mock import patch

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.api.documents import get_document_storage_dep, get_embedding_service_dep
from app.core.config import get_settings
from app.main import app
from app.models.document import Document, DocumentStatus
from app.models.document_chunk import DocumentChunk
from app.models.membership import Membership
from app.models.user import User
from app.services.document_processing_service import process_document_by_id
from app.services.embedding_service import (
    EmbeddingGenerationError,
    EmbeddingService,
    SentenceTransformerEmbeddingService,
)
from app.services.storage_service import LocalFileStorageService, StorageDeletionError


class _FakeEmbeddingService(EmbeddingService):
    """Fast deterministic 384-d embedder for API and RBAC integration tests."""

    @property
    def model_name(self) -> str:
        return "fake/all-MiniLM-L6-v2-unit"

    @property
    def expected_dimension(self) -> int:
        return 384

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for idx, _text in enumerate(texts):
            vec = [0.0] * 384
            vec[idx % 384] = 1.0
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


def test_document_lifecycle_upload_txt_pdf_download_duplicate_and_delete(
    client: TestClient, db_session: Session, tmp_path: Path
) -> None:
    """Test upload, processing, status, list pagination, download, duplicate, and delete."""
    storage = LocalFileStorageService(tmp_path)
    fake_embedder = _FakeEmbeddingService()

    app.dependency_overrides[get_document_storage_dep] = lambda: storage
    app.dependency_overrides[get_embedding_service_dep] = lambda: fake_embedder

    try:
        # Unauthenticated requests rejected
        assert client.get("/api/documents").status_code == 401
        assert (
            client.post(
                "/api/documents",
                files={"file": ("note.txt", b"hello", "text/plain")},
            ).status_code
            == 401
        )

        user_client, csrf, _org_id, _user_id = _register_and_get_csrf(
            client.app, "owner@alpha.example.com", "Alpha Org"
        )
        try:
            # Missing CSRF rejected
            assert (
                user_client.post(
                    "/api/documents",
                    files={"file": ("note.txt", b"hello world", "text/plain")},
                ).status_code
                == 403
            )

            # Upload valid PDF
            pdf_bytes = _make_pdf_bytes(
                ["Page one architecture overview.", "Page two security controls."]
            )
            up_pdf = user_client.post(
                "/api/documents",
                files={"file": ("../../evil/arch.pdf", pdf_bytes, "application/pdf")},
                headers={"X-CSRF-Token": csrf},
            )
            assert up_pdf.status_code == 201
            pdf_doc = up_pdf.json()["document"]
            pdf_id = pdf_doc["id"]
            assert pdf_doc["original_filename"] == "arch.pdf"
            assert "storage_key" not in pdf_doc

            # BackgroundTasks runs before TestClient returns; verify completed state & chunks
            status_resp = user_client.get(f"/api/documents/{pdf_id}/status")
            assert status_resp.status_code == 200
            status_data = status_resp.json()
            assert status_data["processing_status"] == "completed"
            assert status_data["page_count"] == 2
            assert status_data["chunk_count"] == 2
            assert status_data["embedding_model"] == fake_embedder.model_name

            # Duplicate upload by same owner in same org returns 200 is_duplicate=True
            dup_resp = user_client.post(
                "/api/documents",
                files={"file": ("arch-copy.pdf", pdf_bytes, "application/pdf")},
                headers={"X-CSRF-Token": csrf},
            )
            assert dup_resp.status_code == 200
            assert dup_resp.json()["is_duplicate"] is True
            assert dup_resp.json()["document"]["id"] == pdf_id

            # Upload valid UTF-8 TXT
            txt_bytes = "Line 1\n\nLine 2 café".encode("utf-8")
            up_txt = user_client.post(
                "/api/documents",
                files={"file": ("notes.txt", txt_bytes, "text/plain")},
                headers={"X-CSRF-Token": csrf},
            )
            assert up_txt.status_code == 201
            txt_id = up_txt.json()["document"]["id"]
            assert up_txt.json()["document"]["page_count"] is None

            # List & pagination & status filter
            list_all = user_client.get("/api/documents?limit=1&offset=0")
            assert list_all.status_code == 200
            assert list_all.json()["total"] == 2
            assert len(list_all.json()["items"]) == 1

            list_completed = user_client.get(
                "/api/documents?processing_status=completed"
            )
            assert list_completed.status_code == 200
            assert list_completed.json()["total"] == 2

            # Detail & Download original PDF
            detail = user_client.get(f"/api/documents/{pdf_id}")
            assert detail.status_code == 200
            dl = user_client.get(f"/api/documents/{pdf_id}/download")
            assert dl.status_code == 200
            assert dl.content == pdf_bytes
            assert 'filename="arch.pdf"' in dl.headers["content-disposition"]

            # Delete PDF -> DB document, pgvector chunks, and stored file removed
            db_doc = db_session.scalars(
                select(Document).where(Document.id == uuid.UUID(pdf_id))
            ).one()
            stored_key = db_doc.storage_key
            assert storage.exists(stored_key) is True

            # Verify storage deletion error rolls back safely instead of lying
            with patch.object(
                storage, "stage_delete", side_effect=StorageDeletionError("disk busy")
            ):
                fail_del = user_client.delete(
                    f"/api/documents/{pdf_id}",
                    headers={"X-CSRF-Token": csrf},
                )
                assert fail_del.status_code == 500
            assert storage.exists(stored_key) is True
            assert (
                db_session.scalars(
                    select(Document).where(Document.id == uuid.UUID(pdf_id))
                ).first()
                is not None
            )

            ok_del = user_client.delete(
                f"/api/documents/{pdf_id}",
                headers={"X-CSRF-Token": csrf},
            )
            assert ok_del.status_code == 200
            assert storage.exists(stored_key) is False
            assert (
                db_session.scalars(
                    select(Document).where(Document.id == uuid.UUID(pdf_id))
                ).first()
                is None
            )
            assert (
                db_session.scalars(
                    select(DocumentChunk).where(
                        DocumentChunk.document_id == uuid.UUID(pdf_id)
                    )
                ).first()
                is None
            )
            # TXT doc still intact
            assert user_client.get(f"/api/documents/{txt_id}").status_code == 200
        finally:
            user_client.close()
    finally:
        app.dependency_overrides.pop(get_document_storage_dep, None)
        app.dependency_overrides.pop(get_embedding_service_dep, None)


def test_failed_processing_retry_and_idempotency(
    client: TestClient, db_session: Session, tmp_path: Path
) -> None:
    """Failed processing cleans partial chunks, preserves file, and retry succeeds without duplicates."""
    storage = LocalFileStorageService(tmp_path)

    class _FailingEmbedder(EmbeddingService):
        @property
        def model_name(self) -> str:
            return "fake/failing"

        @property
        def expected_dimension(self) -> int:
            return 384

        def embed_texts(self, texts: list[str]) -> list[list[float]]:
            raise EmbeddingGenerationError("Simulated embedding failure")

    fake_embedder = _FakeEmbeddingService()
    app.dependency_overrides[get_document_storage_dep] = lambda: storage
    app.dependency_overrides[get_embedding_service_dep] = lambda: _FailingEmbedder()

    try:
        user_client, csrf, _org_id, _user_id = _register_and_get_csrf(
            client.app, "retry@alpha.example.com", "Retry Org"
        )
        try:
            up = user_client.post(
                "/api/documents",
                files={"file": ("retry.txt", b"Retryable content block.", "text/plain")},
                headers={"X-CSRF-Token": csrf},
            )
            assert up.status_code == 201
            doc_id = up.json()["document"]["id"]

            st = user_client.get(f"/api/documents/{doc_id}/status").json()
            assert st["processing_status"] == "failed"
            assert st["processing_error_code"] == "EMBEDDING_FAILED"
            assert st["chunk_count"] == 0
            assert (
                db_session.scalars(
                    select(DocumentChunk).where(
                        DocumentChunk.document_id == uuid.UUID(doc_id)
                    )
                ).all()
                == []
            )

            # Switch embedder to healthy one and retry
            app.dependency_overrides[get_embedding_service_dep] = lambda: fake_embedder
            retry_resp = user_client.post(
                f"/api/documents/{doc_id}/retry",
                headers={"X-CSRF-Token": csrf},
            )
            assert retry_resp.status_code == 200

            st2 = user_client.get(f"/api/documents/{doc_id}/status").json()
            assert st2["processing_status"] == "completed"
            assert st2["chunk_count"] == 1
            chunks = db_session.scalars(
                select(DocumentChunk).where(
                    DocumentChunk.document_id == uuid.UUID(doc_id)
                )
            ).all()
            assert len(chunks) == 1

            # Retrying a completed document is rejected
            assert (
                user_client.post(
                    f"/api/documents/{doc_id}/retry",
                    headers={"X-CSRF-Token": csrf},
                ).status_code
                == 400
            )

            # Direct concurrent/idempotent call on already-completed doc is a safe no-op
            sf = sessionmaker(
                autocommit=False, autoflush=False, bind=db_session.get_bind(), future=True
            )
            process_document_by_id(
                uuid.UUID(doc_id), sf, storage, get_settings(), fake_embedder
            )
            chunks_after = db_session.scalars(
                select(DocumentChunk).where(
                    DocumentChunk.document_id == uuid.UUID(doc_id)
                )
            ).all()
            assert len(chunks_after) == 1
        finally:
            user_client.close()
    finally:
        app.dependency_overrides.pop(get_document_storage_dep, None)
        app.dependency_overrides.pop(get_embedding_service_dep, None)


def test_cross_organization_admin_and_owner_document_isolation(
    client: TestClient, db_session: Session, tmp_path: Path
) -> None:
    """Enforce strict owner-only privacy: org admins and other orgs cannot access private docs."""
    settings = get_settings()
    storage = LocalFileStorageService(tmp_path)
    fake_embedder = _FakeEmbeddingService()
    app.dependency_overrides[get_document_storage_dep] = lambda: storage
    app.dependency_overrides[get_embedding_service_dep] = lambda: fake_embedder

    try:
        admin_a, csrf_admin_a, org_a_id, _ = _register_and_get_csrf(
            client.app, "admin-a@example.com", "Org A"
        )
        emp_a, csrf_emp_a = _invite_and_accept(
            admin_a, csrf_admin_a, "emp-a@example.com", role="member"
        )
        admin_b, csrf_admin_b, org_b_id, _ = _register_and_get_csrf(
            client.app, "admin-b@example.com", "Org B"
        )

        try:
            secret_bytes = b"Confidential employee A notes."
            up = emp_a.post(
                "/api/documents",
                files={"file": ("emp_secret.txt", secret_bytes, "text/plain")},
                headers={"X-CSRF-Token": csrf_emp_a},
            )
            assert up.status_code == 201
            doc_id = up.json()["document"]["id"]

            # 1. Organization Admin A CANNOT list, view, status-check, download, retry, or delete Emp A's doc
            assert admin_a.get("/api/documents").json()["total"] == 0
            assert admin_a.get(f"/api/documents/{doc_id}").status_code == 404
            assert admin_a.get(f"/api/documents/{doc_id}/status").status_code == 404
            assert admin_a.get(f"/api/documents/{doc_id}/download").status_code == 404
            assert (
                admin_a.post(
                    f"/api/documents/{doc_id}/retry",
                    headers={"X-CSRF-Token": csrf_admin_a},
                ).status_code
                == 404
            )
            assert (
                admin_a.delete(
                    f"/api/documents/{doc_id}",
                    headers={"X-CSRF-Token": csrf_admin_a},
                ).status_code
                == 404
            )

            # 2. Admin B in Org B cannot access Emp A's doc, AND uploading identical content
            #    in Org B does NOT leak duplicate info from Org A!
            assert admin_b.get(f"/api/documents/{doc_id}").status_code == 404
            up_b = admin_b.post(
                "/api/documents",
                files={"file": ("same_content.txt", secret_bytes, "text/plain")},
                headers={"X-CSRF-Token": csrf_admin_b},
            )
            assert up_b.status_code == 201
            assert up_b.json()["is_duplicate"] is False

            # 3. Same org Admin A uploading identical file also gets their own separate doc (no cross-user leak)
            up_admin_a = admin_a.post(
                "/api/documents",
                files={"file": ("admin_copy.txt", secret_bytes, "text/plain")},
                headers={"X-CSRF-Token": csrf_admin_a},
            )
            assert up_admin_a.status_code == 201
            assert up_admin_a.json()["is_duplicate"] is False

            # 4. Invite Emp A to Org B, switch Emp A to Org B -> Org A doc is inaccessible while active org is Org B
            inv_b = admin_b.post(
                "/api/organizations/current/invitations",
                json={"email": "emp-a@example.com", "role": "member"},
                headers={"X-CSRF-Token": csrf_admin_b},
            )
            assert inv_b.status_code == 201
            acc_b = emp_a.post(
                "/api/auth/accept-invitation",
                json={"invitation_token": inv_b.json()["invitation_token"]},
                headers={"X-CSRF-Token": csrf_emp_a},
            )
            assert acc_b.status_code == 200
            assert acc_b.json()["active_organization"]["id"] == org_b_id

            assert emp_a.get("/api/documents").json()["total"] == 0
            assert emp_a.get(f"/api/documents/{doc_id}").status_code == 404

            # Switch back to Org A -> Emp A sees their doc again
            rotated_csrf = emp_a.cookies.get(settings.csrf_cookie_name)
            assert rotated_csrf is not None
            sw = emp_a.post(
                "/api/auth/switch-organization",
                json={"organization_id": org_a_id},
                headers={"X-CSRF-Token": rotated_csrf},
            )
            assert sw.status_code == 200
            assert emp_a.get(f"/api/documents/{doc_id}").status_code == 200

            # 5. Deactivate Emp A's membership in Org A -> loses document access (403)
            emp_user = db_session.scalars(
                select(User).where(User.email == "emp-a@example.com")
            ).one()
            emp_membership_a = db_session.scalars(
                select(Membership).where(
                    Membership.user_id == emp_user.id,
                    Membership.organization_id == uuid.UUID(org_a_id),
                )
            ).one()
            emp_membership_a.is_active = False
            db_session.commit()

            assert emp_a.get("/api/documents").status_code == 403
            assert emp_a.get(f"/api/documents/{doc_id}").status_code == 403

            # 6. Deactivate Emp A globally -> session rejected (401)
            emp_user.is_active = False
            db_session.commit()
            assert emp_a.get("/api/documents").status_code == 401
        finally:
            admin_a.close()
            emp_a.close()
            admin_b.close()
    finally:
        app.dependency_overrides.pop(get_document_storage_dep, None)
        app.dependency_overrides.pop(get_embedding_service_dep, None)


def test_end_to_end_real_pdf_ingestion_with_real_embedding_model(
    client: TestClient, db_session: Session, tmp_path: Path
) -> None:
    """Full end-to-end test: real PDF -> PyMuPDF -> clean -> chunk -> real MiniLM-L6-v2 -> pgvector -> download -> delete."""
    storage = LocalFileStorageService(tmp_path)
    real_embedder = SentenceTransformerEmbeddingService(
        model_id="sentence-transformers/all-MiniLM-L6-v2",
        dimension=384,
        device="cpu",
        batch_size=16,
    )
    app.dependency_overrides[get_document_storage_dep] = lambda: storage
    app.dependency_overrides[get_embedding_service_dep] = lambda: real_embedder

    try:
        user_client, csrf, org_id, user_id = _register_and_get_csrf(
            client.app, "e2e@example.com", "E2E Org"
        )
        try:
            pdf_bytes = _make_pdf_bytes(
                [
                    "Enterprise AI Knowledge Assistant isolates every tenant workspace.",
                    "PostgreSQL pgvector stores 384-dimensional embeddings for each chunk.",
                ]
            )
            up = user_client.post(
                "/api/documents",
                files={"file": ("e2e_guide.pdf", pdf_bytes, "application/pdf")},
                headers={"X-CSRF-Token": csrf},
            )
            assert up.status_code == 201
            doc_id = uuid.UUID(up.json()["document"]["id"])

            status_resp = user_client.get(f"/api/documents/{doc_id}/status")
            assert status_resp.status_code == 200
            assert status_resp.json()["processing_status"] == "completed"
            assert status_resp.json()["page_count"] == 2
            assert status_resp.json()["chunk_count"] == 2
            assert (
                status_resp.json()["embedding_model"]
                == "sentence-transformers/all-MiniLM-L6-v2"
            )

            stored_chunks = db_session.scalars(
                select(DocumentChunk)
                .where(DocumentChunk.document_id == doc_id)
                .order_by(DocumentChunk.chunk_index.asc())
            ).all()
            assert len(stored_chunks) == 2
            assert stored_chunks[0].page_start == 1
            assert stored_chunks[1].page_start == 2
            assert str(stored_chunks[0].organization_id) == org_id
            assert str(stored_chunks[0].owner_id) == user_id
            assert len(stored_chunks[0].embedding) == 384
            assert all(math.isfinite(float(x)) for x in stored_chunks[0].embedding)

            # Download and verify exact original bytes
            dl = user_client.get(f"/api/documents/{doc_id}/download")
            assert dl.status_code == 200
            assert dl.content == pdf_bytes

            # Delete and verify complete cleanup
            del_resp = user_client.delete(
                f"/api/documents/{doc_id}",
                headers={"X-CSRF-Token": csrf},
            )
            assert del_resp.status_code == 200
            assert (
                db_session.scalars(
                    select(DocumentChunk).where(DocumentChunk.document_id == doc_id)
                ).all()
                == []
            )
        finally:
            user_client.close()
    finally:
        app.dependency_overrides.pop(get_document_storage_dep, None)
        app.dependency_overrides.pop(get_embedding_service_dep, None)


def test_delete_document_consistency_rollback_and_shared_ref_safety(
    client: TestClient, db_session: Session, tmp_path: Path
) -> None:
    """Verify staged delete rollback on DB commit failure, post-commit storage errors, and shared-file safety."""
    storage = LocalFileStorageService(tmp_path)
    embedder = _FakeEmbeddingService()
    app.dependency_overrides[get_document_storage_dep] = lambda: storage
    app.dependency_overrides[get_embedding_service_dep] = lambda: embedder

    try:
        user_client, csrf, org_id, user_id = _register_and_get_csrf(
            client.app, "del-consistency@example.com", "Delete Consistency Org"
        )
        other_client, other_csrf, _, _ = _register_and_get_csrf(
            client.app, "del-other@example.com", "Other Tenant Org"
        )
        try:
            content = b"Primary owner document content preserved across rollback."
            up = user_client.post(
                "/api/documents",
                files={"file": ("consistency.txt", content, "text/plain")},
                headers={"X-CSRF-Token": csrf},
            )
            assert up.status_code == 201
            doc_id = uuid.UUID(up.json()["document"]["id"])

            other_content = b"Another document file that must never be deleted."
            other_up = other_client.post(
                "/api/documents",
                files={"file": ("other.txt", other_content, "text/plain")},
                headers={"X-CSRF-Token": other_csrf},
            )
            assert other_up.status_code == 201
            other_doc_id = uuid.UUID(other_up.json()["document"]["id"])

            doc_row = db_session.scalars(
                select(Document).where(Document.id == doc_id)
            ).one()
            stored_key = doc_row.storage_key
            other_doc_row = db_session.scalars(
                select(Document).where(Document.id == other_doc_id)
            ).one()
            other_key = other_doc_row.storage_key
            assert storage.exists(stored_key) is True
            assert storage.exists(other_key) is True
            assert len(
                db_session.scalars(
                    select(DocumentChunk).where(DocumentChunk.document_id == doc_id)
                ).all()
            ) >= 1

            # 1. Database commit failure after stage_delete restores both DB record and physical file.
            non_raising_client = TestClient(
                client.app,
                cookies=user_client.cookies,
                raise_server_exceptions=False,
            )
            try:
                with patch.object(
                    Session,
                    "commit",
                    side_effect=SQLAlchemyError("simulated commit failure"),
                ):
                    commit_fail = non_raising_client.delete(
                        f"/api/documents/{doc_id}",
                        headers={"X-CSRF-Token": csrf},
                    )
                assert commit_fail.status_code == 500
            finally:
                non_raising_client.close()

            db_session.expire_all()
            restored_doc = db_session.scalars(
                select(Document).where(Document.id == doc_id)
            ).first()
            assert restored_doc is not None
            assert storage.exists(stored_key) is True
            assert list(tmp_path.rglob("*.deleting-*")) == []
            assert user_client.get(f"/api/documents/{doc_id}/download").content == content

            # 2. Post-commit physical unlink failure must NOT return 200 OK, and other files stay untouched.
            with patch.object(
                storage, "delete", side_effect=StorageDeletionError("unlink failed")
            ):
                post_commit_fail = user_client.delete(
                    f"/api/documents/{doc_id}",
                    headers={"X-CSRF-Token": csrf},
                )
            assert post_commit_fail.status_code == 500
            assert storage.exists(stored_key) is False
            staged_remnants = list(tmp_path.rglob(f"*{doc_id}*.deleting-*"))
            assert len(staged_remnants) == 1
            assert storage.exists(other_key) is True

            # 3. Upload a second doc and delete it cleanly; unrelated tenant's file stays intact.
            up2 = user_client.post(
                "/api/documents",
                files={"file": ("second.txt", b"Second document to delete cleanly.", "text/plain")},
                headers={"X-CSRF-Token": csrf},
            )
            assert up2.status_code == 201
            doc2_id = uuid.UUID(up2.json()["document"]["id"])
            doc2_key = db_session.scalars(
                select(Document.storage_key).where(Document.id == doc2_id)
            ).one()
            assert storage.exists(doc2_key) is True

            ok_del = user_client.delete(
                f"/api/documents/{doc2_id}",
                headers={"X-CSRF-Token": csrf},
            )
            assert ok_del.status_code == 200
            assert storage.exists(doc2_key) is False
            assert list(tmp_path.rglob(f"*{doc2_id}*.deleting-*")) == []

            # Unrelated document and its physical file remain untouched throughout.
            assert storage.exists(other_key) is True
            assert (
                other_client.get(f"/api/documents/{other_doc_id}/download").content
                == other_content
            )
        finally:
            user_client.close()
            other_client.close()
    finally:
        app.dependency_overrides.pop(get_document_storage_dep, None)
        app.dependency_overrides.pop(get_embedding_service_dep, None)


def test_delete_owned_document_skips_storage_when_other_references_exist(
    tmp_path: Path,
) -> None:
    """When another DB document references the same storage key, physical deletion is skipped."""
    from unittest.mock import MagicMock

    from app.services.document_service import delete_owned_document
    from app.services.storage_service import build_storage_key

    storage = LocalFileStorageService(tmp_path)
    org_id = uuid.uuid4()
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    shared_key = build_storage_key(org_id, user_id, doc_id, "txt")
    storage.save(shared_key, b"shared physical content")

    membership = MagicMock(spec=Membership)
    membership.user_id = user_id
    membership.organization_id = org_id

    doc = Document(
        id=doc_id,
        organization_id=org_id,
        owner_id=user_id,
        original_filename="shared.txt",
        storage_key=shared_key,
        file_extension="txt",
        mime_type="text/plain",
        file_size_bytes=23,
        file_hash="b" * 64,
        processing_status=DocumentStatus.COMPLETED.value,
    )
    mock_db = MagicMock(spec=Session)
    mock_db.scalar.return_value = 1

    with (
        patch("app.services.document_service.get_owned_document", return_value=doc),
        patch.object(storage, "stage_delete", wraps=storage.stage_delete) as stage_spy,
        patch.object(storage, "delete", wraps=storage.delete) as delete_spy,
    ):
        delete_owned_document(
            db=mock_db,
            settings=get_settings(),
            membership=membership,
            document_id=doc_id,
            storage_service=storage,
        )

    mock_db.delete.assert_called_once_with(doc)
    mock_db.flush.assert_called_once()
    mock_db.commit.assert_called_once()
    stage_spy.assert_not_called()
    delete_spy.assert_not_called()
    assert storage.exists(shared_key) is True
