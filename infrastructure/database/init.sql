-- Phase 2 initialization script: enable pgvector extension.
-- Application tables (users, organizations, documents, etc.) will be managed
-- via Alembic migrations in subsequent development phases.
CREATE EXTENSION IF NOT EXISTS vector;

