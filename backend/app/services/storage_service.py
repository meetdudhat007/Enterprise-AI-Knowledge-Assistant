"""Private document storage abstraction and local filesystem implementation."""

import os
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import BinaryIO


class StorageError(Exception):
    """Base error for document storage operations."""


class StorageDeletionError(StorageError):
    """Raised when a stored physical file cannot be deleted safely."""


class FileStorageService(ABC):
    """Storage abstraction allowing future migration to object storage."""

    @abstractmethod
    def save(self, storage_key: str, content: bytes) -> str:
        """Persist raw bytes under storage_key and return the key."""

    @abstractmethod
    def open(self, storage_key: str) -> BinaryIO:
        """Open a stored document for binary reading."""

    @abstractmethod
    def delete(self, storage_key: str) -> None:
        """Delete the stored file for storage_key, raising on failure."""

    @abstractmethod
    def exists(self, storage_key: str) -> bool:
        """Return True if a file exists at storage_key."""

    def stage_delete(self, storage_key: str) -> str | None:
        """Prepare a reversible deletion and return a staging token, if any."""
        return storage_key if self.exists(storage_key) else None

    def restore_staged_delete(self, staged_key: str, target_key: str) -> None:
        """Restore a file from a staged deletion back to target_key."""
        return

    def commit_staged_delete(self, staged_key: str) -> None:
        """Finalize a staged deletion after database commit."""
        self.delete(staged_key)


def build_storage_key(
    organization_id: uuid.UUID,
    owner_id: uuid.UUID,
    document_id: uuid.UUID,
    file_extension: str,
) -> str:
    """Generate an independent relative storage key free of user-supplied filenames."""
    clean_ext = file_extension.strip().lower().lstrip(".")
    if clean_ext not in {"pdf", "txt"}:
        raise ValueError("Unsupported file extension for storage key.")
    return f"{organization_id}/{owner_id}/{document_id}.{clean_ext}"


class LocalFileStorageService(FileStorageService):
    """Local filesystem storage bounded strictly inside a configured root directory."""

    def __init__(self, root_dir: Path) -> None:
        self.root = root_dir.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve_safe_path(self, storage_key: str) -> Path:
        if not storage_key or "\x00" in storage_key:
            raise StorageError("Invalid storage key.")
        rel = Path(storage_key)
        if rel.is_absolute() or ".." in rel.parts or rel.drive:
            raise StorageError("Storage key path traversal is forbidden.")
        candidate = (self.root / rel).resolve()
        if not candidate.is_relative_to(self.root) or candidate == self.root:
            raise StorageError("Resolved path escapes configured storage root.")
        return candidate

    def save(self, storage_key: str, content: bytes) -> str:
        target = self._resolve_safe_path(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        temp_path = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
        try:
            with open(temp_path, "wb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, target)
        except OSError as exc:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)
            raise StorageError("Failed to write document to storage.") from exc
        return storage_key

    def open(self, storage_key: str) -> BinaryIO:
        target = self._resolve_safe_path(storage_key)
        if not target.is_file():
            raise FileNotFoundError("Stored document could not be located.")
        return open(target, "rb")

    def delete(self, storage_key: str) -> None:
        target = self._resolve_safe_path(storage_key)
        if not target.exists():
            return
        try:
            target.unlink()
        except OSError as exc:
            raise StorageDeletionError(
                "Physical file deletion failed; manual cleanup may be required."
            ) from exc

    def exists(self, storage_key: str) -> bool:
        target = self._resolve_safe_path(storage_key)
        return target.is_file()

    def stage_delete(self, storage_key: str) -> str | None:
        target = self._resolve_safe_path(storage_key)
        if not target.exists():
            return None
        staged_key = f"{storage_key}.deleting-{uuid.uuid4().hex}"
        staged_path = self._resolve_safe_path(staged_key)
        try:
            os.replace(target, staged_path)
        except OSError as exc:
            raise StorageDeletionError(
                "Physical file deletion failed; manual cleanup may be required."
            ) from exc
        return staged_key

    def restore_staged_delete(self, staged_key: str, target_key: str) -> None:
        staged_path = self._resolve_safe_path(staged_key)
        if not staged_path.exists():
            return
        target_path = self._resolve_safe_path(target_key)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.replace(staged_path, target_path)
        except OSError as exc:
            raise StorageDeletionError(
                "Failed to restore staged document file after rollback."
            ) from exc

    def commit_staged_delete(self, staged_key: str) -> None:
        self.delete(staged_key)
