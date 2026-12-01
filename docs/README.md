# Architecture & Development Documentation

This directory holds architecture decision records, design notes, and phase documentation for **Enterprise AI Knowledge Assistant**.

## Current Phase

- **Phase 2: Development Environment Setup**
  - Modular monolith repository structure (`backend/`, `frontend/`, `infrastructure/`).
  - Containerized PostgreSQL 16 with `pgvector` extension enabled.
  - FastAPI backend skeleton with Pydantic settings, SQLAlchemy engine/session setup, Alembic migration scaffolding, and health endpoints.
  - React + TypeScript + Vite frontend skeleton with backend/database connectivity status display.

## Planned Modules (Subsequent Phases)

1. Database schema & Alembic migrations (organizations, users, documents, chunks, conversations, messages).
2. Authentication & organization-level RBAC / isolation.
3. Document ingestion pipeline (PDF/TXT extraction, chunking, embeddings).
4. Retrieval-Augmented Generation (RAG) & citation engine.
5. Chat UI & conversation history.

