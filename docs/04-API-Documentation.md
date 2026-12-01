# API Documentation (Phase 3)

Base prefix: `/api`  
Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

## Authentication & CSRF Model

- **Session Cookie (`eaka_session`)**: `HttpOnly`, `SameSite=Lax` (configurable), `Secure=true` outside local development/test. Contains a 256-bit random opaque token. Never returned in JSON bodies or stored in `localStorage`.
- **CSRF Cookie (`eaka_csrf`)**: Readable by the frontend (`HttpOnly=false`), same path/expiration/SameSite/Secure policy.
- **State-Changing Requests (`POST`, `PUT`, `PATCH`, `DELETE`)**: Cookie-authenticated requests must include the header:
  ```http
  X-CSRF-Token: <value from eaka_csrf cookie>
  ```
- **Frontend `fetch` usage**: Send `credentials: "include"` on all API calls and copy the `eaka_csrf` cookie into the `X-CSRF-Token` header for state-changing requests.

---

## Health Endpoints

| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Public | Application liveness check (`{"status": "ok", "application": ...}`). |
| `GET` | `/api/health/database` | Public | Executes `SELECT 1` against PostgreSQL (`200` connected, `503` disconnected). |

---

## Authentication Endpoints (`/api/auth`)

| Method | Path | Auth / CSRF | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/register` | Public | Atomically creates an organization, user, `organization_admin` membership, and session cookies (`201`). |
| `POST` | `/api/auth/login` | Public | Validates email & Argon2id password, rejects inactive accounts with generic `401`, sets cookies (`200`). |
| `POST` | `/api/auth/logout` | Session + CSRF | Revokes the active session in `user_sessions` and clears cookies (`200`). |
| `GET` | `/api/auth/me` | Session | Returns `user`, `active_organization`, and `memberships` (`200`). |
| `POST` | `/api/auth/switch-organization` | Session + CSRF | Verifies active membership in target `organization_id`, updates session, rotates CSRF cookie (`200`). |
| `POST` | `/api/auth/change-password` | Session + CSRF | Verifies `current_password`, updates Argon2id hash, revokes all active user sessions, clears cookies (`200`). |
| `POST` | `/api/auth/accept-invitation` | Conditional | Accepts single-use `invitation_token`. New users supply `full_name` & `password`; existing users must be authenticated with matching email (+ CSRF) (`200`). |

---

## Organization & Membership Endpoints (`/api/organizations`)

All endpoints below derive the organization strictly from the verified `active_organization_id` and active `Membership` of the current session.

| Method | Path | Role Required | CSRF | Description |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/organizations/current` | Active member | No | Returns active organization metadata (`200`). |
| `GET` | `/api/organizations/current/members` | Active member | No | Paginated (`limit`, `offset`) list of safe member profiles in the active organization (`200`). |
| `PATCH` | `/api/organizations/current/members/{membership_id}` | `organization_admin` | Yes | Updates member `role` and/or `is_active` within active organization; protects the last active admin (`200`). |
| `POST` | `/api/organizations/current/invitations` | `organization_admin` | Yes | Creates a 48-hour invitation and returns `invitation_token` once (`201`). |
| `GET` | `/api/organizations/current/invitations` | `organization_admin` | No | Paginated list of organization invitations (never returns `invitation_token_hash`) (`200`). |
| `DELETE` | `/api/organizations/current/invitations/{invitation_id}` | `organization_admin` | Yes | Revokes a pending invitation in the active organization (`200`). |

---

## Document Management Endpoints (`/api/documents`, Phase 4)

All document endpoints require an authenticated session, an active user account, and an active membership in the session's verified `active_organization_id`. **Access is strictly owner-only**: organization administrators cannot view, download, retry, or delete another employee's private documents (`404` returned for unauthorized UUIDs).

| Method | Path | Auth / CSRF | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/documents` | Session + Membership + CSRF | `multipart/form-data` upload of `.pdf` or `.txt` (max 20 MB default). Returns `201` and starts background ingestion, or `200` (`is_duplicate: true`) if the same owner already uploaded the identical hash in the same organization. |
| `GET` | `/api/documents` | Session + Membership | Paginated (`limit`, `offset`, optional `processing_status`) list of the owner's documents in the active organization (`200`). |
| `GET` | `/api/documents/{document_id}` | Session + Membership | Owner-only document metadata and processing status (`200`; never exposes `storage_key` or embeddings). |
| `GET` | `/api/documents/{document_id}/status` | Session + Membership | Owner-only lightweight processing state and safe error summary (`200`). |
| `GET` | `/api/documents/{document_id}/download` | Session + Membership | Owner-only streaming download of original file with safe `Content-Disposition` (`200`). |
| `POST` | `/api/documents/{document_id}/retry` | Session + Membership + CSRF | Owner-only retry for `failed` documents (`200`). Rejects `completed` (`400`) and `processing` (`409`). |
| `DELETE` | `/api/documents/{document_id}` | Session + Membership + CSRF | Owner-only deletion removing document, chunks, `pgvector` embeddings, and physical stored file (`200`). |
