"""Tests for Phase 4 configuration bounds, upload validation, and local storage."""

import io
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
