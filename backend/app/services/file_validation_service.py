"""Multi-layer validation for uploaded PDF and TXT documents."""

import asyncio
import hashlib
import re
from dataclasses import dataclass
from pathlib import PurePosixPath, PureWindowsPath

from fastapi import HTTPException, UploadFile, status

from app.core.config import Settings
from app.services.text_extraction_service import (
    TextExtractionError,
    extract_text_from_bytes,
)

_ALLOWED_MIME_BY_EXTENSION: dict[str, set[str]] = {
    "pdf": {"application/pdf", "application/x-pdf"},
    "txt": {"text/plain"},
}

_READ_CHUNK_BYTES = 64 * 1024
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")


@dataclass(frozen=True)
class ValidatedUpload:
    """Validated file bytes, metadata, and SHA-256 hash."""

    original_filename: str
    file_extension: str
    mime_type: str
    file_size_bytes: int
    file_hash: str
    content: bytes


def sanitize_filename(raw_filename: str | None) -> str:
    """Sanitize a user-supplied filename for safe display only."""
    if not raw_filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename is required.",
        )

    # Strip Windows and POSIX directory components before sanitizing characters
    base = PureWindowsPath(raw_filename).name
    base = PurePosixPath(base).name
    base = base.replace("\x00", "").strip()
    cleaned = _SAFE_FILENAME_RE.sub("_", base).strip(". ")
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename.",
        )
    return cleaned[:255]


def _extract_extension(filename: str) -> str:
    if "." not in filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .pdf and .txt files are supported.",
        )
    ext = filename.rsplit(".", 1)[1].lower()
    if ext not in _ALLOWED_MIME_BY_EXTENSION:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file extension. Only .pdf and .txt files are supported.",
        )
    return ext


def _validate_declared_mime(content_type: str | None, extension: str) -> str:
    if not content_type:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Content-Type header is required for uploaded files.",
        )
    normalized_mime = content_type.split(";", 1)[0].strip().lower()
    allowed = _ALLOWED_MIME_BY_EXTENSION[extension]
    if normalized_mime not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Declared MIME type does not match the file extension.",
        )
    return "application/pdf" if extension == "pdf" else "text/plain"


async def read_bounded_upload(
    upload: UploadFile, max_bytes: int
) -> bytes:
    """Read uploaded file incrementally up to max_bytes without unbounded buffering."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(_READ_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"Uploaded file exceeds the maximum limit of {max_bytes // (1024 * 1024)} MB.",
            )
        chunks.append(chunk)

    if total == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    return b"".join(chunks)


async def validate_upload(
    upload: UploadFile,
    settings: Settings,
) -> ValidatedUpload:
    """Validate filename, extension, MIME type, size, signature, and extractability."""
    safe_name = sanitize_filename(upload.filename)
    extension = _extract_extension(safe_name)
    canonical_mime = _validate_declared_mime(upload.content_type, extension)
    data = await read_bounded_upload(upload, settings.max_upload_size_bytes)

    if extension == "pdf":
        if not data[:16].lstrip().startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File content does not match a valid PDF signature.",
            )

    try:
        await asyncio.to_thread(
            extract_text_from_bytes,
            data=data,
            file_extension=extension,
            max_pdf_pages=settings.max_pdf_pages,
        )
    except TextExtractionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=exc.safe_message,
        ) from exc

    file_hash = hashlib.sha256(data).hexdigest()
    return ValidatedUpload(
        original_filename=safe_name,
        file_extension=extension,
        mime_type=canonical_mime,
        file_size_bytes=len(data),
        file_hash=file_hash,
        content=data,
    )
