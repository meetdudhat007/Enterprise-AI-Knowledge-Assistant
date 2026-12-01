# Architecture & Development Documentation

This directory holds architecture, database, API, and security documentation for **Enterprise AI Knowledge Assistant**.

## Documents

- [03-Database-Design.md](./03-Database-Design.md) — Phase 3 relational schema, constraints, indexes, relationships, and Alembic migrations.
- [04-API-Documentation.md](./04-API-Documentation.md) — Implemented REST endpoints, cookie authentication, CSRF headers, and status codes.
- [06-Security-Design.md](./06-Security-Design.md) — Argon2id password hashing, opaque sessions, CSRF protection, multi-tenant isolation, and RBAC.

## Current Phase

- **Phase 3: Backend Foundation, Authentication and Authorization**
  - Relational identity & multi-tenancy tables (`organizations`, `users`, `memberships`, `user_sessions`, `organization_invitations`) managed via Alembic.
  - Database-backed opaque cookie sessions with CSRF double-submit + server-hash validation.
  - Organization-scoped RBAC (`organization_admin`, `member`) and single-use invitation workflow.
