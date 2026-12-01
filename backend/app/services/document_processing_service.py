"""Document ingestion pipeline: extraction, cleaning, chunking, embedding, and vector persistence."""

import logging
import threading
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.core.security import utcnow
from app.models.document import Document, DocumentStatus
from app.models.document_chunk import DocumentChunk
from app.services.chunking_service import chunk_extracted_pages
from app.services.embedding_service import (
    EmbeddingGenerationError,
    EmbeddingService,
    get_embedding_service,
)
from app.services.storage_service import FileStorageService, StorageError
from app.services.text_extraction_service import (
    TextExtractionError,
    extract_text_from_bytes,
)

logger = logging.getLogger(__name__)

_semaphore_lock = threading.Lock()
_worker_semaphore: threading.BoundedSemaphore | None = None
_worker_semaphore_limit: int | None = None


def _get_worker_semaphore(limit: int) -> threading.BoundedSemaphore:
    """Bound concurrent in-process ingestion jobs to control memory usage."""
    global _worker_semaphore, _worker_semaphore_limit
    with _semaphore_lock:
        if _worker_semaphore is None or _worker_semaphore_limit != limit:
            _worker_semaphore = threading.BoundedSemaphore(value=limit)
            _worker_semaphore_limit = limit
        return _worker_semaphore


def _mark_document_failed(
    session_factory: sessionmaker,
    document_id: uuid.UUID,
    error_code: str,
    safe_message: str,
) -> None:
    """Clean up incomplete chunks and record a safe failure state."""
    with session_factory() as db:
        try:
            db.execute(
                delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
            )
            doc = db.scalars(
                select(Document).where(Document.id == document_id).with_for_update()
            ).first()
            if doc is not None:
                doc.processing_status = DocumentStatus.FAILED.value
                doc.processing_error_code = error_code[:64]
                doc.processing_error_message = safe_message[:500]
                doc.chunk_count = 0
                doc.processing_completed_at = utcnow()
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("Failed to persist failure state for document %s", document_id)


def process_document_by_id(
    document_id: uuid.UUID,
    session_factory: sessionmaker,
    storage_service: FileStorageService,
    settings: Settings,
    embedding_service: EmbeddingService | None = None,
) -> None:
    """Execute the complete document ingestion pipeline safely and idempotently."""
    semaphore = _get_worker_semaphore(settings.processing_worker_limit)
    with semaphore:
        storage_key: str | None = None
        file_extension: str | None = None
        organization_id: uuid.UUID | None = None
        owner_id: uuid.UUID | None = None

        # Step 1: Atomically claim document for processing
        with session_factory() as db:
            doc = db.scalars(
                select(Document).where(Document.id == document_id).with_for_update()
            ).first()
            if doc is None:
                logger.warning("Skipping processing: document %s not found", document_id)
                return
            if doc.processing_status not in (
                DocumentStatus.UPLOADED.value,
                DocumentStatus.FAILED.value,
            ):
                logger.info(
                    "Skipping processing for document %s in status=%s",
                    document_id,
                    doc.processing_status,
                )
                return

            doc.processing_status = DocumentStatus.PROCESSING.value
            doc.processing_started_at = utcnow()
            doc.processing_completed_at = None
            doc.processing_error_code = None
            doc.processing_error_message = None
            storage_key = doc.storage_key
            file_extension = doc.file_extension
            organization_id = doc.organization_id
            owner_id = doc.owner_id
            db.commit()

        # Step 2: Read, extract, clean, chunk, and embed outside DB locks
        try:
            with storage_service.open(storage_key) as stream:
                raw_bytes = stream.read()

            extraction = extract_text_from_bytes(
                data=raw_bytes,
                file_extension=file_extension,
                max_pdf_pages=settings.max_pdf_pages,
            )
            chunks = chunk_extracted_pages(
                pages=extraction.pages,
                chunk_size=settings.chunk_size,
                chunk_overlap=settings.chunk_overlap,
            )
            if not chunks:
                raise TextExtractionError(
                    "NO_EXTRACTABLE_TEXT",
                    "Document produced no non-empty text chunks.",
                )

            embedder = embedding_service or get_embedding_service(settings)
            vectors = embedder.embed_texts([c.content for c in chunks])
            if len(vectors) != len(chunks):
                raise EmbeddingGenerationError(
                    "Embedding count did not match generated chunk count."
                )

            # Step 3: Atomically replace any prior chunks and persist vectors
            with session_factory() as db:
                doc = db.scalars(
                    select(Document).where(Document.id == document_id).with_for_update()
                ).first()
                if doc is None:
                    logger.warning(
                        "Document %s was removed before chunk persistence", document_id
                    )
                    return

                db.execute(
                    delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
                )

                chunk_models = [
                    DocumentChunk(
                        document_id=document_id,
                        organization_id=organization_id,
                        owner_id=owner_id,
                        chunk_index=chunk.chunk_index,
                        content=chunk.content,
                        page_start=chunk.page_start,
                        page_end=chunk.page_end,
                        character_count=chunk.character_count,
                        embedding=vector,
                        embedding_model=embedder.model_name,
                    )
                    for chunk, vector in zip(chunks, vectors, strict=True)
                ]
                db.add_all(chunk_models)

                doc.processing_status = DocumentStatus.COMPLETED.value
                doc.page_count = extraction.page_count
                doc.chunk_count = len(chunk_models)
                doc.embedding_model = embedder.model_name
                doc.processing_error_code = None
                doc.processing_error_message = None
                doc.processing_completed_at = utcnow()
                db.commit()

            logger.info(
                "Processed document %s (%d chunks, model=%s)",
                document_id,
                len(chunks),
                embedder.model_name,
            )
        except TextExtractionError as exc:
            logger.warning(
                "Extraction failed for document %s (%s)", document_id, exc.code
            )
            _mark_document_failed(session_factory, document_id, exc.code, exc.safe_message)
        except EmbeddingGenerationError as exc:
            logger.warning("Embedding failed for document %s", document_id)
            _mark_document_failed(
                session_factory,
                document_id,
                "EMBEDDING_FAILED",
                str(exc) or "Embedding generation failed.",
            )
        except (FileNotFoundError, StorageError):
            logger.warning("Storage read failed for document %s", document_id)
            _mark_document_failed(
                session_factory,
                document_id,
                "STORAGE_READ_FAILED",
                "Stored document could not be read for processing.",
            )
        except Exception:
            logger.exception("Unexpected processing failure for document %s", document_id)
            _mark_document_failed(
                session_factory,
                document_id,
                "PROCESSING_ERROR",
                "Document processing failed due to an internal error.",
            )
