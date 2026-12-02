# Enterprise AI Knowledge Assistant

A multi-user document question-answering web application powered by Retrieval-Augmented Generation (RAG). Users authenticate within isolated organization workspaces, upload private PDF and plain-text documents, ask natural-language questions, and receive answers grounded in retrieved document excerpts with source citations.

**Core Stack:** Python 3.12 · FastAPI · PostgreSQL 16 + pgvector · Sentence Transformers (`all-MiniLM-L6-v2`) · React 18 · TypeScript · Vite · Nginx · Docker Compose

---

## Table of Contents

- [Problem Statement](#problem-statement)
- [Key Features](#key-features)
- [Application Architecture](#application-architecture)
- [How RAG Works](#how-rag-works)
  - [1. Document Ingestion Pipeline](#1-document-ingestion-pipeline)
  - [2. Question Answering Pipeline](#2-question-answering-pipeline)
- [Technology Stack](#technology-stack)
- [AI/ML Concepts Behind the Project](#aiml-concepts-behind-the-project)
- [Security and Data Isolation](#security-and-data-isolation)
- [Screenshots and Demo](#screenshots-and-demo)
- [Project Structure](#project-structure)
- [Installation and Local Setup](#installation-and-local-setup)
- [Environment Variables](#environment-variables)
- [Testing](#testing)
- [Limitations and Future Improvements](#limitations-and-future-improvements)
- [Engineering Concepts Demonstrated](#engineering-concepts-demonstrated)
- [Author](#author)

---

## Problem Statement

Internal knowledge in teams and organizations is often spread across PDF reports, guides, and text files:

- **Searching long documents manually is slow**, especially when answers span multiple paragraphs or pages.
- **Keyword search misses semantic intent**, failing when a question uses different phrasing from the source text.
- **Standalone LLMs lack private context**, and asking an ungrounded model about internal documents invites fabricated or unverifiable answers.

This application solves these problems with **Retrieval-Augmented Generation (RAG)**:

1. Uploaded documents are validated, extracted, split into overlapping text chunks, and embedded into vectors stored in PostgreSQL (`pgvector`).
2. When a user asks a question, only the most semantically relevant chunks that the user is authorized to access are retrieved and placed inside the prompt.
3. The LLM generates a structured answer citing those sources (`S1`, `S2`, ...), or abstains when supporting evidence is absent or insufficient.

---

## Key Features

### Document Management
- **Supported Uploads**: Private PDF (`.pdf`) and UTF-8 plain-text (`.txt`) uploads up to `20 MB` and `500` PDF pages (`MAX_UPLOAD_SIZE_MB`, `MAX_PDF_PAGES`).
- **Multi-Layer Upload Validation**: Verifies filename sanitization, extension, declared MIME type, bounded payload size, `%PDF-` signature, UTF-8 validity, and extractable text (rejecting encrypted, corrupt, empty, and image-only/scanned PDFs).
- **Deduplication & Extraction**: Computes SHA-256 content hashes per `(organization_id, owner_id)` to prevent duplicate uploads, extracts text via PyMuPDF (preserving page numbers) or UTF-8 decoding, and normalizes whitespace non-destructively.
- **Chunking & Embeddings**: Splits cleaned text into paragraph-aware overlapping chunks (`1000` characters, `150` overlap) and generates 384-dimensional embeddings locally on CPU using `sentence-transformers/all-MiniLM-L6-v2`.
- **Lifecycle Controls**: Tracks document status (`uploaded`, `processing`, `completed`, `failed`), supports retrying failed ingestion jobs, streaming downloads (`Content-Disposition: attachment`), and reversible staged deletion across disk and database.

### AI and RAG
- **Semantic Vector Search**: Uses `pgvector` cosine distance against normalized 384-dimensional chunk embeddings.
- **Context Selection & Budgeting**: Filters candidates by minimum cosine similarity (`RETRIEVAL_MIN_SIMILARITY=0.25`), deduplicates near-identical chunks via token Jaccard similarity (`0.90`), caps chunks per document (`3`) and per prompt (`6`), and enforces a non-truncating context budget (`6000` characters).
- **Vendor-Decoupled LLM Provider**: Defines an abstract `LLMProvider` interface with `OpenAICompatibleLLMProvider` (working with OpenAI, OpenRouter, or other OpenAI-compatible JSON-mode chat completion APIs) and a deterministic `MockLLMProvider` for automated tests and non-production local testing.
- **Grounded Prompting & Prompt-Injection Boundaries**: Wraps retrieved chunks in `<UNTRUSTED_DOCUMENT_EVIDENCE_LIST>` and user questions in `<USER_QUESTION>`, instructing the model to treat evidence as passive data and return strict JSON (`answer`, `cited_source_ids`, `insufficient_evidence`).
- **Source Citation Verification & Abstention**: Maps model citation IDs strictly against backend-retrieved source records (document name, page range, excerpt, similarity score), strips unrecognized inline markers, and records explicit abstention states (`no_relevant_documents` or `insufficient_evidence`).

### Security and Multi-Tenancy
- **Authentication & Sessions**: Argon2id password hashing and database-backed opaque session tokens stored as SHA-256 digests in `HttpOnly` cookies.
- **CSRF Protection**: Double-submit `X-CSRF-Token` header verified in constant time against both the CSRF cookie and the database session's token hash on state-changing requests.
- **Organizations & RBAC**: Multi-organization memberships with `organization_admin` and `member` roles, active-organization switching, and single-use expiring organization invitations.
- **Private Ownership & Isolation**: Documents and conversations are strictly scoped to `(organization_id, owner_id)`. **Organization administrators do not automatically gain access to other users' private documents or conversations.**
- **SQL-Level Authorization Filtering**: Vector retrieval enforces `organization_id`, `owner_id`, and `processing_status = 'completed'` inside the PostgreSQL query before any chunk leaves the database.

### Application
- **React Workspace Interface**: Protected routes for Workspace Dashboard, Documents manager (drag-and-drop upload progress, status polling, retry, details, delete), AI Chat (persistent conversations, expandable Citation Drawer, abstention badges), Organization & Invitations management, Account Settings (change password, switch organization), and Help.
- **Dockerized Local Stack**: Configured via Docker Compose with PostgreSQL 16 + `pgvector`, Python 3.12 FastAPI backend (auto-running Alembic migrations on startup), and Nginx serving the built React application and proxying `/api/*`.

---

## Application Architecture

The backend is structured as a **modular monolith** served behind Nginx in Docker Compose:

```mermaid
flowchart TB
    Browser["User Browser (React 18 + TypeScript SPA)"]

    subgraph FrontendContainer["eaka-frontend (Nginx 1.27 Alpine :5173)"]
        Static["Static Vite Production Bundle"]
        Proxy["Reverse Proxy (/api/* -> backend:8000)"]
    end

    subgraph BackendContainer["eaka-backend (Python 3.12 + FastAPI :8000)"]
        API["REST Routers (/api/auth, /organizations, /documents, /conversations, /health)"]
        Auth["Auth & RBAC Dependencies (Session Cookie, X-CSRF-Token, Membership)"]
        Ingest["Document Ingestion (Validate, Extract, Chunk, All-MiniLM-L6-v2 Embed)"]
        RAG["RAG Pipeline (Query Embed, Context Select, Prompt Builder, Citation Validator)"]
        Provider["LLMProvider Abstraction (OpenAICompatible / Non-Prod Mock)"]
    end

    subgraph DataLayer["Persistent Volumes & Database"]
        Postgres["eaka-postgres (PostgreSQL 16 + pgvector)"]
        DocDisk["Document Storage Volume (/data/documents)"]
        ModelCache["Model Cache Volume (/data/hf_cache)"]
    end

    ExternalLLM["External OpenAI-Compatible API (e.g., OpenRouter / OpenAI over HTTPS)"]

    Browser --> Static
    Browser --> Proxy
    Proxy --> API
    API --> Auth
    Auth --> Ingest
    Auth --> RAG
    Ingest --> DocDisk
    Ingest --> ModelCache
    Ingest --> Postgres
    RAG --> ModelCache
    RAG --> Postgres
    RAG --> Provider
    Provider -->|"HTTPS POST /chat/completions"| ExternalLLM
```

### Component Responsibilities

| Component | Responsibility | Source Location |
| :--- | :--- | :--- |
| **Nginx (`eaka-frontend`)** | Serves the compiled React SPA, handles client-side route fallbacks, exposes `/healthz`, and proxies `/api/*` internally to `http://backend:8000` so browser code never uses internal Docker hostnames. | [frontend/nginx.conf](./frontend/nginx.conf) |
| **React Frontend** | Manages cookie-session bootstrap (`/api/auth/me`), CSRF header injection (`X-CSRF-Token`), XHR upload progress, status polling, chat history, and citation inspection. | [frontend/src/App.tsx](./frontend/src/App.tsx), [frontend/src/services/api.ts](./frontend/src/services/api.ts) |
| **FastAPI API Layer** | Exposes version-free `/api/*` routes for health, auth, organizations/invitations, documents, and conversations/RAG Q&A. | [backend/app/main.py](./backend/app/main.py) |
| **Auth & RBAC Dependencies** | Validates `HttpOnly` session cookies, constant-time CSRF tokens, and active organization memberships (`organization_admin` vs `member`). | [backend/app/dependencies/auth.py](./backend/app/dependencies/auth.py), [backend/app/dependencies/permissions.py](./backend/app/dependencies/permissions.py) |
| **Ingestion Pipeline** | Validates PDF/TXT uploads, stores raw files on local volume, extracts/cleans text, creates overlapping chunks, computes 384-dim embeddings, and persists chunks. | [backend/app/services/document_processing_service.py](./backend/app/services/document_processing_service.py) |
| **RAG Pipeline** | Embeds questions, executes SQL-authorized `pgvector` search, selects within context budgets, prompts the LLM, validates citations, and persists chat messages. | [backend/app/services/rag_service.py](./backend/app/services/rag_service.py) |
| **PostgreSQL 16 + pgvector** | Stores relational entities (`users`, `organizations`, `memberships`, `user_sessions`, `organization_invitations`, `documents`, `conversations`, `messages`) and `document_chunks` with `VECTOR(384)` embeddings. | [backend/alembic/versions](./backend/alembic/versions) |

---

## How RAG Works

Instead of sending entire uploaded documents to an LLM—which does not scale across large files or multi-user corpora and weakens access boundaries—the application retrieves only relevant, authorized excerpts at query time.

### 1. Document Ingestion Pipeline

```mermaid
flowchart LR
    U["1. Upload PDF / TXT (POST /api/documents)"] --> V["2. Multi-Layer Validation (MIME, Size, Signature, Extractability)"]
    V --> S["3. Save File Privately & Insert Document (status: uploaded)"]
    S --> BG["4. Background Task (status: processing)"]
    BG --> E["5. Extract Text (PyMuPDF / UTF-8) & Clean Whitespace"]
    E --> C["6. Paragraph-Aware Chunking (1000 chars, 150 overlap)"]
    C --> EM["7. Embed Chunks (all-MiniLM-L6-v2, 384-dim L2-normalized)"]
    EM --> DB["8. Store Chunks + Vectors in pgvector & Set status: completed"]
```

1. **Upload & Validation**: `POST /api/documents` verifies the user's session, active membership, and `X-CSRF-Token`, then validates filename, `.pdf`/`.txt` extension, MIME type, bounded size (`<= 20 MB`), PDF header (`%PDF-`) or UTF-8 integrity, page limit (`<= 500`), and extractable text.
2. **Private Storage & Record Creation**: A SHA-256 hash checks for duplicate files within the same `(organization_id, owner_id)`. The file is saved atomically using an opaque storage key (`{org_id}/{owner_id}/{doc_id}.{ext}`) and recorded with `processing_status = 'uploaded'`.
3. **Text Extraction & Cleaning**: A FastAPI `BackgroundTasks` worker transitions the document to `'processing'`, reads the stored bytes, extracts page-numbered text via PyMuPDF (`.pdf`) or UTF-8 decoding (`.txt`), strips control characters, and normalizes whitespace while preserving paragraph boundaries.
4. **Overlapping Chunking**: `chunk_extracted_pages()` divides text on paragraph boundaries (falling back to word boundaries for oversized paragraphs) into chunks of up to `1000` characters with `150` characters of overlap and preserved `page_start`/`page_end` metadata.
5. **Embedding & Vector Persistence**: `SentenceTransformerEmbeddingService` encodes chunks locally on CPU into 384-dimensional unit-normalized vectors (`sentence-transformers/all-MiniLM-L6-v2`). Chunks and vectors are persisted in `document_chunks` linked via a composite foreign key `(document_id, organization_id, owner_id)` and the document status becomes `'completed'` (or `'failed'` with a safe error code on failure).

### 2. Question Answering Pipeline

```mermaid
flowchart TD
    Q["1. User Question (POST /api/conversations/{id}/messages)"] --> QE["2. Validate Question & Embed with all-MiniLM-L6-v2"]
    QE --> SQL["3. SQL-Authorized pgvector Search (org_id, owner_id, completed)"]
    SQL --> CS["4. Context Selection (similarity >= 0.25, dedup, caps, budget)"]
    CS --> Check{"Selected Evidence > 0?"}
    Check -- "No" --> Abstain1["Persist Abstention (no_relevant_documents)"]
    Check -- "Yes" --> Prompt["5. Build Delimited Prompt (System Rules + Bounded History + S1..Sk)"]
    Prompt --> LLM["6. Call LLMProvider (JSON mode)"]
    LLM --> Cit{"Valid Citations & grounded?"}
    Cit -- "No / insufficient_evidence" --> Abstain2["Persist Abstention (insufficient_evidence)"]
    Cit -- "Yes" --> Save["7. Persist Answer & Verified Citations (answered)"]
    Save --> UI["8. Render Response & Citation Drawer in React"]
```

1. **Question Validation & Embedding**: `POST /api/conversations/{id}/messages` validates the question length (`<= 2000` chars), verifies conversation ownership, and embeds the question with `all-MiniLM-L6-v2` into a 384-dimensional normalized vector.
2. **Authorization-Scoped Vector Retrieval**: PostgreSQL computes `DocumentChunk.embedding.cosine_distance(query_vector)` **only** across rows where `Document.organization_id`, `Document.owner_id`, `DocumentChunk.organization_id`, `DocumentChunk.owner_id`, and `Document.processing_status == 'completed'` match the authenticated caller (`RETRIEVAL_TOP_K = 12`).
3. **Context Selection**: `select_context_evidence()` keeps candidates with `similarity_score >= 0.25` (`1.0 - distance`), drops near-duplicate text (Jaccard token similarity `>= 0.90`), limits evidence to `3` chunks per document and `6` chunks total, and stops adding chunks before exceeding `RAG_MAX_CONTEXT_CHARS = 6000` (without truncating chunks mid-text).
4. **Early Abstention**: If zero evidence items pass selection, the pipeline skips the LLM call completely, persists an assistant message with `answer_status = 'no_relevant_documents'`, and returns an honest abstention.
5. **Prompt Assembly & LLM Call**: Selected chunks are tagged (`S1`, `S2`, ...) inside `<UNTRUSTED_DOCUMENT_EVIDENCE_LIST>`, paired with bounded sanitized chat history (`<= 10` messages, `<= 4000` chars) and `<USER_QUESTION>`, and sent to the configured `LLMProvider` requesting strict JSON output.
6. **Citation Verification & Persistence**: `validate_citations()` checks returned `cited_source_ids` against the backend evidence map (`S1..Sk`), builds `CitationResponse` objects strictly from verified database metadata, strips unrecognized inline markers, falls back to `insufficient_evidence` if no valid citations remain, and persists both user and assistant messages.

---

## Technology Stack

| Layer | Technology | Purpose |
| :--- | :--- | :--- |
| **Frontend** | React 18, TypeScript 5, Vite 6 | Single-page workspace UI, type-safe API client, and Vite dev/production bundler |
| **Frontend Styling & QA** | Custom CSS tokens, `@fontsource/inter`, Vitest, Testing Library, `jsdom`, ESLint 9 | Self-hosted typography, accessible design system, component/workflow unit tests, linting |
| **Backend Web & Validation** | Python 3.12, FastAPI, Uvicorn, Pydantic v2, `pydantic-settings`, `httpx` | Modular monolith REST API, schema/config validation, async OpenAI-compatible HTTP client |
| **Data & Migrations** | SQLAlchemy 2.0, Psycopg 3, Alembic | Typed ORM models, composite tenant/owner constraints, schema migration management |
| **Document Parsing** | PyMuPDF (`pymupdf`), `python-multipart` | Bounded streaming uploads and page-preserving PDF text extraction |
| **Security & Auth** | `argon2-cffi`, `email-validator`, Python `secrets` / `hmac` / `hashlib` | Argon2id password hashing, SHA-256 opaque session/CSRF token verification |
| **AI / ML & Embeddings** | `sentence-transformers` (`all-MiniLM-L6-v2`), PyTorch (CPU), NumPy / SciPy / scikit-learn | Local CPU sentence embeddings (384 dimensions) for documents and queries |
| **Vector Database** | PostgreSQL 16, `pgvector` | Transactional relational storage paired with in-database cosine distance similarity search |
| **Infrastructure** | Docker, Docker Compose v2, Nginx 1.27 Alpine | Multi-container local runtime (`postgres`, `backend`, `frontend`) with health checks and named volumes |
| **Backend Testing** | `pytest` | Isolated test database unit, RBAC/security, RAG, and real-model `@pytest.mark.integration` tests |

### Why These AI/ML Choices
- **`sentence-transformers/all-MiniLM-L6-v2`**: Runs locally on CPU inside the backend container with a 384-dimensional embedding footprint, avoiding external embedding API dependencies and keeping document chunk vectorization private to the server.
- **`pgvector` in PostgreSQL 16**: Storing embeddings alongside `documents`, `organizations`, `memberships`, and `conversations` allows SQL joins and composite foreign keys to enforce multi-tenant ownership filters in the exact same query as vector similarity ranking.
- **`OpenAICompatibleLLMProvider`**: Targets standard `/chat/completions` JSON-mode endpoints (`https://` remotely, `http://` loopback only), enabling OpenAI, OpenRouter, or compatible endpoints to be swapped via environment variables without changing RAG orchestration code.

---

## AI/ML Concepts Behind the Project

1. **Retrieval-Augmented Generation (RAG)**: Combines semantic search over private documents with an instruction-constrained LLM so answers are grounded in retrieved evidence rather than model pretraining memory ([rag_service.py](./backend/app/services/rag_service.py)).
2. **Text Embeddings**: Dense floating-point vector representations capturing semantic meaning; `SentenceTransformerEmbeddingService` encodes chunks and queries into 384-dimensional L2-normalized vectors using `all-MiniLM-L6-v2` ([embedding_service.py](./backend/app/services/embedding_service.py)).
3. **Semantic Similarity**: Measures closeness in vector space even when exact keywords differ; `retrieve_authorized_chunks()` queries `DocumentChunk.embedding.cosine_distance(query_vector)` and computes `similarity_score = max(0.0, min(1.0, 1.0 - distance))` ([retrieval_service.py](./backend/app/services/retrieval_service.py)).
4. **Vector Databases & `pgvector`**: Extends PostgreSQL with the `VECTOR(384)` column type and vector distance operators, allowing ACID transactions and SQL authorization predicates alongside semantic retrieval ([document_chunk.py](./backend/app/models/document_chunk.py)).
5. **Text Chunking & Overlap**: Splits documents into retrievable units without cutting sentences blindly; `chunk_extracted_pages()` packs cleaned paragraphs up to `1000` characters with `150`-character overlap and preserves page numbers ([chunking_service.py](./backend/app/services/chunking_service.py)).
6. **Context Selection & Context Budgets**: Prevents noisy, duplicate, or oversized prompts; `select_context_evidence()` enforces the `0.25` relevance floor, token Jaccard deduplication (`0.90`), per-document diversity caps (`3`), and a `6000`-character budget without truncating chunks mid-evidence ([context_selection_service.py](./backend/app/services/context_selection_service.py)).
7. **Prompt Engineering & Injection Defense**: `build_rag_prompt()` separates system instructions from untrusted content using `<UNTRUSTED_DOCUMENT_EVIDENCE>` and `<USER_QUESTION>` tags, neutralizes delimiter lookalikes in document/history text, and enforces a strict JSON output schema ([prompt_builder_service.py](./backend/app/services/prompt_builder_service.py)).
8. **Grounded Generation & Abstention**: Rather than guessing when evidence is missing, the system abstains explicitly with `no_relevant_documents` (before calling the LLM) or `insufficient_evidence` (after LLM/citation checks) ([rag_service.py](./backend/app/services/rag_service.py), [citation_service.py](./backend/app/services/citation_service.py)).
9. **Citation Mapping & Validation**: `validate_citations()` verifies that returned `cited_source_ids` (`S1..Sk`) exist in the backend-selected evidence set, attaches document name/page/excerpt/score strictly from backend records, strips unknown `[S#]` tags from the answer text, and triggers abstention if zero valid citations remain. *Note: This verifies source-ID attribution against retrieved evidence; it does not run a separate NLI/entailment check on every factual claim inside the prose.* ([citation_service.py](./backend/app/services/citation_service.py)).
10. **LLM Provider Abstraction**: `LLMProvider` decouples RAG orchestration from specific vendors, allowing `OpenAICompatibleLLMProvider` in runtime environments and `MockLLMProvider` in isolated automated tests ([llm_provider.py](./backend/app/services/llm_provider.py)).

---

## Security and Data Isolation

The codebase implements defense-in-depth across authentication, authorization, uploads, and AI retrieval:

- **Password Hashing**: Passwords (12–128 characters) are hashed with Argon2id (`time_cost=3`, `memory_cost=65536`, `parallelism=2`) via `argon2-cffi` ([security.py](./backend/app/core/security.py)). Changing a password revokes all active user sessions.
- **Database-Backed Sessions**: Login/registration generates cryptographically random opaque tokens stored only as SHA-256 digests in `user_sessions` and delivered in `HttpOnly`, `SameSite=lax` cookies (`Secure` enabled automatically when `APP_ENV` is not `development`/`dev`/`local`/`test`) ([cookies.py](./backend/app/core/cookies.py), [auth.py](./backend/app/dependencies/auth.py)).
- **CSRF Protection**: State-changing authenticated endpoints (`POST`, `PATCH`, `DELETE`) require an `X-CSRF-Token` header matching both the CSRF cookie and the SHA-256 hash stored on the active `UserSession`, compared via `hmac.compare_digest`.
- **Organization Membership & RBAC**: Users belong to organizations via `memberships` (`organization_admin` or `member`). Only `organization_admin` users can invite members, revoke invitations, or update member roles/status (preventing removal of the last active admin) ([permissions.py](./backend/app/dependencies/permissions.py), [organizations.py](./backend/app/api/organizations.py)).
- **Private Ownership (Admin Boundary)**: Documents and conversations are private-by-default to `(organization_id, owner_id)`. **Organization administrators do not automatically receive access to employees' private documents or private conversations.**
- **SQL-Level Retrieval Authorization**: `retrieve_authorized_chunks()` enforces `Document.organization_id`, `Document.owner_id`, `Document.processing_status == 'completed'`, `DocumentChunk.organization_id`, and `DocumentChunk.owner_id` inside SQL, backed by composite foreign keys `(document_id, organization_id, owner_id)` and `(conversation_id, organization_id, owner_id)`.
- **Upload & Storage Safety**: Rejects path traversal, null bytes, mismatched MIME types, non-PDF magic headers, encrypted/scanned PDFs, and oversized files (`413`). Files are written under opaque UUID keys inside `DOCUMENT_STORAGE_ROOT` outside the frontend bundle ([storage_service.py](./backend/app/services/storage_service.py)).
- **LLM Transport Validation**: `validate_llm_base_url()` enforces `https://` for all remote LLM endpoints, permits plain `http://` only on explicit loopback hosts (`localhost`, `127.0.0.1`, `::1`), and rejects embedded credentials or query strings ([config.py](./backend/app/core/config.py)). API keys are never logged or sent to the frontend.
- **Container Hardening**: The backend Docker image runs as non-root `appuser` ([backend/Dockerfile](./backend/Dockerfile)), and Nginx sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, and `Referrer-Policy` headers ([frontend/nginx.conf](./frontend/nginx.conf)).

> **Verification Scope Note**: Security controls are verified through automated unit and integration tests in `backend/tests/`; no third-party security audit or formal penetration test has been performed.

---

## Screenshots and Demo

No screenshots, screen recordings, or hosted demo URLs are currently included in this repository. This is a locally runnable Dockerized application.

> *Placeholder*: Screenshots or a short demo GIF of the Workspace Dashboard, Documents upload/status view, and AI Chat Citation Drawer can be added under `docs/assets/` and embedded here in future updates.

### Example User Workflow

1. **Create a Workspace**: Open `http://localhost:5173`, register the initial `organization_admin` account and organization, or join via a single-use invitation link (`/accept-invitation`).
2. **Upload Documents**: Navigate to **Documents**, upload a text-based `.pdf` or UTF-8 `.txt` file, and wait for status polling to transition from `uploaded` / `processing` to `completed`.
3. **Ask a Grounded Question**: Navigate to **AI Chat**, start a conversation, and ask a specific question about the uploaded document's subject matter.
4. **Inspect Answer & Citations**: Read the grounded answer, open the **Citation Drawer** to inspect matched excerpts, page numbers, and similarity scores—or observe an honest abstention badge when the repository cannot support an answer from accessible documents.

---

## Project Structure

```text
Enterprise-AI-Knowledge-Assistant/
├── backend/
│   ├── alembic/                  # Alembic configuration and schema migrations (Phase 3-5)
│   ├── app/
│   │   ├── api/                  # FastAPI routers (auth, organizations, documents, conversations, health)
│   │   ├── core/                 # Settings validation, Argon2id/token security, cookie helpers, exceptions
│   │   ├── database/             # SQLAlchemy engine, session dependency, DB connectivity check
│   │   ├── dependencies/         # Cookie/CSRF session verification and RBAC dependencies
│   │   ├── models/               # SQLAlchemy ORM models (users, orgs, memberships, docs, chunks, chats)
│   │   ├── schemas/              # Pydantic request/response contracts
│   │   ├── services/             # Ingestion, chunking, embeddings, retrieval, prompt, LLM, citations, RAG
│   │   └── main.py               # FastAPI app assembly and CORS/router wiring
│   ├── tests/                    # Pytest unit, security, RAG, and real-model integration tests
│   ├── Dockerfile                # Python 3.12-slim backend image (CPU PyTorch + non-root user)
│   ├── docker-entrypoint.sh      # Runs `alembic upgrade head` before starting Uvicorn
│   └── pyproject.toml            # Python dependencies and pytest markers
├── frontend/
│   ├── src/
│   │   ├── __tests__/            # Vitest + Testing Library frontend test suites
│   │   ├── components/           # AppShell navigation, CitationDrawer, MessageBubble, UI primitives
│   │   ├── context/              # AuthContext (session bootstrap, expiry/unavailable recovery)
│   │   ├── hooks/                # Client-side router hook
│   │   ├── pages/                # Dashboard, Documents, Chat, Organization, Settings, Auth, Help pages
│   │   ├── services/             # Cookie + CSRF API client and upload progress helpers
│   │   └── styles/               # Design tokens CSS and base styles
│   ├── Dockerfile                # Node 22 build stage -> Nginx 1.27 Alpine runtime stage
│   ├── nginx.conf                # SPA fallback and `/api/` proxy to `backend:8000`
│   └── package.json              # Frontend scripts and dependencies
├── infrastructure/
│   └── database/init.sql         # PostgreSQL init script enabling `CREATE EXTENSION IF NOT EXISTS vector`
├── docs/                         # Phase architecture, DB, API, AI/ML, security, testing, frontend docs
├── .env.example                  # Template environment variables (copy to `.env` locally)
├── .gitignore                    # Excludes `.env`, secrets, local `storage/`, caches, and build artifacts
├── docker-compose.yml            # Full stack orchestration (`postgres`, `backend`, `frontend`)
└── README.md
```

---

## Installation and Local Setup

### Prerequisites

- **Docker Desktop** with **Docker Compose v2** (`docker --version`, `docker compose version`)
- **Git** (`git --version`)
- **Internet connection** for building Docker images, downloading `sentence-transformers/all-MiniLM-L6-v2` on first run, and calling an external LLM API (unless using the dev-only `mock` provider)

### Step-by-Step Setup

1. **Clone the repository and enter the directory**:

   ```bash
   git clone https://github.com/meetdudhat007/Enterprise-AI-Knowledge-Assistant.git
   cd Enterprise-AI-Knowledge-Assistant
   ```

2. **Create a local `.env` file from `.env.example`**:

   On Windows PowerShell:
   ```powershell
   Copy-Item .env.example .env
   ```

   On macOS / Linux / Git Bash:
   ```bash
   cp .env.example .env
   ```

   > **Security Reminder**: `.gitignore` excludes `.env` and `.env.*` (except `.env.example`). Never commit `.env` or real API keys to Git.

3. **Configure required settings in `.env`**:

   - Set a local password for `POSTGRES_PASSWORD` (required by `docker-compose.yml`).
   - Configure your LLM provider (see options below):

   **Option A — Real Generative Answers via OpenRouter (recommended if using OpenRouter)**:

   OpenRouter uses the built-in `openai_compatible` provider. Set these variables in `.env`:

   ```env
   LLM_PROVIDER=openai_compatible
   LLM_API_KEY=your_api_key_here
   LLM_BASE_URL=https://openrouter.ai/api/v1
   LLM_MODEL=openai/gpt-4o-mini
   ```

   *(Ensure the selected `LLM_MODEL` supports `/chat/completions` with `response_format={"type": "json_object"}`.)*

   **Option B — Real Generative Answers via OpenAI (default URL & model)**:

   ```env
   LLM_PROVIDER=openai_compatible
   LLM_API_KEY=your_api_key_here
   LLM_BASE_URL=https://api.openai.com/v1
   LLM_MODEL=gpt-4o-mini
   ```

   **Option C — Local Development Without an API Key (Mock Provider)**:

   ```env
   APP_ENV=development
   LLM_PROVIDER=mock
   ```

   > **Important Distinction**: `MockLLMProvider` (`LLM_PROVIDER=mock`) is permitted **only** when `APP_ENV` is not `production`. It requires no API key and returns deterministic evidence snippets from retrieved chunks for local UI/API smoke testing; it does **not** run generative AI synthesis. Real LLM answers require `LLM_PROVIDER=openai_compatible` with a valid non-placeholder `LLM_API_KEY`.

4. **Start the full stack with Docker Compose**:

   ```bash
   docker compose up -d --build
   ```

   On first start, the backend container runs `alembic upgrade head` automatically before starting Uvicorn.

   *(If you edit `.env` later, re-run `docker compose up -d` so Docker Compose recreates the containers with the updated `env_file` values; `docker compose restart` does not reload `.env`.)*

5. **Verify running services and URLs**:

   ```bash
   docker compose ps
   ```

   - **Frontend Web App (Nginx)**: `http://localhost:5173`
   - **Backend Health Check**: `http://127.0.0.1:8000/api/health`
   - **Database Health Check**: `http://127.0.0.1:8000/api/health/database`
   - **FastAPI Interactive API Docs**: `http://127.0.0.1:8000/docs`

6. **Inspect container logs**:

   ```bash
   docker compose logs -f
   docker compose logs -f backend
   ```

7. **Stop the application**:

   ```bash
   docker compose down
   ```

   > **Volume Warning**: Named volumes (`eaka_postgres_data`, `eaka_document_storage`, `eaka_model_cache`) persist your database, uploaded files, and cached HuggingFace weights across restarts. Do not run `docker compose down -v` unless you intend to delete all stored data.

---

## Environment Variables

All settings are loaded by `Settings` in [config.py](./backend/app/core/config.py) and passed to `eaka-backend` via `docker-compose.yml` (`env_file: .env`).

| Variable | Purpose | Default / Example | Required |
| :--- | :--- | :--- | :--- |
| `APP_ENV` | Runtime mode (`development`, `production`, etc.); controls cookie `Secure` default and blocks `mock` LLM in `production` | `development` | Optional |
| `LOG_LEVEL` | Python logging level | `INFO` | Optional |
| `CORS_ORIGINS` | Comma-separated allowed browser origins (wildcard `*` rejected) | `http://localhost:5173` | Optional |
| `POSTGRES_DB` | PostgreSQL database name | `enterprise_ai_knowledge` | Optional |
| `POSTGRES_USER` | PostgreSQL username | `eaka_user` | Optional |
| `POSTGRES_PASSWORD` | PostgreSQL password used by `postgres` and `backend` containers | `change_me_local_dev_password` | **Required** |
| `DATABASE_URL` | Full SQLAlchemy URL (used for host CLI tools; cleared inside Docker `backend` so `POSTGRES_HOST=postgres` is used) | `postgresql+psycopg://eaka_user:change_me_local_dev_password@127.0.0.1:5432/enterprise_ai_knowledge` | Optional (Docker overrides) |
| `SESSION_EXPIRE_HOURS` | Session cookie lifetime in hours (`1..720`) | `24` | Optional |
| `INVITATION_EXPIRE_HOURS` | Invitation token lifetime in hours (`1..720`) | `48` | Optional |
| `COOKIE_SAMESITE` | Cookie SameSite attribute (`lax`, `strict`, `none`) | `lax` | Optional |
| `COOKIE_SECURE` | Override cookie `Secure` flag (`true` / `false`) | `None` (auto by `APP_ENV`) | Optional |
| `MAX_UPLOAD_SIZE_MB` | Maximum uploaded file size in MB (`1..500`) | `20` | Optional |
| `MAX_PDF_PAGES` | Maximum pages accepted per PDF (`1..10000`) | `500` | Optional |
| `CHUNK_SIZE` | Maximum characters per chunk (`1..20000`) | `1000` | Optional |
| `CHUNK_OVERLAP` | Character overlap between chunks (`< CHUNK_SIZE`) | `150` | Optional |
| `EMBEDDING_MODEL` | Sentence Transformers model name | `sentence-transformers/all-MiniLM-L6-v2` | Optional |
| `EMBEDDING_DIMENSION` | Vector dimension (`384` for `all-MiniLM-L6-v2`) | `384` | Optional |
| `EMBEDDING_DEVICE` | Torch inference device (`cpu`, etc.) | `cpu` | Optional |
| `RETRIEVAL_TOP_K` | Maximum candidates queried from `pgvector` (`1..50`) | `12` | Optional |
| `RETRIEVAL_MIN_SIMILARITY` | Minimum cosine similarity (`0.0..1.0`) required to keep a chunk | `0.25` | Optional |
| `RETRIEVAL_MAX_CONTEXT_CHUNKS` | Maximum chunks sent to prompt (`<= RETRIEVAL_TOP_K`) | `6` | Optional |
| `RETRIEVAL_MAX_CHUNKS_PER_DOCUMENT` | Diversity cap per document (`1..10`) | `3` | Optional |
| `RAG_MAX_CONTEXT_CHARS` | Total evidence character budget (`>= CHUNK_SIZE`) | `6000` | Optional |
| `RAG_MAX_QUESTION_CHARS` | Maximum user question length (`10..10000`) | `2000` | Optional |
| `LLM_PROVIDER` | Provider mode (`openai_compatible` or dev-only `mock`) | `openai_compatible` | Optional |
| `LLM_API_KEY` | Bearer API key for `openai_compatible` (placeholder values rejected) | `your_api_key_here` | **Required** for `openai_compatible` |
| `LLM_BASE_URL` | Base URL for OpenAI-compatible `/chat/completions` (`https://` remotely; `http://` loopback only) | `https://api.openai.com/v1` (OpenRouter: `https://openrouter.ai/api/v1`) | Optional |
| `LLM_MODEL` | Model ID passed to the OpenAI-compatible endpoint | `gpt-4o-mini` | Optional |
| `LLM_TIMEOUT_SECONDS` | HTTP timeout per LLM call (`> 0.5`, `<= 180.0`) | `30.0` | Optional |
| `LLM_MAX_OUTPUT_TOKENS` | Max completion tokens (`50..4096`) | `800` | Optional |
| `LLM_TEMPERATURE` | Sampling temperature (`0.0..1.0`) | `0.0` | Optional |
| `FRONTEND_PORT` | Host port mapped to Nginx (`eaka-frontend`) | `5173` | Optional |
| `VITE_API_BASE_URL` | Frontend build-time API base URL (empty in Docker so Nginx `/api` proxy is used) | `""` (Docker) / `http://localhost:8000` | Optional |

> **Using OpenRouter**: OpenRouter is supported through the existing `OpenAICompatibleLLMProvider`—no separate adapter is needed. Simply keep `LLM_PROVIDER=openai_compatible` and set `LLM_BASE_URL=https://openrouter.ai/api/v1`, `LLM_API_KEY=your_api_key_here`, and your chosen JSON-capable `LLM_MODEL`.

---

## Testing

### Backend (`pytest`)

Backend tests reside in [backend/tests](./backend/tests) and cover configuration validation, Argon2id/token security, CSRF, RBAC and tenant isolation, file validation/storage, extraction/chunking, embeddings, `pgvector` retrieval, prompt/citation validation, conversation APIs, and a real-model end-to-end RAG integration test (`@pytest.mark.integration`).

**Test Database Safety Guards** ([backend/tests/db_safety.py](./backend/tests/db_safety.py)):
- Refuses to execute if `APP_ENV=production`.
- Requires `TEST_DATABASE_ALLOW_TRUNCATE=true` before running migrations or truncating tables.
- Refuses to touch the configured development database name and enforces that the test database name ends with `_test`.

Run the backend test suite inside the running Docker `backend` container against an isolated `_test` database:

```bash
docker compose exec -T -e APP_ENV=development -e TEST_DATABASE_ALLOW_TRUNCATE=true backend sh -c 'export TEST_DATABASE_URL="postgresql+psycopg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@postgres:5432/enterprise_ai_knowledge_test"; python -m pytest -v'
```

Run only fast unit/API tests (excluding the `@pytest.mark.integration` real-model test) or only the integration test:

```bash
# Fast suite (skips @pytest.mark.integration)
docker compose exec -T -e APP_ENV=development -e TEST_DATABASE_ALLOW_TRUNCATE=true backend sh -c 'export TEST_DATABASE_URL="postgresql+psycopg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@postgres:5432/enterprise_ai_knowledge_test"; python -m pytest -v -m "not integration"'

# Real all-MiniLM-L6-v2 + pgvector RAG integration test only
docker compose exec -T -e APP_ENV=development -e TEST_DATABASE_ALLOW_TRUNCATE=true backend sh -c 'export TEST_DATABASE_URL="postgresql+psycopg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@postgres:5432/enterprise_ai_knowledge_test"; python -m pytest -v -m integration'
```

*(Note: Ensure the `enterprise_ai_knowledge_test` database exists in PostgreSQL before running integration tests against it.)*

### Frontend (`Vitest` + `Testing Library`)

Frontend tests reside in [frontend/src/__tests__](./frontend/src/__tests__) using `Vitest`, `@testing-library/react`, `@testing-library/jest-dom`, and `jsdom`, alongside TypeScript type-checking and ESLint:

```bash
cd frontend
npm install
npm run typecheck
npm run lint
npm run test
npm run build
```

*(On Windows PowerShell, use `npm.cmd` if execution policy restricts `npm.ps1`.)*

---

## Limitations and Future Improvements

### Current Limitations
- **Supported File Formats**: Only text-based `.pdf` and UTF-8 `.txt` files are accepted (`<= 20 MB`, `<= 500` PDF pages). Office formats (`.docx`, `.xlsx`, `.csv`, HTML, Markdown) are not implemented.
- **No OCR for Scanned PDFs**: Image-only or scanned PDFs contain no extractable text layer and are rejected with `NO_EXTRACTABLE_TEXT`.
- **In-Process Background Ingestion**: Document extraction and embedding run in FastAPI `BackgroundTasks`; jobs in progress are not persisted in an external task queue across container restarts.
- **Single-Node Local Storage**: Uploaded files are written to the local filesystem / Docker volume (`eaka_document_storage`) rather than distributed object storage (such as S3).
- **Generic Meta-Questions & Pure Vector Thresholding**: Because retrieval compares dense query embeddings only against chunk content (`RETRIEVAL_MIN_SIMILARITY=0.25`) without filename/metadata matching or summary-intent routing, overly generic questions (e.g., *"What does my document contain?"*) can score below `0.25` and trigger abstention even when a completed document exists, whereas subject-specific questions score cleanly.
- **External LLM Dependencies**: `OpenAICompatibleLLMProvider` requires network reachability, JSON-mode support (`response_format={"type": "json_object"}`), and sufficient provider quota/rate limits; free-tier APIs may introduce latency or HTTP `429` throttling, and responses are non-streaming.
- **Local Runtime Scope**: No automated email delivery is implemented for organization invitations (tokens are returned once to the admin UI), and production deployment requires external TLS termination, `APP_ENV=production`, hardened CORS origins, and managed database/storage backups.

### Potential Future Improvements
- OCR pipeline fallback for scanned PDFs and support for additional document formats (Markdown, DOCX).
- Durable task queue (e.g., Celery/Dramatiq/Arq) for document ingestion retries across worker restarts.
- Hybrid retrieval (BM25 lexical + `pgvector` dense search), filename/title metadata indexing, and summary-intent handling for broad document-overview queries.
- Optional cross-encoder reranking and Server-Sent Events (SSE) token streaming for chat responses.
- Object storage backend implementing `FileStorageService` (S3-compatible) and automated invitation email delivery.

---

## Engineering Concepts Demonstrated

- **Full-Stack Architecture**: End-to-end TypeScript React SPA integrated with a Python FastAPI modular monolith behind an Nginx reverse proxy.
- **REST API Design**: Clear schema validation, pagination, streaming file downloads, and consistent HTTP error semantics.
- **Authentication & RBAC**: Argon2id hashing, opaque `HttpOnly` cookie sessions, constant-time CSRF checks, multi-org switching, and strict private ownership boundaries.
- **Relational Database Design**: Normalized PostgreSQL schema with composite foreign keys, check constraints, and reversible Alembic migrations.
- **Vector Search & Embeddings**: Local CPU sentence embeddings (`all-MiniLM-L6-v2`) stored and queried in PostgreSQL via `pgvector`.
- **RAG Engineering**: Paragraph-aware chunking, relevance thresholds, Jaccard deduplication, character budgets, prompt-injection delimiters, citation ID validation, and abstention handling.
- **Vendor-Agnostic LLM Integration**: Abstract `LLMProvider` contract supporting OpenAI-compatible HTTP endpoints and isolated test mocks.
- **Dockerization & Automated Testing**: Multi-stage Dockerfiles, Compose health checks and volumes, isolated `_test` DB safety guards in Pytest, and Vitest UI testing.

---

## Author

- **Meet Dudhat** — [github.com/meetdudhat007](https://github.com/meetdudhat007)
