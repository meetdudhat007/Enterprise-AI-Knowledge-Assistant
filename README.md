# Enterprise AI Knowledge Assistant

A multi-user enterprise AI Knowledge Assistant built as a **modular monolith**.

## Problem Statement

Organizations store critical knowledge across scattered internal PDF and text documents, making it slow for employees to find accurate answers. At the same time, enterprise teams require strict organization-level isolation and private-by-default document access—meaning unauthorized document chunks must never leak across workspaces or into LLM prompts.

This project will allow employees to belong to an organization, upload private PDF/TXT documents, process them into chunks and embeddings, and ask natural-language questions with cited, organization-isolated answers.

## Current Development Phase

**Phase 2: Development Environment Setup**

This repository currently contains the foundational infrastructure only:
- Modular monolith directory structure (`backend/`, `frontend/`, `infrastructure/`, `docs/`).
- Containerized PostgreSQL 16 with `pgvector` enabled via Docker Compose.
- Minimal FastAPI backend with Pydantic configuration, SQLAlchemy 2.x engine/session setup, Alembic migration scaffolding, CORS, logging, and health endpoints.
- Minimal React + TypeScript + Vite frontend displaying live backend and database connectivity status.

---

## Technology Stack

- **Backend**: Python 3.11+, FastAPI, Uvicorn, Pydantic / Pydantic Settings, SQLAlchemy 2, Psycopg 3, Alembic, Pytest
- **Frontend**: React 18, TypeScript, Vite, Vitest
- **Database**: PostgreSQL 16 + `pgvector` extension (Docker Compose)
- **Infrastructure**: Docker, Docker Compose, Git, GitHub

---

## Project Structure

```text
Enterprise-AI-Knowledge-Assistant/
├── backend/
│   ├── alembic/
│   │   ├── versions/
│   │   ├── env.py
│   │   └── script.py.mako
│   ├── app/
│   │   ├── api/
│   │   │   └── health.py
│   │   ├── core/
│   │   │   └── config.py
│   │   ├── database/
│   │   │   └── connection.py
│   │   └── main.py
│   ├── tests/
│   │   └── test_health.py
│   ├── alembic.ini
│   └── pyproject.toml
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/
│   │   │   └── StatusCard.tsx
│   │   ├── pages/
│   │   │   └── HomePage.tsx
│   │   ├── services/
│   │   │   └── api.ts
│   │   ├── types/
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
│   ├── database/
│   │   └── init.sql
│   └── docker/
├── docs/
│   └── README.md
├── .env.example
├── .gitignore
├── docker-compose.yml
└── README.md
```

---

## Prerequisites (Windows / PowerShell)

Ensure the following tools are installed and available on your `PATH`:

- **Git** (`git --version`)
- **Python 3.11+** (`python --version`)
- **Node.js 20+ & npm** (`node --version`, `npm --version`)
- **Docker Desktop** with Docker Compose v2 (`docker --version`, `docker compose version`)

---

## 1. Configure Environment Variables

Copy `.env.example` to `.env` in the repository root and adjust local development values if needed:

```powershell
Copy-Item .env.example .env
```

> **Security note:** Never commit `.env`, real credentials, or API keys. Never place database credentials or private secrets in `VITE_*` frontend variables.

---

## 2. Start & Manage PostgreSQL (`pgvector`)

### Start the database container

```powershell
docker compose up -d
```

### Check container status and health

```powershell
docker compose ps
```

### Inspect database logs

```powershell
docker compose logs -f postgres
```

### Verify PostgreSQL and `pgvector`

```powershell
docker compose exec postgres psql -U eaka_user -d enterprise_ai_knowledge -c "SELECT 1;"
docker compose exec postgres psql -U eaka_user -d enterprise_ai_knowledge -c "\dx vector"
```

### Stop the database container (preserves data volume)

```powershell
docker compose down
```

### Reset the development database

> **WARNING:** The `-v` flag permanently **deletes the Docker volume (`eaka_postgres_data`) and all local database data**.

```powershell
docker compose down -v
docker compose up -d
```

---

## 3. Start the Backend (FastAPI)

Create a virtual environment, install dependencies, and start Uvicorn:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Backend URLs:
- API Root / Docs: `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/api/health`
- Database Health Check: `http://127.0.0.1:8000/api/health/database`

---

## 4. Start the Frontend (React + Vite)

In a new PowerShell terminal:

```powershell
cd frontend
npm install
npm run dev
```

Frontend URL:
- App: `http://localhost:5173`

---

## 5. Run Tests & Build Frontend

### Backend tests (Pytest)

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

### Frontend type-check and production build

```powershell
cd frontend
npm run typecheck
npm run build
```

---

## 6. Verify Database Connectivity

1. Ensure PostgreSQL is running and healthy (`docker compose ps`).
2. Ensure the backend is running (`uvicorn app.main:app --reload`).
3. Request the database health endpoint:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health/database
```

Expected response:

```json
{
  "status": "ok",
  "database": "connected"
}
```

4. Open `http://localhost:5173` in your browser and confirm **Frontend: Running**, **Backend: Connected**, and **Database: Connected**.

---

## Common Startup & Configuration Errors

- **Windows Store `python.exe` stub error**: Disable the Microsoft Store Python app execution aliases in Windows Settings (*Apps -> Advanced app settings -> App execution aliases*) after installing Python from python.org or `winget`.
- **PowerShell script execution policy blocks `.venv\Scripts\Activate.ps1`**: Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once in PowerShell.
- **Database `disconnected` (HTTP 503)**: Confirm Docker Desktop is running, `docker compose ps` shows `postgres` as `healthy`, and `.env` `DATABASE_URL` matches `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_PORT`, and `POSTGRES_DB`.
- **CORS error in browser**: Ensure `CORS_ORIGINS` in `.env` includes the exact frontend origin (e.g., `http://localhost:5173`).

---

## Current Limitations (Not Yet Implemented)

- No user authentication, registration, or session/JWT management.
- No organization/workspace multi-tenancy or RBAC enforcement.
- No database tables or Alembic migration revisions yet.
- No PDF/TXT document upload, text extraction, chunking, or embedding generation.
- No LLM integration, RAG pipeline, or AI chat interface.

## Upcoming Development Phases

1. **Database Schema & Migrations**: Organizations, users, documents, chunks (`vector` column), conversations, and messages via Alembic.
2. **Authentication & RBAC**: Registration, login, and strict organization/owner isolation.
3. **Document Ingestion**: PDF/TXT upload, text extraction, chunking, and embeddings.
4. **RAG & AI Chat**: Retrieval-augmented generation with citations, page references, and private conversation history.
