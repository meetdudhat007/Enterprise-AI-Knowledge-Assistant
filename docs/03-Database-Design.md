# Database Design (Phase 3)

## Overview

Phase 3 establishes the multi-tenant identity, session, and invitation schema on **PostgreSQL 16** while preserving the **`pgvector`** extension (`0.8.7`) enabled during Phase 2.

All application primary keys are `UUID`s, all timestamps are timezone-aware UTC (`TIMESTAMP WITH TIME ZONE`), and schema evolution is managed exclusively through **Alembic** (`backend/alembic/`).

---

## Tables

### 1. `organizations`
Represents an isolated tenant workspace.
- `id` (`UUID`, PK)
- `name` (`VARCHAR(255)`, NOT NULL, check `length(btrim(name)) > 0`)
- `created_at`, `updated_at` (`TIMESTAMPTZ`, NOT NULL)
- Indexes: `organizations_pkey`, `ix_organizations_name`

### 2. `users`
Represents a globally identified user account.
- `id` (`UUID`, PK)
- `email` (`VARCHAR(320)`, NOT NULL, UNIQUE, checks `length(btrim(email)) > 0` and `email = lower(email)`)
- `full_name` (`VARCHAR(255)`, NOT NULL, check `length(btrim(full_name)) > 0`)
- `password_hash` (`TEXT`, NOT NULL — Argon2id PHC string)
- `is_active` (`BOOLEAN`, NOT NULL, default `true`)
- `created_at`, `updated_at` (`TIMESTAMPTZ`, NOT NULL)
- Indexes: `users_pkey`, `users_email_key`

### 3. `memberships`
Associates a `user` with an `organization` and a role (`organization_admin` or `member`). Supports multi-organization membership while enforcing at most one membership per `(organization_id, user_id)`.
- `id` (`UUID`, PK)
- `organization_id` (`UUID`, FK -> `organizations.id`, `ON DELETE RESTRICT`, NOT NULL)
- `user_id` (`UUID`, FK -> `users.id`, `ON DELETE RESTRICT`, NOT NULL)
- `role` (`VARCHAR(32)`, NOT NULL, check `role IN ('organization_admin', 'member')`)
- `is_active` (`BOOLEAN`, NOT NULL, default `true`)
- `created_at`, `updated_at` (`TIMESTAMPTZ`, NOT NULL)
- Constraints & Indexes: `memberships_pkey`, `uq_memberships_org_user`, `ix_memberships_organization_id`, `ix_memberships_user_id`

### 4. `user_sessions`
Stores database-backed opaque session and CSRF token hashes (raw tokens are never persisted).
- `id` (`UUID`, PK)
- `user_id` (`UUID`, FK -> `users.id`, `ON DELETE RESTRICT`, NOT NULL)
- `active_organization_id` (`UUID`, FK -> `organizations.id`, `ON DELETE SET NULL`, nullable)
- `session_token_hash` (`VARCHAR(64)`, NOT NULL, UNIQUE — SHA-256 hex digest)
- `csrf_token_hash` (`VARCHAR(64)`, NOT NULL — SHA-256 hex digest)
- `created_at`, `expires_at`, `last_seen_at` (`TIMESTAMPTZ`, NOT NULL)
- `revoked_at` (`TIMESTAMPTZ`, nullable)
- Indexes: `user_sessions_pkey`, `user_sessions_session_token_hash_key`, `ix_user_sessions_user_id`, `ix_user_sessions_active_organization_id`, `ix_user_sessions_expires_at`

### 5. `organization_invitations`
Stores single-use, expiring organization invitations (only the SHA-256 hash of the token is stored).
- `id` (`UUID`, PK)
- `organization_id` (`UUID`, FK -> `organizations.id`, `ON DELETE RESTRICT`, NOT NULL)
- `email` (`VARCHAR(320)`, NOT NULL, check `email = lower(email)`)
- `role` (`VARCHAR(32)`, NOT NULL, check `role IN ('organization_admin', 'member')`)
- `invitation_token_hash` (`VARCHAR(64)`, NOT NULL, UNIQUE)
- `created_by_membership_id` (`UUID`, FK -> `memberships.id`, `ON DELETE RESTRICT`, NOT NULL)
- `expires_at`, `created_at` (`TIMESTAMPTZ`, NOT NULL)
- `accepted_at`, `revoked_at` (`TIMESTAMPTZ`, nullable)
- Indexes: `organization_invitations_pkey`, `organization_invitations_invitation_token_hash_key`, `ix_org_invitations_organization_id`, `ix_org_invitations_email`, `ix_org_invitations_expires_at`

---

### 6. `documents` (Phase 4)
Stores private document metadata, SHA-256 content hashes, storage keys, and ingestion status.
- `id` (`UUID`, PK)
- `organization_id` (`UUID`, FK -> `organizations.id`, `ON DELETE RESTRICT`, NOT NULL)
- `owner_id` (`UUID`, FK -> `users.id`, `ON DELETE RESTRICT`, NOT NULL)
- `original_filename` (`VARCHAR(255)`, NOT NULL, sanitized display name)
- `storage_key` (`VARCHAR(512)`, NOT NULL, UNIQUE, independent UUID-based key)
- `file_extension` (`VARCHAR(16)`, NOT NULL, check `IN ('pdf', 'txt')`)
- `mime_type` (`VARCHAR(128)`, NOT NULL)
- `file_size_bytes` (`BIGINT`, NOT NULL, check `> 0`)
- `file_hash` (`VARCHAR(64)`, NOT NULL — SHA-256 hex digest)
- `processing_status` (`VARCHAR(32)`, NOT NULL, check `IN ('uploaded', 'processing', 'completed', 'failed')`)
- `processing_error_code` (`VARCHAR(64)`, nullable)
- `processing_error_message` (`VARCHAR(500)`, nullable)
- `page_count` (`INTEGER`, nullable), `chunk_count` (`INTEGER`, NOT NULL, default `0`)
- `embedding_model` (`VARCHAR(255)`, nullable)
- `created_at`, `updated_at`, `processing_started_at`, `processing_completed_at` (`TIMESTAMPTZ`)
- Constraints & Indexes: `uq_documents_org_owner_hash` on `(organization_id, owner_id, file_hash)`, `uq_documents_id_org_owner` on `(id, organization_id, owner_id)`, `ix_documents_org_owner_created`, `ix_documents_org_owner_status`, `ix_documents_file_hash`

### 7. `document_chunks` (Phase 4)
Stores cleaned text chunks, page metadata, and 384-dimensional `pgvector` embeddings.
- `id` (`UUID`, PK)
- `document_id` (`UUID`, FK -> `documents.id`, `ON DELETE CASCADE`, NOT NULL)
- `organization_id` (`UUID`, FK -> `organizations.id`, `ON DELETE RESTRICT`, NOT NULL)
- `owner_id` (`UUID`, FK -> `users.id`, `ON DELETE RESTRICT`, NOT NULL)
- `chunk_index` (`INTEGER`, NOT NULL, check `>= 0`)
- `content` (`TEXT`, NOT NULL, check `length(btrim(content)) > 0`)
- `page_start`, `page_end` (`INTEGER`, nullable; valid range check when present)
- `character_count` (`INTEGER`, NOT NULL, check `> 0`)
- `embedding` (`vector(384)`, NOT NULL)
- `embedding_model` (`VARCHAR(255)`, NOT NULL)
- `created_at` (`TIMESTAMPTZ`, NOT NULL)
- Constraints & Indexes: composite FK `fk_document_chunks_doc_org_owner` referencing `documents(id, organization_id, owner_id)` (`ON DELETE CASCADE`) guaranteeing chunk ownership cannot diverge from parent document, `uq_document_chunks_doc_index` on `(document_id, chunk_index)`, `ix_document_chunks_document_id`, `ix_document_chunks_org_owner`

### 8. `conversations` (Phase 5)
Stores private user conversations scoped strictly to one owner within one organization.
- `id` (`UUID`, PK)
- `organization_id` (`UUID`, FK -> `organizations.id`, `ON DELETE RESTRICT`, NOT NULL)
- `owner_id` (`UUID`, FK -> `users.id`, `ON DELETE RESTRICT`, NOT NULL)
- `title` (`VARCHAR(255)`, NOT NULL, check `length(btrim(title)) > 0`)
- `created_at`, `updated_at` (`TIMESTAMPTZ`, NOT NULL)
- Constraints & Indexes: `uq_conversations_id_org_owner` on `(id, organization_id, owner_id)`, `ix_conversations_org_owner_updated`

### 9. `messages` (Phase 5)
Stores private conversation turns (`user` and `assistant`) and backend-validated citations.
- `id` (`UUID`, PK)
- `conversation_id` (`UUID`, FK -> `conversations.id`, `ON DELETE CASCADE`, NOT NULL)
- `organization_id` (`UUID`, FK -> `organizations.id`, `ON DELETE RESTRICT`, NOT NULL)
- `owner_id` (`UUID`, FK -> `users.id`, `ON DELETE RESTRICT`, NOT NULL)
- `role` (`VARCHAR(16)`, NOT NULL, check `IN ('user', 'assistant')`)
- `content` (`TEXT`, NOT NULL, check `length(btrim(content)) > 0`)
- `answer_status` (`VARCHAR(32)`, nullable, check `IN ('answered', 'insufficient_evidence', 'no_relevant_documents')`)
- `citations_json` (`JSONB`, NOT NULL, validated source metadata only)
- `model_name` (`VARCHAR(255)`, nullable)
- `created_at` (`TIMESTAMPTZ`, NOT NULL)
- Constraints & Indexes: composite FK `fk_messages_conv_org_owner` referencing `conversations(id, organization_id, owner_id)` (`ON DELETE CASCADE`), `ix_messages_conversation_created`, `ix_messages_org_owner`

---

## Relationships & Delete Safety

- `Organization` has many `Membership`s and `OrganizationInvitation`s.
- `User` has many `Membership`s and `UserSession`s.
- `Membership` references one `Organization` and one `User`, and tracks `created_invitations`.
- Foreign keys use `ON DELETE RESTRICT` across audit-critical relationships (`organizations`, `users`, `memberships`) so accounts/workspaces are deactivated (`is_active = false`) rather than hard-deleted.

---

## Migrations

Alembic revisions:
- `c5767214031a` (`create phase 3 auth and organization tables`)
- `cdb9e6056b37` (`create phase 4 documents and document_chunks tables`) — ensures `CREATE EXTENSION IF NOT EXISTS vector` and creates `documents` and `document_chunks` (`vector(384)`).
- `1fd83c59518e` (`create phase 5 conversations and messages tables`) — creates `conversations` and `messages` (`JSONB` citations, composite `(conversation_id, organization_id, owner_id)` FK cascade).

```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head   # Apply migrations
.\.venv\Scripts\python.exe -m alembic current        # Inspect active revision
```

## Isolated Integration Test Database

Pytest integration fixtures ([`backend/tests/conftest.py`](../backend/tests/conftest.py) and [`backend/tests/db_safety.py`](../backend/tests/db_safety.py)) run Alembic migrations and table truncation exclusively against an isolated `_test` database, and refuse execution if `APP_ENV=production`, if the test database name matches the development database (regardless of host/port), if the name lacks the `_test` suffix, or if `TEST_DATABASE_ALLOW_TRUNCATE=true` is not explicitly set.
