# Architecture & Development Documentation

This directory holds architecture, database, AI/ML, API, security, and testing documentation for **Enterprise AI Knowledge Assistant**.

## Documents

- [03-Database-Design.md](./03-Database-Design.md) — Relational schema, constraints, indexes, relationships, `pgvector` columns, and Alembic migrations.
- [04-API-Documentation.md](./04-API-Documentation.md) — Implemented REST endpoints, cookie/CSRF authentication, and document ingestion APIs.
- [05-AI-ML-Architecture.md](./05-AI-ML-Architecture.md) — Extraction, text cleaning, chunking strategy, embedding generation (`all-MiniLM-L6-v2`), and `pgvector` storage.
- [06-Security-Design.md](./06-Security-Design.md) — Argon2id hashing, opaque sessions, CSRF, multi-tenant RBAC, and private-by-default document security.
- [07-Testing-Strategy.md](./07-Testing-Strategy.md) — Test database isolation, unit/integration/security/real-model tests, and verification commands.

## Current Phase

- **Phase 4: Document Management, Ingestion, Chunking, Embeddings & Vector Storage**
  - Multi-layer PDF and UTF-8 TXT validation, private local file storage, PyMuPDF/UTF-8 extraction, non-destructive cleaning, overlapping paragraph-aware chunking, 384-dimensional embeddings via `sentence-transformers/all-MiniLM-L6-v2`, and `pgvector` persistence.
