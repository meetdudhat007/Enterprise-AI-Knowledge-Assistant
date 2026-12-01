# Security Design (Phase 3)

## 1. Password Security
- **Algorithm**: Argon2id via `argon2-cffi` (`Type.ID`, `time_cost=3`, `memory_cost=65536`, `parallelism=2`, `hash_len=32`, `salt_len=16`).
- **Policy**: Minimum 12 characters, maximum 128 characters, without arbitrary character-class rules.
- **Data Protection**: Plaintext passwords and password hashes are never returned in API responses or written to logs.
- **Anti-Enumeration**: Failed logins (unknown email, bad password, or inactive user) run constant-work verification and return an identical `401` message (`"Invalid email or password."`).

## 2. Database-Backed Session Authentication
- Opaque 256-bit random tokens (`secrets.token_urlsafe(32)`) are issued upon login/registration/new-user invite acceptance.
- Only the **SHA-256 hash** (`session_token_hash`) is persisted in `user_sessions`.
- Session cookies use `HttpOnly=true`, `SameSite=lax`, explicit expiration (`SESSION_EXPIRE_HOURS=24`), and `Secure=true` by default in non-local environments.
- Every authenticated request checks `revoked_at IS NULL`, `expires_at > now`, and `user.is_active == True`.
- Changing a user's password revokes all active sessions for that user and clears cookies.

## 3. CSRF Protection
- Cookie-authenticated state-changing endpoints (`POST`, `PUT`, `PATCH`, `DELETE`) enforce the `verify_csrf_token` dependency.
- Clients must send `X-CSRF-Token` matching both the readable CSRF cookie and the server-stored `csrf_token_hash` using `hmac.compare_digest`.
- CSRF tokens are rotated on organization switching and authenticated invitation acceptance.

## 4. Multi-Tenant Isolation & RBAC
- Client-supplied organization IDs are never trusted without verifying an active `Membership` row linking `user_id` and `organization_id`.
- Every organization-scoped query filters explicitly by `Membership.organization_id == admin_membership.organization_id` (preventing IDOR/BOLA across organizations).
- `organization_admin` privileges are checked server-side via `require_organization_admin`.
- The last active `organization_admin` in an organization cannot be demoted or deactivated (protected using row-level `SELECT ... FOR UPDATE`).

## 5. Invitation Security
- Invitations use 256-bit random tokens stored strictly as SHA-256 hashes (`invitation_token_hash`).
- Raw invitation tokens are returned once at creation time and are never logged or returned in list endpoints.
- Invitations are single-use (`accepted_at`), time-limited (`48` hours default), and revocable (`revoked_at`).
- Existing users must authenticate with the matching normalized email before accepting an invitation.

## 6. Current Limitations (Planned for Later Phases)
- No email delivery provider is configured; administrators share generated invitation tokens manually in this MVP.
- Document ownership, RBAC for document/chunk access, and private chat history tables belong to Phases 4–5.
- Rate limiting / account lockout and production HTTPS reverse proxy configuration are deferred to later hardening/deployment phases.
