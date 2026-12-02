# Enterprise AI Knowledge Assistant

A multi-user enterprise AI Knowledge Assistant built as a **modular monolith**.

## Problem Statement

Organizations store critical knowledge across scattered internal PDF and text documents, making it slow for employees to find accurate answers. At the same time, enterprise teams require strict organization-level isolation and private-by-default document access—meaning unauthorized document chunks must never leak across workspaces or into LLM prompts.

This project allows employees to belong to one or more organizations, upload private PDF/TXT documents, process them into chunks and `pgvector` embeddings, and (in Phase 5) ask natural-language questions with cited, organization-isolated answers.

## Current Development Phase

- **Phase 1 — System Architecture Design**: Complete
- **Phase 2 — Development Environment Setup**: Complete
- **Phase 3 — Backend Foundation, Auth, Sessions & RBAC**: Complete
- **Phase 4 — Document Management, Ingestion, Chunking, Embeddings & Vector Storage**: Complete
- **Phase 5 — Semantic Retrieval, RAG, LLM Integration, Grounded Answers & Conversations**: Complete
- **Phase 6 — Frontend Application, Authentication, Dashboard & AI Chat**: Complete

Implemented in the repository:
- **Phase 2 Foundation**: Modular monolith layout, Docker Compose PostgreSQL 16 + `pgvector` (`0.8.7`), FastAPI health endpoints, and React + TypeScript + Vite dashboard.
- **Phase 3 Identity & RBAC**: Alembic migrations, Argon2id password hashing, opaque database-backed `HttpOnly` cookie sessions, `X-CSRF-Token` protection, multi-organization memberships, RBAC (`organization_admin`, `member`), and single-use invitations.
- **Phase 4 Document Ingestion**:
  - Private-by-default PDF (`.pdf`) and UTF-8 TXT (`.txt`) upload with multi-layer validation (extension, MIME, `%PDF-` signature, 20 MB bounded read, PyMuPDF/UTF-8 parsing, encrypted/scanned PDF rejection).
  - Storage abstraction (`FileStorageService` / `LocalFileStorageService`) with reversible staged deletion and path-traversal protection.
  - PyMuPDF page-preserving extraction, non-destructive text cleaning, paragraph-aware overlapping chunking (`1000` chars, `150` overlap), local CPU embeddings via `sentence-transformers/all-MiniLM-L6-v2` (`384` dimensions), and `pgvector` storage in `document_chunks`.
  - Owner-only REST endpoints (`/api/documents*`) plus a minimal React document management panel when an active session is present.
- **Phase 5 Semantic Retrieval, RAG & Conversations**:
  - Owner- and organization-scoped `pgvector` cosine similarity search enforcing SQL-level access boundaries and `completed` status before chunks leave PostgreSQL.
  - Configurable evidence selection (empirical initial `RETRIEVAL_MIN_SIMILARITY=0.25`, deduplication, per-document diversity cap, non-truncating character budget).
  - Vendor-decoupled `LLMProvider` abstraction (`OpenAICompatibleLLMProvider` via `httpx` JSON mode + deterministic `MockLLMProvider` for automated tests and local non-production dev).
  - Prompt-injection boundary delimiters (`<UNTRUSTED_DOCUMENT_EVIDENCE_LIST>`, `<USER_QUESTION>`), strict backend citation validation (`S1..Sk` mapped only to retrieved DB metadata), and honest abstention states (`no_relevant_documents`, `insufficient_evidence`).
  - Private owner-only `conversations` and `messages` persistence and `/api/conversations*` REST endpoints.
- **Phase 6 Enterprise Frontend**:
  - React 18 + TypeScript + Vite application styled in the approved **Warm Modern Software (Slate Blue & Soft Gray)** design system with self-hosted `@fontsource/inter`.
  - Protected routing, cookie-session bootstrap (`/api/auth/me`), `X-CSRF-Token` submission, session-expiration recovery, registration, login, and single-use invitation acceptance.
  - Workspace Dashboard (real document/conversation counts and quick question entry), Documents manager (drag-and-drop upload with `XHR` progress, status polling, retry, details drawer, delete confirmation), AI Chat workspace (conversation list, verified source citations drawer, honest abstention states), Organization/RBAC & invitations, Settings/Change Password, and Help pages.

> **Note:** OCR for scanned PDFs and token-level streaming responses are **not yet implemented**.

---

## Technology Stack

- **Backend**: Python 3.12, FastAPI, Uvicorn, Pydantic v2 & Pydantic Settings, SQLAlchemy 2.0.x, Psycopg 3, Alembic, Argon2id (`argon2-cffi`), `email-validator`, `python-multipart`, `httpx`, PyMuPDF (`pymupdf`), `pgvector`, `sentence-transformers` (`all-MiniLM-L6-v2`), Pytest
- **Frontend**: React 18, TypeScript, Vite 6, `@fontsource/inter`, Vitest, Testing Library (`jsdom`), ESLint 9
- **Database & Infrastructure**: PostgreSQL 16, `pgvector` (`0.8.7`), Docker Desktop, Docker Compose v2, WSL2, Git, GitHub

---

## Project Structure

```text
Enterprise-AI-Knowledge-Assistant/
├── backend/
│   ├── alembic/
│   │   ├── versions/
│   │   │   ├── c5767214031a_create_phase_3_auth_and_organization_.py
│   │   │   ├── cdb9e6056b37_create_phase_4_documents_and_document_.py
│   │   │   └── 1fd83c59518e_create_phase_5_conversations_and_.py
│   │   ├── env.py
│   │   └── script.py.mako
│   ├── app/
│   │   ├── api/
│   │   │   ├── auth.py
│   │   │   ├── conversations.py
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
│   │   │   ├── conversation.py
│   │   │   ├── document.py
│   │   │   ├── document_chunk.py
│   │   │   ├── membership.py
│   │   │   ├── message.py
│   │   │   ├── organization.py
│   │   │   ├── organization_invitation.py
│   │   │   ├── user.py
│   │   │   └── user_session.py
│   │   ├── schemas/
│   │   │   ├── auth.py
│   │   │   ├── conversation.py
│   │   │   ├── document.py
│   │   │   ├── invitation.py
│   │   │   ├── membership.py
│   │   │   ├── organization.py
│   │   │   └── user.py
│   │   ├── services/
│   │   │   ├── auth_service.py
│   │   │   ├── chunking_service.py
│   │   │   ├── citation_service.py
│   │   │   ├── context_selection_service.py
│   │   │   ├── conversation_service.py
│   │   │   ├── document_processing_service.py
│   │   │   ├── document_service.py
│   │   │   ├── embedding_service.py
│   │   │   ├── file_validation_service.py
│   │   │   ├── invitation_service.py
│   │   │   ├── llm_provider.py
│   │   │   ├── organization_service.py
│   │   │   ├── prompt_builder_service.py
│   │   │   ├── rag_service.py
│   │   │   ├── retrieval_service.py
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
│   │   ├── test_llm_prompt_citations.py
│   │   ├── test_models.py
│   │   ├── test_rag_conversations_api.py
│   │   ├── test_rbac_and_isolation.py
│   │   ├── test_retrieval_and_context_selection.py
│   │   └── test_security.py
│   ├── .dockerignore
│   ├── alembic.ini
│   ├── docker-entrypoint.sh
│   ├── Dockerfile
│   └── pyproject.toml
├── docs/
│   ├── 03-Database-Design.md
│   ├── 04-API-Documentation.md
│   ├── 05-AI-ML-Architecture.md
│   ├── 06-Security-Design.md
│   ├── 07-Testing-Strategy.md
│   ├── 08-Frontend-Architecture.md
│   └── README.md
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── __tests__/
│   │   │   ├── auth.test.tsx
│   │   │   ├── chat.test.tsx
│   │   │   ├── dashboard.test.tsx
│   │   │   ├── documents.test.tsx
│   │   │   └── organization.test.tsx
│   │   ├── components/
│   │   │   ├── chat/
│   │   │   │   ├── CitationDrawer.tsx
│   │   │   │   └── MessageBubble.tsx
│   │   │   ├── layout/
│   │   │   │   └── AppShell.tsx
│   │   │   └── ui/
│   │   │       ├── Badge.tsx
│   │   │       ├── Banner.tsx
│   │   │       ├── ConfirmDialog.tsx
│   │   │       ├── EmptyState.tsx
│   │   │       └── Icon.tsx
│   │   ├── context/
│   │   │   └── AuthContext.tsx
│   │   ├── hooks/
│   │   │   └── useRouter.tsx
│   │   ├── pages/
│   │   │   ├── AcceptInvitationPage.tsx
│   │   │   ├── ChatPage.tsx
│   │   │   ├── DashboardPage.tsx
│   │   │   ├── DocumentsPage.tsx
│   │   │   ├── HelpPage.tsx
│   │   │   ├── LoginPage.tsx
│   │   │   ├── OrganizationPage.tsx
│   │   │   ├── RegisterPage.tsx
│   │   │   ├── SettingsPage.tsx
│   │   │   └── UnauthorizedPage.tsx
│   │   ├── services/api.ts
│   │   ├── styles/tokens.css
│   │   ├── test/
│   │   │   ├── mockApi.ts
│   │   │   └── setup.ts
│   │   ├── types/
│   │   │   ├── auth.ts
│   │   │   ├── conversation.ts
│   │   │   ├── document.ts
│   │   │   ├── health.ts
│   │   │   └── organization.ts
│   │   ├── utils/format.ts
│   │   ├── App.tsx
│   │   ├── index.css
│   │   ├── main.tsx
│   │   └── vite-env.d.ts
│   ├── .dockerignore
│   ├── .env.example
│   ├── Dockerfile
│   ├── eslint.config.js
│   ├── index.html
│   ├── nginx.conf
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

Key Phase 4 & 5 environment variables:
- `DOCUMENT_STORAGE_ROOT=./storage/documents` (private directory outside `frontend/`, gitignored)
- `MAX_UPLOAD_SIZE_MB=20`, `MAX_PDF_PAGES=500`, `CHUNK_SIZE=1000`, `CHUNK_OVERLAP=150`
- `EMBEDDING_PROVIDER=sentence_transformers`, `EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2`, `EMBEDDING_DIMENSION=384`, `EMBEDDING_DEVICE=cpu`
- Retrieval & RAG bounds: `RETRIEVAL_TOP_K=12`, `RETRIEVAL_MIN_SIMILARITY=0.25`, `RETRIEVAL_MAX_CONTEXT_CHUNKS=6`, `RETRIEVAL_MAX_CHUNKS_PER_DOCUMENT=3`, `RAG_MAX_CONTEXT_CHARS=6000`, `RAG_MAX_QUESTION_CHARS=2000`, `RAG_MAX_HISTORY_MESSAGES=10`, `RAG_MAX_HISTORY_CHARS=4000`
- LLM Provider: `LLM_PROVIDER=openai_compatible` (`mock` allowed only outside `APP_ENV=production`), `LLM_API_KEY=<secret-not-in-git>`, `LLM_BASE_URL=https://api.openai.com/v1`, `LLM_MODEL=gpt-4o-mini`, `LLM_TIMEOUT_SECONDS=30.0`, `LLM_MAX_OUTPUT_TOKENS=800`, `LLM_TEMPERATURE=0.0`

> **Security note:** Never commit `.env`, LLM API keys, stored user documents, model caches, real credentials, session tokens, or invitation tokens.

---

## 2. Run the Full Stack with Docker Desktop (Recommended)

Docker Compose starts all three services cleanly on an isolated bridge network:
1. **`postgres` (`eaka-postgres`)** — PostgreSQL 16 + `pgvector` (`127.0.0.1:5432`)
2. **`backend` (`eaka-backend`)** — Python 3.12 + FastAPI + CPU PyTorch + PyMuPDF (`127.0.0.1:8000`), automatically running `alembic upgrade head` in a single pre-server entrypoint step before Uvicorn accepts traffic
3. **`frontend` (`eaka-frontend`)** — Multi-stage React 18 / Vite production build served by Nginx (`127.0.0.1:5173`), proxying `/api/*` internally to `http://backend:8000` so browser code never uses internal Docker hostnames

### Start, Stop, Restart, Logs & Rebuild

```powershell
# Start / build the complete stack and wait for health checks
docker compose up -d --build

# Inspect container status and health
docker compose ps

# Follow logs across all services (or one service: backend, frontend, postgres)
docker compose logs -f
docker compose logs -f backend

# Restart services cleanly
docker compose restart

# Rebuild images after code or dependency changes
docker compose build --no-cache
docker compose up -d

# Stop containers while preserving all databases, documents, and model caches
docker compose down
```

- **Web Application**: `http://localhost:5173`
- **FastAPI OpenAPI / Swagger UI**: `http://127.0.0.1:8000/docs`
- **Backend Health Check**: `http://127.0.0.1:8000/api/health`
- **Database Health Check**: `http://127.0.0.1:8000/api/health/database`

### Persistent Docker Volumes

| Volume Name | Container Path | Purpose |
| :--- | :--- | :--- |
| `eaka_postgres_data` | `/var/lib/postgresql/data` | PostgreSQL tables, users, sessions, chunks, `pgvector` embeddings, conversations |
| `eaka_document_storage` | `/data/documents` | Uploaded private PDF and TXT files |
| `eaka_model_cache` | `/data/hf_cache` | Cached `sentence-transformers/all-MiniLM-L6-v2` weights (avoids re-downloading on restart) |

> **WARNING:** Never run `docker compose down -v` unless you intentionally want to **permanently delete all PostgreSQL data, uploaded documents, and cached embedding models**.

### Docker Troubleshooting

- **Backend fails to connect to PostgreSQL inside Docker**: `docker-compose.yml` overrides `POSTGRES_HOST=postgres` and clears `DATABASE_URL=""` for the `backend` container so it connects via the Docker service hostname `postgres:5432` regardless of `127.0.0.1` values in `.env`.
- **`.env` missing password**: Ensure `POSTGRES_PASSWORD` is set in root `.env` (`Copy-Item .env.example .env`).
- **Nginx upload size (`413`)**: `frontend/nginx.conf` sets `client_max_body_size 25m` to support the backend's 20 MB upload limit.

---

## 3. Start Local Development Without Docker App Containers (Optional)

If you prefer running only PostgreSQL in Docker and running FastAPI/Vite natively on the host:

```powershell
docker compose up -d postgres
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

> **Windows host note:** If Windows Application Control blocks native `.pyd` extensions inside OneDrive-synced `.venv` folders (`_mupdf.pyd`), use the Docker Compose `backend` container above, which runs cleanly on Linux Python 3.12.

---

## 4. Start & Build the Frontend (React + Vite)

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Type-check, lint, test, and build for production:

```powershell
cd frontend
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run test
npm.cmd run build
```

> **Note:** Leave `VITE_API_BASE_URL` blank to use Vite's `/api` proxy (`http://127.0.0.1:8000`) during local development, or set `VITE_API_BASE_URL=http://localhost:8000` with matching `CORS_ORIGINS`. Never place secrets in `VITE_*` variables.

---

## 5. Run Backend Tests (Isolated Test Database)

Integration tests run against an isolated PostgreSQL `_test` database (never the development database) and require explicit opt-in via `TEST_DATABASE_ALLOW_TRUNCATE=true`.

Run the complete backend suite inside the Linux `backend` container (recommended on Windows hosts):

```powershell
docker compose exec -T -e APP_ENV=development -e TEST_DATABASE_ALLOW_TRUNCATE=true backend sh -c 'export TEST_DATABASE_URL="postgresql+psycopg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@postgres:5432/enterprise_ai_knowledge_test"; python -m pytest -v'
```

Or run directly from `backend/` on the host:

```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://eaka_user:eaka_local_dev_password@127.0.0.1:5432/enterprise_ai_knowledge_test"
$env:TEST_DATABASE_ALLOW_TRUNCATE = "true"
$env:HF_HUB_DISABLE_XET = "1"
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

Run only the real-model `all-MiniLM-L6-v2` + `pgvector` RAG integration test:

```powershell
.\.venv\Scripts\python.exe -m pytest -v -m integration
```

Run fast tests without the `@pytest.mark.integration` RAG model test:

```powershell
.\.venv\Scripts\python.exe -m pytest -v -m "not integration"
```

---

## Current Limitations

- **Not yet implemented**: OCR for scanned PDFs, cross-encoder reranking, token-level LLM streaming, document/conversation sharing, authenticated profile-edit or new-organization creation endpoints, and email invitation delivery.
- **LLM Provider Note**: Runtime RAG generation supports OpenAI-compatible HTTP JSON-mode APIs (`https://` remotely, `http://` loopback only) via `LLM_API_KEY`/`LLM_BASE_URL`/`LLM_MODEL`; automated backend tests verify the provider contract via `MockLLMProvider` and `httpx.MockTransport` without calling a live paid LLM API.
- **Known MVP limitations**: Local filesystem storage is single-node only; in-process `BackgroundTasks` jobs are not durable across restarts; `RETRIEVAL_MIN_SIMILARITY=0.25` is an initial configurable default rather than a universal cutoff.
- **Reference docs**: See [docs/08-Frontend-Architecture.md](./docs/08-Frontend-Architecture.md) for frontend routes, design tokens, and API client details.
