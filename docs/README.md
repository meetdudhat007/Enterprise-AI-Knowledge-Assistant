# Architecture & Development Documentation

This directory holds architecture, database, AI/ML, API, security, and testing documentation for **Enterprise AI Knowledge Assistant**.

## Documents

- [03-Database-Design.md](./03-Database-Design.md) — Relational schema, constraints, indexes, relationships, `pgvector` columns, and Alembic migrations.
- [04-API-Documentation.md](./04-API-Documentation.md) — Implemented REST endpoints, cookie/CSRF authentication, and document ingestion APIs.
- [05-AI-ML-Architecture.md](./05-AI-ML-Architecture.md) — Extraction, text cleaning, chunking strategy, embedding generation (`all-MiniLM-L6-v2`), and `pgvector` storage.
- [06-Security-Design.md](./06-Security-Design.md) — Argon2id hashing, opaque sessions, CSRF, multi-tenant RBAC, and private-by-default document security.
- [07-Testing-Strategy.md](./07-Testing-Strategy.md) — Test database isolation, unit/integration/security/real-model tests, and verification commands.
- [08-Frontend-Architecture.md](./08-Frontend-Architecture.md) — Warm Modern Software design tokens, React pages, cookie/CSRF API client, and frontend testing guide.

## Current Phase

- **Phase 6: Frontend Application, Authentication, Dashboard & AI Chat**
  - Responsive React 18 + TypeScript + Vite SPA covering authentication, workspace switching, owner-only document ingestion, grounded RAG chat with verified source citations and abstention states, organization RBAC/invitations, and account security settings.
