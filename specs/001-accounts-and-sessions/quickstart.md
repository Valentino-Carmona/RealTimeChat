# Quickstart Validation Guide: Accounts and Sessions (`001-accounts-and-sessions`)

**Date**: 2026-12-22  
**Feature**: `001-accounts-and-sessions`  
**References**: [spec.md](spec.md) · [data-model.md](data-model.md) · [contracts/rest-api.md](contracts/rest-api.md) · [contracts/email-templates.md](contracts/email-templates.md) · [contracts/ui-routes.md](contracts/ui-routes.md)

> This guide documents how to start the monorepo locally, execute automated verification gates, and validate every user story (`US-01`–`US-05`) and success criterion (`SC-001`–`SC-010`) end-to-end once implemented. It intentionally excludes implementation code.

---

## Prerequisites

- **Docker Desktop** (or Docker Engine with Compose v2) running locally for PostgreSQL 17.
- **Python 3.13+** and **`uv`** installed (`uv --version`).
- **Node.js 22 LTS** and **`npm`** installed (`node --version`, `npm --version`).
- **Playwright browsers** installed once for frontend E2E (`npx playwright install chromium` inside `frontend/`).
- For **manual real-email verification** outside automated tests: a **Brevo** API key and verified sender email configured in `backend/.env` (never committed to Git).

---

## 1. Environment Setup

1. Create local env files from committed placeholder templates:
   - Copy `backend/.env.example` → `backend/.env` (fill local `APP_ENV=development`, `DATABASE_URL`, `DATABASE_MIGRATION_URL`, `JWT_SECRET_KEY`, `CORS_ALLOWED_ORIGINS=http://localhost:5173`, `FRONTEND_BASE_URL=http://localhost:5173`, `SESSION_INACTIVITY_DAYS=30`, `EMAIL_PROVIDER=brevo`, `BREVO_API_KEY`, `EMAIL_FROM_ADDRESS`, `EMAIL_FROM_NAME`, `TRUST_PROXY_HEADERS=false`).
   - Copy `frontend/.env.example` → `frontend/.env` (`VITE_API_BASE_URL=http://localhost:8000`).
2. Start local PostgreSQL:
   ```powershell
   docker compose up -d db
   ```
   Wait until the container healthcheck reports `healthy` (`docker compose ps`).
3. Install backend dependencies and apply Alembic migrations:
   ```powershell
   cd backend
   uv sync --dev
   uv run alembic upgrade head
   ```
4. Install frontend dependencies:
   ```powershell
   cd ..\frontend
   npm ci
   npx playwright install chromium
   ```

---

## 2. Running Locally

Start both services in separate terminals:

- **Backend (FastAPI / Uvicorn single worker)**:
  ```powershell
  cd backend
  uv run uvicorn app.main:create_app --factory --reload --host 127.0.0.1 --port 8000
  ```
  Verify `GET http://127.0.0.1:8000/health` returns `200 OK` (`{"status":"ok"}`).
- **Frontend (Vite dev server)**:
  ```powershell
  cd frontend
  npm run dev -- --host 127.0.0.1 --port 5173
  ```
  Open `http://127.0.0.1:5173` (unauthenticated visitors land cleanly on `/login` with zero private data).

---

## 3. Automated Quality Gates (Matches GitHub Actions CI)

### Backend gates (run from `backend/` with PostgreSQL running)

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy --strict app tests
uv run pytest
```

- `pytest` runs with `APP_ENV=test` and `EMAIL_PROVIDER=stub` against a dedicated test PostgreSQL database, verifying unit validation rules (`INV-1`–`INV-4`, `RESERVED_USERNAMES`), real Postgres unique/partial-index constraints, concurrent duplicate registrations, concurrent reset token consumption, 30-day inactivity expiration, refresh token rotation + 15s grace vs reuse revocation, rate limiting (`INV-9`), timing neutrality / anti-enumeration (`INV-5`), and non-blocking email failure resilience (`INV-8`).

### Frontend gates (run from `frontend/`)

```powershell
npm run lint
npm run typecheck
npm run test
npm run build
```

### End-to-End Playwright tests

Run against the live backend started with `APP_ENV=test EMAIL_PROVIDER=stub` (which mounts the test-only `/api/v1/__test__/outbox` capture endpoint exclusively in test mode — see [contracts/rest-api.md](contracts/rest-api.md)) and real PostgreSQL:

```powershell
cd frontend
npm run test:e2e
```

---

## 4. End-to-End Validation Scenarios Mapped to `US` & `SC`

| Scenario | User Story / Criteria | Steps & Expected Outcome |
| --- | --- | --- |
| **V-01: Registration & immediate access** | `US-01` (`AC-1.1`), `SC-001`, `SC-006`, `SC-008` | Open `/register`. Submit `"Sofía 👋"`, `"Alex_Rivera"`, `"Alex@Example.com"`, `"Str0ng!Pass1"`. Returns `201 Created`, lands on `/` showing display name `"Sofía 👋"`, username `"Alex_Rivera"`, empty state, and settings/sign-out controls. Verify **only** `welcome` email is sent (zero `sign_in_alert`). |
| **V-02: Case-insensitive duplicates, reserved names & validation** | `US-01` (`AC-1.2`–`AC-1.4`), `SC-001` | Attempt `"alex_rivera"` (taken), `"alex@example.com"` (registered), `"Admin"` (reserved), `"Alex\nRivera"` (rejected), `"   "` (rejected), 51-char display name (rejected), `"Abcdefg1 "` (whitespace-only symbol rejected), 7-char and 129-char passwords (rejected). Also run 2 concurrent `POST /api/v1/auth/register` calls with `"sam_lee"` and `"Sam_Lee"`: strictly 1 returns `201`, 1 returns `409`. |
| **V-03: Sign-in, persistence & anti-enumeration** | `US-02` (`AC-2.1`–`AC-2.3`), `SC-002`, `SC-003`, `SC-006` | Sign in with `"ALEX_RIVERA"` and `"STR0NG..."` (wrong) vs unknown `"nobody_here"`: verify identical `401` message (`"Invalid username, email, or password."`). Submit blank fields: blocked with inline prompt. Sign in with `"alex@example.com"` + correct password (note leading/trailing spaces preserved verbatim!): returns `200`, sends `sign_in_alert` email without blocking, and persists across full page reload and closing/reopening the browser tab. |
| **V-04: Per-device sign-out, Back button & multi-tab sync** | `US-03` (`AC-3.1`–`AC-3.3`), `SC-003`, `SC-007` | Sign in on Browser Context A (Device A) and Context B (Device B). Open two tabs in Context A. Sign out in Tab 1: Tab 1 redirects to `/login`; pressing Back or visiting `/` or `/settings` shows zero private data; reloading/acting in Tab 2 denies access and redirects to `/login`. Context B remains signed in and usable. Re-login on Context A confirms saved profile intact. |
| **V-05: Display name edit & read-only fields** | `US-04` (`AC-4.1`–`AC-4.3`), `SC-005`, `SC-008` | Open `/settings`. Confirm username (`"Alex_Rivera"`) and email (`"Alex@Example.com"`) are read-only with original casing preserved. Save `"  Alex  Rivera  "` → persists as `"Alex  Rivera"` (outer trimmed, internal double space preserved) across reload and on `/`. Attempt `""`, `"   "`, 51 chars, and `"Alex\tRivera"` → rejected with inline error leaving `"Alex  Rivera"` unchanged. Verify `PATCH /api/v1/users/me` with `username` or `email` fails with `422`. |
| **V-06: Password recovery full lifecycle & global revocation** | `US-05` (`AC-5.1`–`AC-5.5`), `SC-002`, `SC-004`, `SC-006`, `SC-007` | Submit `/forgot-password` with registered email and unregistered email: confirm identical `202` neutral message. Request a second link for the registered user: confirm link 1 is rejected as invalid/expired. Open link 2 (even while signed in!): URL strips `?token=` immediately; submit weak password / mismatched confirmation → rejected without consuming link 2. Submit valid new password (including test for current-password reuse allowed): returns `200`, sends non-blocking `password_changed` email, revokes **both** Device A and Device B immediately, directs to `/login`. Reopen link 2 → rejected with `"Request a new recovery link"` CTA. Confirm expired token (`>= 30 min`) and concurrent double-confirm allow strictly 1 success. |
| **V-07: Rate limiting & email failure resilience** | `FR-030`, `FR-009`, `FR-013`, `FR-028`, `SC-006`, `SC-009` | Exceed thresholds listed in [contracts/rest-api.md](contracts/rest-api.md) on register/login/recovery → verify `429` + `Retry-After` + identical neutral message for existing vs nonexistent accounts. Configure `FakeEmailSender` to raise errors/delay: confirm register, sign-in, and password reset still succeed immediately with zero user-facing failure. |
| **V-08: Accessibility & English copy audit** | `FR-032`, `SC-010` | Navigate all 7 views using keyboard only (`Tab`, `Shift+Tab`, `Enter`); verify visible focus rings, label associations, `aria-invalid`/`aria-describedby` error links, contrast ratios (`>= 4.5:1`), 44px touch targets on mobile viewport, and 100% English copy. |
| **V-09: Real Brevo email smoke check (pre-release / manual)** | `A-012`, Constitution Principle VI | With `APP_ENV=development` (or staging) and real `BREVO_API_KEY`, trigger registration (`welcome`), explicit sign-in (`sign_in_alert`), password recovery (`password_recovery`), and reset completion (`password_changed`) to a real inbox. Verify formatting, working recovery URL, and zero secrets/tokens in server JSON logs (`FR-033`). |

---

## 5. Production Deployment Readiness Checklist (Render & Neon)

- **Backend (Render Web Service)**: single Uvicorn worker (`uvicorn app.main:create_app --factory --host 0.0.0.0 --port $PORT`), `APP_ENV=production`, `EMAIL_PROVIDER=brevo`, `BREVO_API_KEY`, `EMAIL_FROM_ADDRESS`, `EMAIL_FROM_NAME`, `JWT_SECRET_KEY` (256-bit random), `DATABASE_URL` (Neon pooled URL), `DATABASE_MIGRATION_URL` (Neon direct URL for Alembic), `CORS_ALLOWED_ORIGINS` (exact Render Static Site URL), `FRONTEND_BASE_URL` (exact Render Static Site URL), `TRUST_PROXY_HEADERS=true`, `SESSION_INACTIVITY_DAYS=30`.
- **Frontend (Render Static Site)**: build `npm run build`, publish `dist/`, SPA rewrite `/* -> /index.html`, headers `Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, strict `Content-Security-Policy`, env var `VITE_API_BASE_URL`.
- **Verify fail-fast guard**: `/api/v1/__test__/outbox` returns `404 Not Found` in production; booting with `EMAIL_PROVIDER=stub` when `APP_ENV != "test"` aborts startup.
