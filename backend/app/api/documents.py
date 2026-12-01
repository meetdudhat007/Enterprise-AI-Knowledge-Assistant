"""Private document upload, listing, download, retry, status, and deletion routes."""

import uuid

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.database.connection import get_db
from app.dependencies.auth import verify_csrf_token
from app.dependencies.permissions import get_current_membership
from app.models.document import DocumentStatus
from app.models.membership import Membership
from app.models.user_session import UserSession
from app.schemas.auth import MessageResponse
from app.schemas.document import (
    DocumentListResponse,
    DocumentResponse,
    DocumentStatusResponse,
    DocumentUploadResponse,
)
from app.services import document_service
from app.services.document_processing_service import process_document_by_id
from app.services.embedding_service import EmbeddingService, get_embedding_service
from app.services.storage_service import FileStorageService

router = APIRouter(prefix="/documents", tags=["Documents"])


def get_document_storage_dep(
    settings: Settings = Depends(get_settings),
) -> FileStorageService:
    """Dependency providing configured document storage backend."""
    return document_service.get_storage_service(settings)


def get_embedding_service_dep(
    settings: Settings = Depends(get_settings),
) -> EmbeddingService:
    """Dependency providing process-cached embedding service."""
    return get_embedding_service(settings)


def _session_factory_from_db(db: Session) -> sessionmaker:
    return sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=db.get_bind(),
        future=True,
    )


def _safe_content_disposition(filename: str) -> str:
    safe_name = filename.replace('"', "").replace("\r", "").replace("\n", "")
    return f'attachment; filename="{safe_name}"'


def _iter_file_stream(file_obj, chunk_size: int = 64 * 1024):
    try:
        while True:
            chunk = file_obj.read(chunk_size)
            if not chunk:
                break
            yield chunk
    finally:
        file_obj.close()


@router.post(
    "",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a private PDF or TXT document",
    description=(
        "Requires an authenticated session cookie, active organization membership, and "
        "`X-CSRF-Token` header. Validates PDF/TXT content, enforces the upload size limit, "
        "stores the file privately, and triggers asynchronous ingestion."
    ),
)
async def upload_document(
    background_tasks: BackgroundTasks,
    response: Response,
    file: UploadFile = File(...),
    _csrf_session: UserSession = Depends(verify_csrf_token),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    storage_service: FileStorageService = Depends(get_document_storage_dep),
    embedding_service: EmbeddingService = Depends(get_embedding_service_dep),
) -> DocumentUploadResponse:
    """Upload a private PDF or TXT document and start ingestion."""
    result = await document_service.create_uploaded_document(
        db=db,
        settings=settings,
        membership=membership,
        upload=file,
        storage_service=storage_service,
    )
    if result.is_duplicate:
        response.status_code = status.HTTP_200_OK
        return result

    session_factory = _session_factory_from_db(db)
    background_tasks.add_task(
        process_document_by_id,
        result.document.id,
        session_factory,
        storage_service,
        settings,
        embedding_service,
    )
    return result


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List own documents in the active organization",
    description="Returns paginated metadata for documents owned by the authenticated user in the active organization.",
)
def list_documents(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    processing_status: DocumentStatus | None = Query(default=None),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    """List only the current user's documents in the active organization."""
    return document_service.list_owned_documents(
        db=db,
        membership=membership,
        limit=limit,
        offset=offset,
        status_filter=processing_status,
    )


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
    summary="Get document details",
    description="Owner-only access within the active organization. Never returns storage paths or raw embeddings.",
)
def get_document(
    document_id: uuid.UUID,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Return metadata for an owned document."""
    return document_service.get_document_details(
        db=db, membership=membership, document_id=document_id
    )


@router.get(
    "/{document_id}/status",
    response_model=DocumentStatusResponse,
    summary="Get document processing status",
    description="Owner-only access within the active organization.",
)
def get_document_status(
    document_id: uuid.UUID,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
) -> DocumentStatusResponse:
    """Return processing status and safe error details for an owned document."""
    return document_service.get_document_status(
        db=db, membership=membership, document_id=document_id
    )


@router.get(
    "/{document_id}/download",
    summary="Download original document",
    description="Owner-only streaming download of the original uploaded file.",
)
def download_document(
    document_id: uuid.UUID,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    storage_service: FileStorageService = Depends(get_document_storage_dep),
) -> StreamingResponse:
    """Stream the original uploaded file to its authorized owner."""
    doc, stream = document_service.open_owned_document_stream(
        db=db,
        settings=settings,
        membership=membership,
        document_id=document_id,
        storage_service=storage_service,
    )
    return StreamingResponse(
        _iter_file_stream(stream),
        media_type=doc.mime_type,
        headers={
            "Content-Disposition": _safe_content_disposition(doc.original_filename),
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post(
    "/{document_id}/retry",
    response_model=DocumentResponse,
    summary="Retry failed document processing",
    description="Owner-only (`X-CSRF-Token` required). Requeues processing for a failed document.",
)
def retry_document_processing(
    document_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    _csrf_session: UserSession = Depends(verify_csrf_token),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    storage_service: FileStorageService = Depends(get_document_storage_dep),
    embedding_service: EmbeddingService = Depends(get_embedding_service_dep),
) -> DocumentResponse:
    """Retry ingestion for a failed document owned by the current user."""
    doc = document_service.prepare_document_retry(
        db=db,
        settings=settings,
        membership=membership,
        document_id=document_id,
        storage_service=storage_service,
    )
    session_factory = _session_factory_from_db(db)
    background_tasks.add_task(
        process_document_by_id,
        doc.id,
        session_factory,
        storage_service,
        settings,
        embedding_service,
    )
    return DocumentResponse.model_validate(doc)


@router.delete(
    "/{document_id}",
    response_model=MessageResponse,
    summary="Delete document, chunks, embeddings, and stored file",
    description="Owner-only (`X-CSRF-Token` required). Removes all database records and the stored file.",
)
def delete_document(
    document_id: uuid.UUID,
    _csrf_session: UserSession = Depends(verify_csrf_token),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    storage_service: FileStorageService = Depends(get_document_storage_dep),
) -> MessageResponse:
    """Delete an owned document and all associated chunks, embeddings, and storage."""
    document_service.delete_owned_document(
        db=db,
        settings=settings,
        membership=membership,
        document_id=document_id,
        storage_service=storage_service,
    )
    return MessageResponse(message="Document deleted successfully.")
