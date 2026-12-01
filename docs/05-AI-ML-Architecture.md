# AI/ML & Document Ingestion Architecture (Phase 4)

## 1. Ingestion Pipeline

```text
Upload (PDF/TXT) -> Auth + Active Membership -> Multi-Layer Validation -> SHA-256 Hash
  -> Private Storage -> DB Document Record ("uploaded")
  -> Background Worker (Semaphore-bounded):
       "processing" -> Text Extraction -> Text Cleaning -> Chunking
       -> Batch Embedding (384-d) -> Atomic Chunk + Vector Persistence -> "completed"
```

- **Execution Model**: FastAPI `BackgroundTasks` runs synchronous extraction and CPU embedding work in Starlette's threadpool, bounded by `PROCESSING_WORKER_LIMIT` (`2` by default).
- **Limitation**: In-process `BackgroundTasks` jobs are not durable across server restarts; however, processing status (`uploaded`, `processing`, `completed`, `failed`) is stored in PostgreSQL and failed documents retain their original file so owners can trigger `POST /api/documents/{id}/retry`.

---

## 2. Supported Formats & Text Extraction

- **PDF (`application/pdf`)**: Extracted page by page with **PyMuPDF** (`pymupdf`). Preserves 1-indexed page numbers (`page_start`, `page_end`). Rejects corrupt PDFs, encrypted/password-protected PDFs, and scanned PDFs with no embedded text. **OCR is not implemented in Phase 4.**
- **Plain Text (`text/plain`)**: Decoded explicitly as UTF-8 / UTF-8 with BOM (`utf-8-sig`), rejecting binary null bytes and invalid byte sequences. Plain-text chunks keep `page_start = NULL` and `page_end = NULL`.

---

## 3. Text Cleaning & Normalization

Implemented in `backend/app/services/text_cleaning_service.py`:
- Normalizes `\r\n` and `\r` to `\n`.
- Strips NUL and non-printable control characters while preserving `\n`, Unicode, punctuation, numbers, headings, and letter case.
- Collapses excessive horizontal whitespace and 3+ newlines into `\n\n` to preserve paragraph boundaries.
- Document text is treated strictly as untrusted data.

---

## 4. Chunking Strategy

Implemented in `backend/app/services/chunking_service.py`:
- **Strategy**: Configurable character-based, paragraph-aware chunking (`CHUNK_SIZE=1000`, `CHUNK_OVERLAP=150`).
- **Page Metadata**: Chunks are created within individual pages initially so PDF citations point accurately to `page_start`/`page_end`.
- **Edge Cases**: Oversized paragraphs split at word boundaries with overlap; empty chunks are never emitted; sequential `chunk_index` (`0..N-1`) and `character_count` (explicitly character counts, not token counts) are stored.

---

## 5. Embedding Model & Vector Storage

- **Provider Abstraction**: `EmbeddingService` in `backend/app/services/embedding_service.py`.
- **Model**: `sentence-transformers/all-MiniLM-L6-v2` (`EMBEDDING_DIMENSION=384`, `EMBEDDING_DEVICE=cpu`, `EMBEDDING_BATCH_SIZE=32`).
- **Loading & Validation**: Loaded lazily once per process (thread-safe singleton), normalizes embeddings (`normalize_embeddings=True`), and rejects wrong dimensions, empty chunks, `NaN`, or `Inf` values.
- **Storage**: Stored directly in PostgreSQL `document_chunks.embedding` as `pgvector` `vector(384)`.

---

## 6. Semantic Retrieval & Context Selection (Phase 5)

Implemented in `backend/app/services/retrieval_service.py` and `backend/app/services/context_selection_service.py`:

```text
Question -> Validation -> Query Embedding (384-d)
  -> PostgreSQL pgvector cosine_distance (filtered by org_id, owner_id, status='completed')
  -> Similarity Threshold (>= RETRIEVAL_MIN_SIMILARITY) -> Deterministic Ranking
  -> Deduplication (exact & Jaccard >= RAG_DUPLICATE_SIMILARITY_THRESHOLD)
  -> Per-Doc Cap (<= RETRIEVAL_MAX_CHUNKS_PER_DOCUMENT) & Char Budget (<= RAG_MAX_CONTEXT_CHARS)
  -> Structured SelectedEvidence [S1..Sk]
```

- **Authorization Before LLM**: SQL `JOIN` + `WHERE` filters enforce `organization_id`, `owner_id`, and `processing_status = 'completed'` inside PostgreSQL before any chunk reaches Python or an LLM.
- **Similarity Threshold Note**: `RETRIEVAL_MIN_SIMILARITY=0.25` (from `1.0 - cosine_distance` on normalized `all-MiniLM-L6-v2` vectors) is an empirical starting default, not a universal cutoff, and can be tuned via environment configuration without changing code.
- **Limitation (Reranking)**: Uses pgvector cosine ranking plus deterministic deduplication and diversity capping without a separate cross-encoder reranker model.

---

## 7. Prompt Safety, LLM Abstraction, Citations & Abstention (Phase 5)

- **LLM Provider Layer** (`backend/app/services/llm_provider.py`): Abstract `LLMProvider` with HTTP JSON-mode `OpenAICompatibleLLMProvider` (via `httpx`) and deterministic `MockLLMProvider` (restricted from `APP_ENV=production`). Maps timeouts (`504`), auth errors (`502`), rate limits (`503`), missing config (`503`), and malformed structured JSON (`502`) cleanly without leaking credentials.
- **Prompt Injection Defense** (`backend/app/services/prompt_builder_service.py`): System instructions strictly command JSON output (`answer`, `cited_source_ids`, `insufficient_evidence`), treat `<UNTRUSTED_DOCUMENT_EVIDENCE_LIST>` strictly as passive untrusted data, escape tag lookalikes inside evidence/history, and bound prior owner-only conversation turns (`RAG_MAX_HISTORY_MESSAGES`, `RAG_MAX_HISTORY_CHARS`).
- **Citation Validation & Abstention** (`backend/app/services/citation_service.py`): Backend assigns temporary `S1..Sk` IDs, maps LLM-cited IDs back to verified DB chunk/document metadata (preserving real PDF `page_number`/`page_end` and `null` for TXT), strips unknown `[S...]` references, and safely abstains (`no_relevant_documents` or `insufficient_evidence`) whenever no valid citations back the answer.
