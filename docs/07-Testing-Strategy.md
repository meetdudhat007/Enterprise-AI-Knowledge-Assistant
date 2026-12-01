# Testing Strategy

## 1. Isolated Test Database Safety

Integration tests use a dedicated PostgreSQL `_test` database (`TEST_DATABASE_URL`, e.g., `enterprise_ai_knowledge_test`) and **never** touch the development database (`enterprise_ai_knowledge`).

Safety guards in `backend/tests/db_safety.py` and `backend/tests/conftest.py` enforce:
- `APP_ENV=production` aborts test setup.
- Test database name must end with `_test` and must differ from the development database name regardless of host/port.
- Empty `TEST_DATABASE_URL` values are rejected without fallback.
- `TEST_DATABASE_ALLOW_TRUNCATE=true` is required before Alembic migrations or `TRUNCATE` run.
- Each HTTP request in `TestClient` uses an isolated per-request database session matching production `get_db()` behavior.

---

## 2. Test Layers

1. **Unit Tests (Fast, No External Model/DB Required)**:
   - Configuration validation (`test_config.py`, `test_document_validation_and_storage.py`)
   - Test DB safety guards (`test_db_safety.py`)
   - Argon2id password hashing & token helpers (`test_security.py`)
   - Text extraction, cleaning, and chunking (`test_extraction_cleaning_chunking.py`)
   - Embedding vector validation & error handling (`test_embeddings.py`)
2. **Real PostgreSQL + Alembic Integration Tests**:
   - Schema constraints, composite FKs, unique indexes, and ORM relationships (`test_models.py`)
   - Auth lifecycle, CSRF enforcement, RBAC, tenant isolation, and invitations (`test_auth_api.py`, `test_csrf.py`, `test_rbac_and_isolation.py`, `test_invitations.py`)
   - Document API lifecycle, duplicate policy, retry idempotency, failure rollback, and cross-org/admin isolation using a deterministic `FakeEmbeddingService` (`test_documents_api_and_security.py`)
3. **Real Embedding Model & End-to-End Tests**:
   - `test_real_sentence_transformer_all_minilm_l6_v2` (`test_embeddings.py`): Loads real `all-MiniLM-L6-v2` on CPU and verifies 384-d unit vectors.
   - `test_end_to_end_real_pdf_ingestion_with_real_embedding_model` (`test_documents_api_and_security.py`): Uploads a real multi-page PDF, extracts with PyMuPDF, chunks, embeds with real `all-MiniLM-L6-v2`, persists `vector(384)` rows in PostgreSQL, downloads original PDF bytes, and deletes everything.

---

## 3. Execution Commands (Windows PowerShell)

```powershell
$env:APP_ENV = "development"
$env:TEST_DATABASE_URL = "postgresql+psycopg://eaka_user:eaka_local_dev_password@127.0.0.1:5432/enterprise_ai_knowledge_test"
$env:TEST_DATABASE_ALLOW_TRUNCATE = "true"
$env:HF_HUB_DISABLE_XET = "1"
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

Frontend checks:

```powershell
cd frontend
npm.cmd run typecheck
npm.cmd run build
```
