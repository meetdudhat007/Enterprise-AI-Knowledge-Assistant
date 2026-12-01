# Enterprise AI Knowledge Assistant

A multi-user enterprise AI Knowledge Assistant built as a **modular monolith**.

## Problem Statement

Organizations store critical knowledge across scattered internal PDF and text documents, making it slow for employees to find accurate answers. At the same time, enterprise teams require strict organization-level isolation and private-by-default document access—meaning unauthorized document chunks must never leak across workspaces or into LLM prompts.

This project will allow employees to belong to one or more organizations, upload private PDF/TXT documents, process them into chunks and embeddings, and ask natural-language questions with cited, organization-isolated answers.

## Current Development Phase

**Phase 3: Backend Foundation, Authentication and Authorization (Verified)**

Implemented in the repository:
- Modular monolith directory structure (`backend/`, `frontend/`, `infrastructure/`, `docs/`).
- PostgreSQL 16 + `pgvector` (`0.8.7`) containerized via Docker Compose.
- Alembic database migrations (`c5767214031a`) creating `organizations`, `users`, `memberships`, `user_sessions`, and `organization_invitations`.
- Argon2id password hashing, opaque database-backed `HttpOnly` cookie sessions, and `X-CSRF-Token` protection.
- Organization registration, login, logout, password change, organization switching, member listing/management, and single-use invitations with server-side RBAC (`organization_admin`, `member`).
- Minimal React + TypeScript + Vite connectivity dashboard preserved from Phase 2.

> **Note:** Document uploads, text extraction, embeddings, RAG, LLM integration, and chat history are **not yet implemented** and belong to subsequent phases.

---

## Technology Stack

- **Backend**: Python 3.12, FastAPI, Uvicorn, Pydantic v2 & Pydantic Settings, SQLAlchemy 2.0.x, Psycopg 3, Alembic, Argon2id (`argon2-cffi`), `email-validator`, Pytest, HTTPX
- **Frontend**: React 18, TypeScript, Vite, Vitest
- **Database & Infrastructure**: PostgreSQL 16, `pgvector`, Docker Desktop, Docker Compose v2, WSL2, Git, GitHub

---

## Project Structure

```text
Enterprise-AI-Knowledge-Assistant/
├── backend/
│   ├── alembic/
│   │   ├── versions/
│   │   │   └── c5767214031a_create_phase_3_auth_and_organization_.py
│   │   ├── env.py
│   │   └── script.py.mako
│   ├── app/
│   │   ├── api/
│   │   │   ├── auth.py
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
│   │   │   ├── membership.py
│   │   │   ├── organization.py
│   │   │   ├── organization_invitation.py
│   │   │   ├── user.py
│   │   │   └── user_session.py
│   │   ├── schemas/
│   │   │   ├── auth.py
│   │   │   ├── invitation.py
│   │   │   ├── membership.py
│   │   │   ├── organization.py
│   │   │   └── user.py
│   │   ├── services/
│   │   │   ├── auth_service.py
│   │   │   ├── invitation_service.py
│   │   │   └── organization_service.py
│   │   └── main.py
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── test_auth_api.py
│   │   ├── test_config.py
│   │   ├── test_csrf.py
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
│   ├── 06-Security-Design.md
│   └── README.md
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/StatusCard.tsx
│   │   ├── pages/HomePage.tsx
│   │   ├── services/api.ts
│   │   ├── types/health.ts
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

Copy `.env.example` to `.env` in the repository root and set a local development `POSTGRES_PASSWORD` (required by both Docker Compose and the backend):

```powershell
Copy-Item .env.example .env
```

> **Security note:** Never commit `.env`, real credentials, session tokens, invitation tokens, or API keys. Never place secrets in `VITE_*` frontend variables.

---

## 2. Start PostgreSQL (`pgvector`) & Run Migrations

```powershell
docker compose up -d
```

Apply Alembic migrations to create the Phase 3 tables:

```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
```

Useful database commands:

```powershell
docker compose ps
docker compose logs -f postgres
docker compose exec -T postgres psql -U eaka_user -d enterprise_ai_knowledge -c "SELECT 1;"
docker compose exec -T postgres psql -U eaka_user -d enterprise_ai_knowledge -c "\dx"
docker compose down
```

> **WARNING:** Never run `docker compose down -v` unless you intentionally want to **permanently delete all local database data** in the `eaka_postgres_data` volume.

---

## 3. Start the Backend (FastAPI)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- OpenAPI / Swagger UI: `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/api/health`
- Database Health Check: `http://127.0.0.1:8000/api/health/database`

### Authentication & CSRF Behavior

Authenticated routes use an `HttpOnly` opaque session cookie (`eaka_session`) and a readable CSRF cookie (`eaka_csrf`). State-changing requests (`POST`, `PUT`, `PATCH`, `DELETE`) on authenticated endpoints require the `X-CSRF-Token` header matching the `eaka_csrf` cookie. See [docs/04-API-Documentation.md](./docs/04-API-Documentation.md) and [docs/06-Security-Design.md](./docs/06-Security-Design.md) for details.

---

## 4. Start & Build the Frontend (React + Vite)

In a separate PowerShell terminal:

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

---

## 5. Run Backend Tests (Isolated Test Database)

Integration tests run against an isolated PostgreSQL `_test` database (never the development database) and require explicit opt-in via `TEST_DATABASE_ALLOW_TRUNCATE=true`. Execution is blocked if `APP_ENV=production`, if the test database name matches the development database name, or if the database name does not end with `_test`.

```powershell
docker compose exec -T postgres psql -U eaka_user -d enterprise_ai_knowledge -c "CREATE DATABASE enterprise_ai_knowledge_test;"
$env:TEST_DATABASE_URL = "postgresql+psycopg://eaka_user:eaka_local_dev_password@127.0.0.1:5432/enterprise_ai_knowledge_test"
$env:TEST_DATABASE_ALLOW_TRUNCATE = "true"
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Current Limitations & Upcoming Phases

- **Not yet implemented**: Document upload, PDF/TXT extraction, text chunking, embedding generation, vector retrieval/RAG, LLM integration, AI chat, conversation history, email invitation delivery, and full frontend auth UI.
- **Upcoming phases**:
  1. **Phase 4**: Document upload, text extraction, chunking, embeddings (`pgvector`), and owner-isolated document authorization.
  2. **Phase 5**: RAG pipeline with citations, page references, and private conversation history.
  3. **Phase 6**: Full React authentication, organization management, and AI chat UI.
