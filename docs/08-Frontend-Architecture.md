# Frontend Architecture & UI Guide (Phase 6)

## 1. Technology Stack & Tooling

- **Framework**: React 18 (`react`, `react-dom`) + TypeScript (`strict: true`) + Vite 6
- **Typography**: Self-hosted `@fontsource/inter` (weights `400`, `500`, `600`, `700`) bundled offline with fallback stack `Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif`
- **Testing & Quality**: Vitest 2 (`jsdom`), `@testing-library/react`, `@testing-library/jest-dom`, ESLint 9 (`typescript-eslint`, `eslint-plugin-react-hooks`)

---

## 2. Approved Design System

- **Theme**: Warm Modern Software — Slate Blue & Soft Gray ([`tokens.css`](../frontend/src/styles/tokens.css), [`index.css`](../frontend/src/index.css))
- **Core Palette**:
  - Canvas background: `#F3F4F2` (with subtle inline SVG paper grain texture)
  - Primary text: `#252B30` | Secondary text: `#52616D`
  - Slate-blue accent: `#526D82` (primary buttons, active nav, selected sources, focus outlines)
  - Surfaces & dividers: `#FFFFFF` panels, `#E8EBED` secondary surfaces, `#D4D9DC` hairline borders
  - Semantic status tokens: Success `#276749`, Error `#B54747`, Warning `#A47737`
- **Responsive Breakpoints**:
  - Desktop (`>= 1280px`): Persistent sidebar + 3-column Chat workspace (history, thread, verified sources drawer)
  - Tablet (`<= 1120px`): Collapsible Verified Sources slide-over drawer
  - Mobile (`<= 900px` / `375px`): Slide-over mobile sidebar drawer, stacked forms/grids, history drawer toggle

---

## 3. Implemented Pages & Routes

| Route | Component | Access | Purpose |
| :--- | :--- | :--- | :--- |
| `/login` | `LoginPage` | Public | Email/password login, session-expired notice, redirect handling |
| `/register` | `RegisterPage` | Public | Initial organization & administrator registration |
| `/accept-invitation` | `AcceptInvitationPage` | Public / Auth | Single-use invitation token acceptance |
| `/unauthorized` | `UnauthorizedPage` | Public | Explicit access-restricted / missing-membership screen |
| `/` | `DashboardPage` | Authenticated | Workspace greeting, question entry point, quick actions, real document/conversation counts & recent lists |
| `/documents` | `DocumentsPage` | Authenticated | Owner-only `.pdf`/`.txt` drag-drop upload with `XHR` progress & abort, status filters, live status polling, retry, download, details panel, and delete confirmation |
| `/chat`, `/chat/:id` | `ChatPage` | Authenticated | Multi-turn private RAG chat, conversation switcher & deletion, inline citation pills (`S1..Sk`), Verified Sources drawer, and honest abstention banners |
| `/organization` | `OrganizationPage` | Authenticated | Workspace switcher, member directory, and admin-only role/status updates & single-use invitations |
| `/settings` | `SettingsPage` | Authenticated | Read-only profile details, change password (revokes sessions), sign out, and API/PostgreSQL health check |
| `/help` | `HelpPage` | Authenticated | Workspace privacy, supported file types, citations, and abstention guide |

---

## 4. Authentication & API Client Architecture

- **Centralized API client** ([`frontend/src/services/api.ts`](../frontend/src/services/api.ts)):
  - Sends `credentials: "include"` on every request so `HttpOnly` cookie `eaka_session` works without `localStorage` tokens.
  - Reads readable cookie `eaka_csrf` and attaches `X-CSRF-Token` on `POST`, `PUT`, `PATCH`, and `DELETE`.
  - Uses `XMLHttpRequest` for `POST /api/documents` to provide real upload percentage progress and cancellation.
  - Broadcasts unexpected `401` responses via `subscribeToUnauthorized` so [`AuthContext`](../frontend/src/context/AuthContext.tsx) transitions smoothly to `/login?expired=1`.
- **Vite dev proxy** ([`frontend/vite.config.ts`](../frontend/vite.config.ts)):
  - Proxies `/api/*` requests to `http://127.0.0.1:8000` when `VITE_API_BASE_URL` is unset, or targets `VITE_API_BASE_URL` when configured.

---

## 5. Known Limitations

- **Streaming**: The backend returns complete RAG answers rather than token streams, so the UI waits for the full validated response cleanly without fake typing animations.
- **Profile Editing & Org Creation**: No separate `PATCH /api/auth/me` or authenticated `POST /api/organizations` endpoint exists on the backend; profile fields are read-only and new workspaces are created via `/register`.
- **OCR**: Scanned PDFs without embedded text remain unsupported by backend extraction.
