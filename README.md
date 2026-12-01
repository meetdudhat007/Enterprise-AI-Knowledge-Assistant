# Enterprise AI Knowledge Assistant

A multi-user enterprise AI Knowledge Assistant built as a **modular monolith**.

## Problem Statement

Organizations store critical knowledge across scattered internal PDF and text documents, making it slow for employees to find accurate answers. At the same time, enterprise teams require strict organization-level isolation and private-by-default document access—meaning unauthorized document chunks must never leak across workspaces or into LLM prompts.

This project allows employees to belong to one or more organizations, upload private PDF/TXT documents, process them into chunks and `pgvector` embeddings, and (in Phase 5) ask natural-language questions with cited, organization-isolated answers.

## Current Development Phase

**Phase 4: Document Management, Ingestion, Chunking, Embeddings & Vector Storage (Verified)**

Implemented in the repository:
- **Phase 2 Foundation**: Modular monolith layout, Docker Compose PostgreSQL 16 + `pgvector` (`0.8.7`), FastAPI health endpoints, and React + TypeScript + Vite dashboard.
- **Phase 3 Identity & RBAC**: Alembic migrations, Argon2id password hashing, opaque database-backed `HttpOnly` cookie sessions, `X-CSRF-Token` protection, multi-organization memberships, RBAC (`organization_admin`, `member`), and single-use invitations.
- **Phase 4 Document Ingestion**:
  - Private-by-default PDF (`.pdf`) and UTF-8 TXT (`.txt`) upload with multi-layer validation (extension, MIME, `%PDF-` signature, 20 MB bounded read, PyMuPDF/UTF-8 parsing, encrypted/scanned PDF rejection).
  - Storage abstraction (`FileStorageService` / `LocalFileStorageService`) saving files privately outside `frontend/` with independent UUID keys and path-traversal protection.
  - PyMuPDF page-preserving extraction, non-destructive text cleaning, paragraph-aware overlapping chunking (`1000` chars, `150` overlap), local CPU embeddings via `sentence-transformers/all-MiniLM-L6-v2` (`384` dimensions), and `pgvector` storage in `document_chunks`.
  - Owner-only REST endpoints (`/api/documents*`) for upload, listing, status, download, retry, and consistent deletion, plus a minimal React document management panel when an active session is present.

> **Note:** OCR, RAG retrieval, LLM question answering, citations, and AI chat history are **not yet implemented** and belong to Phase 5+.

---

## Technology Stack

- **Backend**: Python 3.12, FastAPI, Uvicorn, Pydantic v2 & Pydantic Settings, SQLAlchemy 2.0.x, Psycopg 3, Alembic, Argon2id (`argon2-cffi`), `email-validator`, `python-multipart`, PyMuPDF (`pymupdf`), `pgvector`, `sentence-transformers` (`all-MiniLM-L6-v2`), Pytest, HTTPX
- **Frontend**: React 18, TypeScript, Vite, Vitest
- **Database & Infrastructure**: PostgreSQL 16, `pgvector` (`0.8.7`), Docker Desktop, Docker Compose v2, WSL2, Git, GitHub

---

## Project Structure

```text
Enterprise-AI-Knowledge-Assistant/
├── backend/
│   ├── alembic/
│   │   ├── versions/
│   │   │   ├── c5767214031a_create_phase_3_auth_and_organization_.py
│   │   │   └── cdb9e6056b37_create_phase_4_documents_and_document_.py
│   │   ├── env.py
│   │   └── script.py.mako
│   ├── app/
│   │   ├── api/
│   │   │   ├── auth.py
│   │   │   ├── documents.py
│   │   │   ├── health.py
│   │   │   └── organizations.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── cookies.py
│   │   │   ├── exceptions.py
│   │   │   └── security.py
│   │   ├── database/
│   │   │   └── connection.py
│   │   ├── dependencies/
│   │   │   ├── auth.py
│   │   │   └── permissions.py
│   │   ├── models/
│   │   │   ├── document.py
│   │   │   ├── document_chunk.py
│   │   │   ├── membership.py
│   │   │   ├── organization.py
│   │   │   ├── organization_invitation.py
│   │   │   ├── user.py
│   │   │   └── user_session.py
│   │   ├── schemas/
│   │   │   ├── auth.py
│   │   │   ├── document.py
│   │   │   ├── invitation.py
│   │   │   ├── membership.py
│   │   │   ├── organization.py
│   │   │   └── user.py
│   │   ├── services/
│   │   │   ├── auth_service.py
│   │   │   ├── chunking_service.py
│   │   │   ├── document_processing_service.py
│   │   │   ├── document_service.py
│   │   │   ├── embedding_service.py
│   │   │   ├── file_validation_service.py
│   │   │   ├── invitation_service.py
│   │   │   ├── organization_service.py
│   │   │   ├── storage_service.py
│   │   │   ├── text_cleaning_service.py
│   │   │   └── text_extraction_service.py
│   │   └── main.py
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── db_safety.py
│   │   ├── test_auth_api.py
│   │   ├── test_config.py
│   │   ├── test_csrf.py
│   │   ├── test_db_safety.py
│   │   ├── test_document_validation_and_storage.py
│   │   ├── test_documents_api_and_security.py
│   │   ├── test_embeddings.py
│   │   ├── test_extraction_cleaning_chunking.py
│   │   ├── test_health.py
│   │   ├── test_invitations.py
│   │   ├── test_models.py
│   │   ├── test_rbac_and_isolation.py
│   │   └── test_security.py
│   ├── alembic.ini
│   └── pyproject.toml
├── docs/
│   ├── 03-Database-Design.md
│   ├── 04-API-Documentation.md
│   ├── 05-AI-ML-Architecture.md
│   ├── 06-Security-Design.md
│   ├── 07-Testing-Strategy.md
│   └── README.md
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/
│   │   │   ├── DocumentManager.tsx
│   │   │   └── StatusCard.tsx
│   │   ├── pages/HomePage.tsx
│   │   ├── services/api.ts
│   │   ├── types/
│   │   │   ├── document.ts
│   │   │   └── health.ts
│   │   ├── App.tsx
│   │   ├── index.css
│   │   ├── main.tsx
│   │   └── vite-env.d.ts
│   ├── .env.example
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   └── vite.config.ts
├── infrastructure/
│   ├── database/init.sql
│   └── docker/
├── .env.example
├── .gitignore
├── docker-compose.yml
└── README.md
```

---

## Prerequisites (Windows / PowerShell)

- **Git** (`git --version`)
- **Python 3.11+** (`python --version`)
- **Node.js 20+ & npm** (`node --version`, `npm --version`)
- **Docker Desktop** with WSL2 & Docker Compose v2 (`docker --version`, `docker compose version`)

---

## 1. Environment Setup

Copy `.env.example` to `.env` in the repository root and set a local development `POSTGRES_PASSWORD`:

```powershell
Copy-Item .env.example .env
```

Key Phase 4 environment variables:
- `DOCUMENT_STORAGE_ROOT=./storage/documents` (private directory outside `frontend/`, gitignored)
- `MAX_UPLOAD_SIZE_MB=20`, `MAX_PDF_PAGES=500`
- `CHUNK_SIZE=1000`, `CHUNK_OVERLAP=150`
- `EMBEDDING_PROVIDER=sentence_transformers`, `EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2`, `EMBEDDING_DIMENSION=384`, `EMBEDDING_DEVICE=cpu`

> **Security note:** Never commit `.env`, stored user documents, model caches, real credentials, session tokens, or invitation tokens.

---

## 2. Start PostgreSQL (`pgvector`) & Run Migrations

```powershell
docker compose up -d
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
```

> **WARNING:** Never run `docker compose down -v` unless you intentionally want to **permanently delete all local database data** in the `eaka_postgres_data` volume.

---

## 3. Start the Backend (FastAPI)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
$env:HF_HUB_DISABLE_XET = "1"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- OpenAPI / Swagger UI: `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/api/health`
- Database Health Check: `http://127.0.0.1:8000/api/health/database`

---

## 4. Start & Build the Frontend (React + Vite)

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Type-check and build for production:

```powershell
cd frontend
npm.cmd run typecheck
npm.cmd run build
```

> **Note:** The Phase 4 document panel activates automatically when a Phase 3 cookie session is active; full frontend login/register UI is planned for Phase 6.

---

## 5. Run Backend Tests (Isolated Test Database)

Integration tests run against an isolated PostgreSQL `_test` database (never the development database) and require explicit opt-in via `TEST_DATABASE_ALLOW_TRUNCATE=true`.

```powershell
docker compose exec -T postgres psql -U eaka_user -d enterprise_ai_knowledge -c "CREATE DATABASE enterprise_ai_knowledge_test;"
$env:TEST_DATABASE_URL = "postgresql+psycopg://eaka_user:eaka_local_dev_password@127.0.0.1:5432/enterprise_ai_knowledge_test"
$env:TEST_DATABASE_ALLOW_TRUNCATE = "true"
$env:HF_HUB_DISABLE_XET = "1"
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Current Limitations & Upcoming Phases

- **Not yet implemented**: OCR for scanned PDFs, semantic vector retrieval, RAG prompt assembly, LLM integration, citations/page-reference answers, AI chat history, email invitation delivery, and full frontend auth/chat UI.
- **Known MVP limitations**: Local filesystem storage is single-node only; in-process `BackgroundTasks` jobs are not durable across process restarts (failed/interrupted jobs can be retried via `/api/documents/{id}/retry`).
- **Upcoming phases**:
  1. **Phase 5**: Semantic retrieval (`pgvector` cosine search filtered strictly by `(organization_id, owner_id)`), RAG pipeline, citations, and private conversation history.
  2. **Phase 6**: Full React authentication, organization management, and AI chat UI.
