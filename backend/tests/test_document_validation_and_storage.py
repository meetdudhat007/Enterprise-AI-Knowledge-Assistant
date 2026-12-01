"""Tests for Phase 4 configuration bounds, upload validation, and local storage."""

import asyncio
import io
import threading
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import HTTPException, UploadFile
from pydantic import ValidationError
from starlette.datastructures import Headers

from app.core.config import Settings
from app.services.file_validation_service import sanitize_filename, validate_upload
from app.services.storage_service import (
    LocalFileStorageService,
    StorageDeletionError,
    StorageError,
    build_storage_key,
)


def _test_settings(tmp_path: Path, max_upload_mb: int = 20) -> Settings:
    return Settings(
        _env_file=None,
        postgres_password="test-password",
        document_storage_root=str(tmp_path),
        max_upload_size_mb=max_upload_mb,
    )


def _make_upload(filename: str, content: bytes, content_type: str) -> UploadFile:
    return UploadFile(
        file=io.BytesIO(content),
        filename=filename,
        headers=Headers({"content-type": content_type}),
    )


def test_phase4_settings_validation() -> None:
    """Reject invalid upload limits, chunk sizes, overlaps, and storage root."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, postgres_password="pw", max_upload_size_mb=0)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, postgres_password="pw", chunk_size=0)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, postgres_password="pw", chunk_size=500, chunk_overlap=500)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, postgres_password="pw", document_storage_root="   ")


def test_sanitize_filename_prevents_path_traversal() -> None:
    """Path traversal prefixes and control chars are stripped safely."""
    assert sanitize_filename("../../secret/report.pdf") == "report.pdf"
    assert sanitize_filename("C:\\Users\\evil\\notes.txt") == "notes.txt"
    with pytest.raises(HTTPException) as exc:
        sanitize_filename("...")
    assert exc.value.status_code == 400


def test_local_storage_abstraction_and_traversal_guards(tmp_path: Path) -> None:
    """Save, read, check existence, delete, and block path-escaping keys."""
    storage = LocalFileStorageService(tmp_path)
    key = build_storage_key(uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), "txt")
    storage.save(key, b"hello world")

    assert storage.exists(key) is True
    with storage.open(key) as stream:
        assert stream.read() == b"hello world"

    storage.delete(key)
    assert storage.exists(key) is False

    for bad_key in ("../outside.txt", "/abs/path.txt", "a/../../b.txt", ""):
        with pytest.raises(StorageError):
            storage.save(bad_key, b"x")

    # Simulate physical deletion failure -> must raise StorageDeletionError
    key2 = build_storage_key(uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), "txt")
    storage.save(key2, b"keep")
    with patch.object(Path, "unlink", side_effect=OSError("Permission denied")):
        with pytest.raises(StorageDeletionError):
            storage.delete(key2)


@pytest.mark.anyio
async def test_upload_validation_rejects_invalid_files(tmp_path: Path) -> None:
    """Reject unsupported extensions, MIME spoofing, invalid PDFs, empty, and oversized files."""
    cfg = _test_settings(tmp_path, max_upload_mb=1)

    # Unsupported extension
    with pytest.raises(HTTPException) as exc1:
        await validate_upload(
            _make_upload("deck.docx", b"hello", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
            cfg,
        )
    assert exc1.value.status_code == 400

    # MIME spoofing (.pdf declared as text/plain)
    with pytest.raises(HTTPException) as exc2:
        await validate_upload(
            _make_upload("doc.pdf", b"%PDF-1.4 fake", "text/plain"),
            cfg,
        )
    assert exc2.value.status_code == 400

    # Invalid PDF signature
    with pytest.raises(HTTPException) as exc3:
        await validate_upload(
            _make_upload("spoof.pdf", b"not actually a pdf", "application/pdf"),
            cfg,
        )
    assert exc3.value.status_code == 400

    # Corrupt PDF with valid header
    with pytest.raises(HTTPException) as exc4:
        await validate_upload(
            _make_upload("corrupt.pdf", b"%PDF-1.7\ngarbage-bytes", "application/pdf"),
            cfg,
        )
    assert exc4.value.status_code == 400

    # Empty file
    with pytest.raises(HTTPException) as exc5:
        await validate_upload(
            _make_upload("empty.txt", b"", "text/plain"),
            cfg,
        )
    assert exc5.value.status_code == 400

    # Oversized file (> 1 MB)
    oversized = b"a" * (1024 * 1024 + 10)
    with pytest.raises(HTTPException) as exc6:
        await validate_upload(
            _make_upload("huge.txt", oversized, "text/plain"),
            cfg,
        )
    assert exc6.value.status_code == 413


def test_local_storage_staged_delete_restore_and_commit(tmp_path: Path) -> None:
    """Staged deletion can restore on rollback, commit unlink on success, and fail safely."""
    storage = LocalFileStorageService(tmp_path)
    key = build_storage_key(uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), "txt")
    storage.save(key, b"reversible content")

    staged_key = storage.stage_delete(key)
    assert staged_key is not None
    assert storage.exists(key) is False
    assert storage.exists(staged_key) is True

    # Rollback compensation restores the original file atomically.
    storage.restore_staged_delete(staged_key, key)
    assert storage.exists(key) is True
    assert storage.exists(staged_key) is False
    with storage.open(key) as handle:
        assert handle.read() == b"reversible content"

    # Re-stage and commit finalizes removal cleanly.
    staged_key_2 = storage.stage_delete(key)
    assert staged_key_2 is not None
    storage.commit_staged_delete(staged_key_2)
    assert storage.exists(key) is False
    assert storage.exists(staged_key_2) is False
    assert list(tmp_path.rglob("*.deleting-*")) == []

    # OS error during stage_delete preserves original file and raises StorageDeletionError.
    key_err = build_storage_key(uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), "txt")
    storage.save(key_err, b"keep intact")
    with patch("app.services.storage_service.os.replace", side_effect=OSError("locked")):
        with pytest.raises(StorageDeletionError):
            storage.stage_delete(key_err)
    assert storage.exists(key_err) is True


@pytest.mark.anyio
async def test_validate_upload_offloads_extraction_to_worker_thread(
    tmp_path: Path,
) -> None:
    """Upload validation offloads CPU-bound extraction off the event loop and runs once."""
    from app.services import file_validation_service
    from app.services.text_extraction_service import extract_text_from_bytes

    cfg = _test_settings(tmp_path)
    event_loop_thread_id = threading.get_ident()
    observed_thread_ids: list[int] = []

    def _tracked_extract(*args, **kwargs):
        observed_thread_ids.append(threading.get_ident())
        return extract_text_from_bytes(*args, **kwargs)

    with patch.object(
        file_validation_service,
        "extract_text_from_bytes",
        side_effect=_tracked_extract,
    ):
        validated = await validate_upload(
            _make_upload("async_note.txt", b"Non-blocking extraction check.", "text/plain"),
            cfg,
        )

    assert len(observed_thread_ids) == 1
    assert observed_thread_ids[0] != event_loop_thread_id
    assert validated.original_filename == "async_note.txt"

    # Error handling remains intact across thread boundaries.
    observed_thread_ids.clear()
    with patch.object(
        file_validation_service,
        "extract_text_from_bytes",
        side_effect=_tracked_extract,
    ):
        with pytest.raises(HTTPException) as exc:
            await validate_upload(
                _make_upload("bad.pdf", b"%PDF-1.7\nnot-a-valid-pdf", "application/pdf"),
                cfg,
            )
    assert exc.value.status_code == 400
    assert len(observed_thread_ids) == 1
    assert observed_thread_ids[0] != event_loop_thread_id

    # Keep asyncio loop responsiveness verified trivially alongside threaded offload.
    await asyncio.sleep(0)
