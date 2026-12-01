"""Document upload, listing, retrieval, download, deletion, and retry services."""

import logging
import uuid
from typing import BinaryIO

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import bad_request_error, not_found_error
from app.models.document import Document, DocumentStatus
from app.models.membership import Membership
from app.schemas.document import (
    DocumentListResponse,
    DocumentResponse,
    DocumentStatusResponse,
    DocumentUploadResponse,
)
from app.services.file_validation_service import validate_upload
from app.services.storage_service import (
    FileStorageService,
    LocalFileStorageService,
    StorageDeletionError,
    build_storage_key,
)

logger = logging.getLogger(__name__)


def get_storage_service(settings: Settings) -> FileStorageService:
    """Return configured FileStorageService implementation."""
    return LocalFileStorageService(settings.resolved_storage_root)


def get_owned_document(
    db: Session,
    document_id: uuid.UUID,
    membership: Membership,
    for_update: bool = False,
) -> Document:
    """Fetch a document strictly scoped to active organization and owner user."""
    stmt = select(Document).where(
        Document.id == document_id,
        Document.organization_id == membership.organization_id,
        Document.owner_id == membership.user_id,
    )
    if for_update:
        stmt = stmt.with_for_update()

    doc = db.scalars(stmt).first()
    if doc is None:
        raise not_found_error("Document not found.")
    return doc


async def create_uploaded_document(
    db: Session,
    settings: Settings,
    membership: Membership,
    upload: UploadFile,
    storage_service: FileStorageService | None = None,
) -> DocumentUploadResponse:
    """Validate an uploaded document, handle authorized duplicates, and store privately."""
    validated = await validate_upload(upload=upload, settings=settings)

    existing = db.scalars(
        select(Document).where(
            Document.organization_id == membership.organization_id,
            Document.owner_id == membership.user_id,
            Document.file_hash == validated.file_hash,
        )
    ).first()
    if existing is not None:
        return DocumentUploadResponse(
            document=DocumentResponse.model_validate(existing),
            is_duplicate=True,
            message="Identical document already exists in your workspace.",
        )

    storage = storage_service or get_storage_service(settings)
    doc_id = uuid.uuid4()
    storage_key = build_storage_key(
        organization_id=membership.organization_id,
        owner_id=membership.user_id,
        document_id=doc_id,
        file_extension=validated.file_extension,
    )

    storage.save(storage_key, validated.content)
    doc = Document(
        id=doc_id,
        organization_id=membership.organization_id,
        owner_id=membership.user_id,
        original_filename=validated.original_filename,
        storage_key=storage_key,
        file_extension=validated.file_extension,
        mime_type=validated.mime_type,
        file_size_bytes=validated.file_size_bytes,
        file_hash=validated.file_hash,
        processing_status=DocumentStatus.UPLOADED.value,
    )

    try:
        db.add(doc)
        db.commit()
        db.refresh(doc)
    except IntegrityError:
        db.rollback()
        # Clean up orphaned file from concurrent duplicate race
        try:
            storage.delete(storage_key)
        except StorageDeletionError:
            logger.warning("Failed to clean up orphaned duplicate upload file")

        winner = db.scalars(
            select(Document).where(
                Document.organization_id == membership.organization_id,
                Document.owner_id == membership.user_id,
                Document.file_hash == validated.file_hash,
            )
        ).first()
        if winner is not None:
            return DocumentUploadResponse(
                document=DocumentResponse.model_validate(winner),
                is_duplicate=True,
                message="Identical document already exists in your workspace.",
            )
        raise
    except Exception:
        db.rollback()
        try:
            storage.delete(storage_key)
        except StorageDeletionError:
            logger.warning("Failed to clean up orphaned file after DB error")
        raise

    logger.info(
        "Stored document %s for user %s in organization %s (%d bytes)",
        doc.id,
        membership.user_id,
        membership.organization_id,
        doc.file_size_bytes,
    )
    return DocumentUploadResponse(
        document=DocumentResponse.model_validate(doc),
        is_duplicate=False,
        message="Document uploaded and queued for processing.",
    )


def list_owned_documents(
    db: Session,
    membership: Membership,
    limit: int = 50,
    offset: int = 0,
    status_filter: DocumentStatus | None = None,
) -> DocumentListResponse:
    """List documents strictly owned by the user in their active organization."""
    base_filters = [
        Document.organization_id == membership.organization_id,
        Document.owner_id == membership.user_id,
    ]
    if status_filter is not None:
        base_filters.append(Document.processing_status == status_filter.value)

    total = db.scalar(select(func.count(Document.id)).where(*base_filters)) or 0
    rows = list(
        db.scalars(
            select(Document)
            .where(*base_filters)
            .order_by(Document.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return DocumentListResponse(
        items=[DocumentResponse.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_document_details(
    db: Session,
    membership: Membership,
    document_id: uuid.UUID,
) -> DocumentResponse:
    """Return metadata for an owned document."""
    doc = get_owned_document(db=db, document_id=document_id, membership=membership)
    return DocumentResponse.model_validate(doc)


def get_document_status(
    db: Session,
    membership: Membership,
    document_id: uuid.UUID,
) -> DocumentStatusResponse:
    """Return processing status for an owned document."""
    doc = get_owned_document(db=db, document_id=document_id, membership=membership)
    return DocumentStatusResponse.model_validate(doc)


def open_owned_document_stream(
    db: Session,
    settings: Settings,
    membership: Membership,
    document_id: uuid.UUID,
    storage_service: FileStorageService | None = None,
) -> tuple[Document, BinaryIO]:
    """Open a binary stream for downloading the owner's original file."""
    doc = get_owned_document(db=db, document_id=document_id, membership=membership)
    storage = storage_service or get_storage_service(settings)
    if not storage.exists(doc.storage_key):
        raise not_found_error("Original document file is unavailable.")
    return doc, storage.open(doc.storage_key)


def delete_owned_document(
    db: Session,
    settings: Settings,
    membership: Membership,
    document_id: uuid.UUID,
    storage_service: FileStorageService | None = None,
) -> None:
    """Delete an owned document, its chunks/embeddings, and its physical file consistently."""
    doc = get_owned_document(
        db=db, document_id=document_id, membership=membership, for_update=True
    )
    if doc.processing_status == DocumentStatus.PROCESSING.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document is currently processing and cannot be deleted yet.",
        )

    storage = storage_service or get_storage_service(settings)
    storage_key = doc.storage_key

    other_refs = db.scalar(
        select(func.count(Document.id)).where(
            Document.storage_key == storage_key,
            Document.id != doc.id,
        )
    ) or 0

    staged_key: str | None = None
    try:
        db.delete(doc)
        db.flush()
        if other_refs == 0:
            staged_key = storage.stage_delete(storage_key)
        db.commit()
    except StorageDeletionError as exc:
        db.rollback()
        logger.error("Aborted DB deletion for document %s due to storage failure", document_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete stored document file; no records were removed.",
        ) from exc
    except Exception:
        db.rollback()
        if staged_key is not None:
            try:
                storage.restore_staged_delete(staged_key, storage_key)
            except StorageDeletionError:
                logger.exception(
                    "Failed to restore staged file for document %s after DB commit failure",
                    document_id,
                )
        raise

    if staged_key is not None:
        try:
            storage.commit_staged_delete(staged_key)
        except StorageDeletionError as exc:
            logger.error(
                "DB record deleted for document %s, but final physical file cleanup failed",
                document_id,
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to finalize deletion of stored document file; manual cleanup may be required.",
            ) from exc

    logger.info(
        "Deleted document %s for user %s in organization %s",
        document_id,
        membership.user_id,
        membership.organization_id,
    )


def prepare_document_retry(
    db: Session,
    settings: Settings,
    membership: Membership,
    document_id: uuid.UUID,
    storage_service: FileStorageService | None = None,
) -> Document:
    """Validate retry eligibility for a failed document and reset status atomically."""
    doc = get_owned_document(
        db=db, document_id=document_id, membership=membership, for_update=True
    )
    if doc.processing_status == DocumentStatus.PROCESSING.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document is already being processed.",
        )
    if doc.processing_status != DocumentStatus.FAILED.value:
        raise bad_request_error(
            "Only failed documents are eligible for processing retry."
        )

    storage = storage_service or get_storage_service(settings)
    if not storage.exists(doc.storage_key):
        raise not_found_error("Original document file is missing and cannot be retried.")

    doc.processing_status = DocumentStatus.UPLOADED.value
    doc.processing_error_code = None
    doc.processing_error_message = None
    doc.processing_completed_at = None
    db.commit()
    db.refresh(doc)
    return doc
