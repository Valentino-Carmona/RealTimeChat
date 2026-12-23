# Implementation Plan: Accounts and Sessions

**Branch**: `001-accounts-and-sessions` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-accounts-and-sessions/spec.md` (covering `US-01`–`US-05`, 13 SP, Sprint 1)

## Summary

`001-accounts-and-sessions` bootstraps the greenfield RealTimeChat monorepo (`backend/`, `frontend/`, root `docker-compose.yml`, `.github/workflows/ci.yml`) and delivers the complete permanent account and multi-device session lifecycle (`US-01`–`US-05`): registration, persistent sign-in, isolated per-device sign-out, display name editing as the single source of visible identity, and email-based password recovery with single-use 30-minute superseding links and global session revocation.

The technical design pairs a **modular monolith** FastAPI backend (Python 3.13+, `uv`, SQLAlchemy 2.0 async with Neon PgBouncer-compatible pooling, Alembic, Argon2id via `pwdlib[argon2]`, cookie-free short-lived Access JWT via `PyJWT` + rotating SHA-256-hashed per-device Refresh tokens in PostgreSQL, **Brevo** transactional HTTP Email API via `httpx` behind `EmailSender`, and bounded in-memory rate limiting) with a **React 19 + TypeScript (strict) + Vite + Tailwind CSS v4 + shadcn/ui (Radix) + TanStack Query + Zustand** frontend deployed as a Render Static Site. All design decisions enforce server-side UTC authority, strict anti-enumeration neutrality, WCAG 2.2 AA accessibility, and 100% English UI/artifacts.

## Technical Context

**Language/Version**: Backend Python 3.13+ (`uv`); Frontend TypeScript 5.x (strict mode) on Node.js 22 LTS  
**Primary Dependencies**:
- *Backend*: FastAPI, Pydantic v2 (`pydantic[email]` / `email-validator`), Uvicorn (single async worker), SQLAlchemy 2.0 async (`asyncpg`), Alembic, `pwdlib[argon2]` (`argon2-cffi`), `PyJWT`, `httpx`
- *Frontend*: React 19, Vite, Tailwind CSS v4 (`@tailwindcss/vite`), shadcn/ui (Radix UI primitives + `lucide-react`, `class-variance-authority`, `clsx`, `tailwind-merge`), TanStack Query v5, Zustand v5, `react-router-dom` v7
- *External Services*: **Brevo** transactional HTTP Email API (`POST https://api.brevo.com/v3/smtp/email`) — resolves deferred decision in `.specify/memory/constitution.md` v1.1.0  
**Storage**: PostgreSQL 17 (`postgres:17-alpine` via Docker Compose locally and in CI; Neon PostgreSQL Free Tier with PgBouncer transaction pooling in production)  
**Testing**:
- *Backend*: `ruff check`, `ruff format --check`, `mypy --strict`, `pytest` (unit + integration against real PostgreSQL, `FakeEmailSender` stub strictly restricted to `APP_ENV=test`)
- *Frontend*: `ESLint`, `tsc --noEmit`, `Vitest` + React Testing Library, `Playwright` E2E against live test-mode backend + real PostgreSQL  
**Target Platform**: Render Free Tier Web Service (backend, Linux container, 512 MB RAM, 0.1 shared CPU, single async worker) + Render Static Site (frontend SPA)  
**Project Type**: Full-stack web application monorepo (`backend/` + `frontend/` + `docker-compose.yml`)  
**Performance Goals**: Auth/profile endpoints return fast without blocking on outbound email (`welcome`, `sign_in_alert`, `password_changed`, and `password_recovery` dispatched post-response via `BackgroundTasks`); first-attempt flows complete well within `SC-008` UX targets (<1 min register/login, <30s display name update, <2 min password reset)  
**Constraints**:
- Render Free Tier: 512 MB RAM / 0.1 shared CPU → single Uvicorn worker, conservative Argon2id (`time_cost=2`, `memory_cost=19456`, `parallelism=1`) run in worker thread, bounded in-memory rate limiter (no Redis), zero background polling workers
- Neon Free Tier PgBouncer: `pool_pre_ping=True`, `pool_size=5`, `max_overflow=5`, `pool_recycle=300`, `statement_cache_size=0`, `prepared_statement_cache_size=0`
- Cross-site `*.onrender.com` (PSL): cookie-free auth (Access JWT in memory only; opaque 256-bit rotating Refresh token in `localStorage` + SHA-256 hash in PostgreSQL)
- Authoritative UTC evaluation everywhere (`A-011`); 30-day sliding inactivity window (`A-013`); 30-minute recovery link lifetime (`INV-7`)
- Strict English UI copy and Spec Kit artifacts (`A-010`, Constitution Principle II)
- `.agents/skills/shadcn/SKILL.md` explicitly NOT applicable  
**Scale/Scope**: Sprint 1 foundation — 5 user stories (`US-01`–`US-05`, 13 SP), 3 PostgreSQL tables (`users`, `device_sessions`, `password_reset_tokens`), 9 REST endpoints (+ `/health` + test-only `/api/v1/__test__/outbox`), 6 frontend routes (7 distinct UI views). Downstream specs `002`–`012` extend this foundation.

> **Environment Note (verified 2026-12-22)**: Local workspace has `uv`, `node`, `npm`, and `docker` installed; repository is currently greenfield (`docs/`, `specs/`, `.specify/`, `.agents/` only — no `backend/` or `frontend/` source directories exist yet).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Pre-Design & Post-Design Gate Evaluation (`.specify/memory/constitution.md` v1.1.0)

| Principle | Pre-Design | Post-Design | Evidence / Notes |
| --- | --- | --- | --- |
| **I. Strict Text-Only Scope & Explicit Exclusions** | PASS | PASS | Zero media, avatars, photos, bios, status stories, reactions, or prohibited controls in `data-model.md`, `contracts/*`, or UI routes. Only plain-text display name, username, email, and password. |
| **II. Pure WhatsApp Message Anatomy & Accessible UI** | PASS | PASS | Minimal landing view (`INV-10`) prepares cleanly for `002-responsive-app-shell`; WCAG 2.2 AA (`FR-032`, `SC-010`) enforced across all screens in `contracts/ui-routes.md`; 100% English literals; `.agents/skills/shadcn/SKILL.md` explicitly excluded. |
| **III. Authoritative Domain Invariants & Privacy Boundaries** | PASS | PASS | Server-enforced UTC timestamps and rules (`INV-1`–`INV-11`), DB functional/normalized unique constraints, atomic reset consumption, per-device logout, global reset revocation. Owner-approved refined password policy (`INV-4`, `A-001`) strengthens the constitution's 8-char baseline without weakening or contradicting it. |
| **IV. Resource-Efficient Modern Stack (Render & Neon Free Tiers)** | PASS | PASS | Exact approved stack (Python 3.13+, `uv`, FastAPI, Pydantic v2, Uvicorn single worker, SQLAlchemy 2.0 async, `asyncpg` PgBouncer config, Alembic, React 19, TS strict, Vite, Tailwind v4, shadcn/ui Radix, TanStack Query, Zustand, REST `/api/v1/...`, zero Redis). |
| **V. Modular Monolith & Clean Architectural Boundaries** | PASS | PASS | Monorepo (`backend/`, `frontend/`, `docker-compose.yml`). `backend/app/modules/accounts/` cleanly separates `domain/`, `application/`, `infrastructure/`, `api/`. Only justified ports (`EmailSender`, `RateLimiter`) created; zero speculative empty module folders. |
| **VI. Security, Cross-Origin Multi-Device Auth & Real Transactional Email** | PASS | PASS | Argon2id (`pwdlib[argon2]`), cookie-free Access JWT (`PyJWT`, memory-only) + rotating SHA-256-hashed per-device Refresh token, **Brevo** HTTP Email API via `httpx` (resolves deferred constitution decision) with fail-fast non-test startup guard, stub strictly restricted to `APP_ENV=test`, non-blocking alerts, in-memory neutral rate limiting, structured JSON logs omitting secrets/tokens/recovery links (`FR-033`), `POST` validation body to keep recovery tokens out of URL access logs. |
| **VII. Reliability, Multi-Device Consistency & Honest Offline Recovery** | PASS | PASS | Permanent PostgreSQL persistence for accounts, sessions, and reset tokens; multi-tab sync via `BroadcastChannel` + `navigator.locks` + `storage` fallback (`A-009`); `pageshow` (`bfcache`) guard + `Cache-Control: no-store`. (Messaging offline queue arrives in `012-offline-recovery`.) |
| **VIII. Test-Backed Quality Gates & Spec-Driven Delivery** | PASS | PASS | Full CI gates planned in `.github/workflows/ci.yml`: `ruff check`, `ruff format --check`, `mypy --strict`, `pytest` (unit + real PostgreSQL integration), `ESLint`, `tsc --noEmit`, `Vitest`, `Playwright E2E`. Zero unresolved doubts requiring `grill-me`. |

**Gate status**: **PASS (Pre-Design 8/8, Post-Design 8/8)**. No constitutional violations exist.

---

## Phase 0 & Phase 1 Artifacts

- **Phase 0 Research**: [research.md](research.md) — 14 decisions (`R-01`–`R-14`) in strict `Decision / Rationale / Alternatives considered` format resolving all deferred items (`EmailSender` provider = Brevo, `A-013` sliding inactivity = 30 days, `A-008` concrete rate limits, `A-014` 45 reserved usernames, cross-origin token architecture, concurrency/rotation race safety, Unicode validation parity, Neon PgBouncer pooling, log-safe recovery validation).
- **Phase 1 Data Model**: [data-model.md](data-model.md) — `users`, `device_sessions`, `password_reset_tokens` with full field specs, constraints, partial unique indexes, derived UTC states, state diagrams, atomic SQL transitions, and downstream FK compatibility.
- **Phase 1 Contracts**:
  - [contracts/rest-api.md](contracts/rest-api.md) — 9 `/api/v1/*` endpoints + `/health` + test-only `/api/v1/__test__/outbox`, error envelope, headers, rate limits, DTOs, and reserved `ws-ticket` seam for `004`.
  - [contracts/email-templates.md](contracts/email-templates.md) — `EmailSender` port, Brevo HTTP mapping, HTML escaping, retry/logging policy, and all 4 email types (`welcome`, `sign_in_alert`, `password_recovery`, `password_changed`).
  - [contracts/ui-routes.md](contracts/ui-routes.md) — Route/guard matrix, hydration/sign-out/`bfcache` protection, multi-tab sync, screen contracts, and WCAG 2.2 AA rules.
- **Phase 1 Validation Guide**: [quickstart.md](quickstart.md) — Prerequisites, setup, local run, CI gate commands, `V-01`–`V-09` E2E scenarios mapped to `US`/`SC`, and Render/Neon deployment checklist.

---

## Full Requirement & Edge-Case Traceability

### Functional Requirements (`FR-001`–`FR-033`) → Plan / Artifact Map

| FR | Requirement Summary | Design Location |
| --- | --- | --- |
| `FR-001` | Register with display name, username, email, password | `contracts/rest-api.md` §2 (`POST /api/v1/auth/register`), `contracts/ui-routes.md` (`/register`) |
| `FR-002` | Display name trim (no internal collapse), Unicode/emoji, reject line breaks/control/invisible, 1–50 code points | `research.md` `R-09`, `data-model.md` §1, `contracts/rest-api.md` §2 |
| `FR-003` | Username 3–30 `[A-Za-z0-9_-]`, no whitespace, non-reserved (`A-014`), original casing, immutable | `research.md` `R-08`/`R-09`, `data-model.md` §1, `contracts/rest-api.md` §2 |
| `FR-004` | Case-insensitive duplicate username rejection (incl. concurrent) | `data-model.md` §1 (`uq_users_username_normalized`, `23505`), `contracts/rest-api.md` §2 (`409 username_taken`) |
| `FR-005` | Email format validation + inline error | `research.md` `R-09` (`email-validator`), `data-model.md` §1, `contracts/rest-api.md` §2 |
| `FR-006` | Case-insensitive duplicate email rejection (incl. concurrent) | `data-model.md` §1 (`uq_users_email_normalized`, `23505`), `contracts/rest-api.md` §2 (`409 email_taken`) |
| `FR-007` | Password policy: untrimmed, 8–128 code points, 4 char classes (visible non-whitespace symbol) | `research.md` `R-09`, `data-model.md` §1, `contracts/rest-api.md` §2 |
| `FR-008` | Permanent persist + immediate sign-in to minimal landing view (no email verification gate) | `contracts/rest-api.md` §2 (`201 AuthSessionResponse`), `contracts/ui-routes.md` (`/`), `A-003` |
| `FR-009` | Non-blocking `welcome` email ONLY on registration (no `sign_in_alert`) | `research.md` `R-01`/`R-02`, `contracts/email-templates.md` |
| `FR-010` | Secure password storage (Argon2id, never exposed/logged) | `research.md` `R-05`, `data-model.md` §1 (`password_hash`) |
| `FR-011` | Sign in with case-insensitive username OR email + untrimmed password | `contracts/rest-api.md` §3 (`POST /api/v1/auth/login`), `data-model.md` §1 |
| `FR-012` | Persistent device session with 30-day sliding inactivity window | `research.md` `R-03`/`R-04`, `data-model.md` §2, `contracts/rest-api.md` §3–§4 |
| `FR-013` | Non-blocking `sign_in_alert` email on explicit sign-in only | `research.md` `R-01`/`R-02`, `contracts/email-templates.md` |
| `FR-014` | Identical neutral invalid-credentials error (timing + message) | `research.md` `R-05` (dummy Argon2id verify), `contracts/rest-api.md` §3 (`401 invalid_credentials`) |
| `FR-015` | Reject blank identifier or password on sign-in with inline prompt | `contracts/rest-api.md` §3 (`422`), `contracts/ui-routes.md` (`/login`) |
| `FR-016` | Sign-out terminates strictly current device session; returns to `/login` | `contracts/rest-api.md` §5 (`POST /api/v1/auth/logout`), `contracts/ui-routes.md` |
| `FR-017` | Zero protected data via Back button, direct URL, or stale tabs after sign-out/expiry | `research.md` `R-11` (`AuthGuard`, `BroadcastChannel`, `pageshow`, `Cache-Control: no-store`), `contracts/ui-routes.md` |
| `FR-018` | Sign-out preserves all saved account data | `data-model.md` §1–§2 (only `device_sessions.revoked_at` updated) |
| `FR-019` | Settings displays editable `display_name`, read-only `username` & `email` (original casing preserved) | `contracts/rest-api.md` §9 (`GET /api/v1/users/me`), `contracts/ui-routes.md` (`/settings`) |
| `FR-020` | Display name save trims outer whitespace, enforces Unicode/length rules | `research.md` `R-09`, `data-model.md` §1, `contracts/rest-api.md` §10 |
| `FR-021` | Invalid display name rejected with inline error, prior value unchanged | `contracts/rest-api.md` §10 (`422`), `contracts/ui-routes.md` (`/settings`) |
| `FR-022` | Persisted `display_name` is single authoritative visible identity | `data-model.md` §1 & Forward Compatibility section |
| `FR-023` | Recovery request form validates non-empty well-formed email | `contracts/rest-api.md` §6 (`422`), `contracts/ui-routes.md` (`/forgot-password`) |
| `FR-024` | Generate 30-min single-use link, supersede prior unused links, email via Brevo | `research.md` `R-06`, `data-model.md` §3 (partial unique index), `contracts/email-templates.md` |
| `FR-025` | Identical neutral recovery confirmation for registered, unregistered, or failing delivery | `research.md` `R-02`/`R-06`, `contracts/rest-api.md` §6 (`202 Accepted`) |
| `FR-026` | Valid link shows new-password screen (even if signed in); `/forgot-password` accessible while signed in | `contracts/rest-api.md` §7 (`POST /validate`), `contracts/ui-routes.md` (unguarded routes) |
| `FR-027` | Reset enforces `INV-4` + confirmation equality without consuming link on error | `contracts/rest-api.md` §8 (validation order before DB update), `data-model.md` §3 |
| `FR-028` | Valid reset updates password (reuse allowed), consumes token, revokes ALL sessions, sends non-blocking `password_changed`, redirects to `/login` | `data-model.md` §3 (atomic `UPDATE`), `contracts/rest-api.md` §8, `contracts/email-templates.md` |
| `FR-029` | Expired (`>= 30 min`), used, superseded, or malformed link rejected with request-new CTA | `data-model.md` §3, `contracts/rest-api.md` §7–§8 (`400 invalid_or_expired_token`), `contracts/ui-routes.md` |
| `FR-030` | Rate limiting on register, login, recovery with neutral `429` + `Retry-After` | `research.md` `R-07`, `contracts/rest-api.md` Rate Limiting Summary |
| `FR-031` | Minimal landing view (`INV-10`); signed-in users redirected away only from `/login` and `/register` | `contracts/ui-routes.md` (`GuestOnlyGuard` vs unguarded recovery routes) |
| `FR-032` | WCAG 2.2 AA accessibility + 100% English UI across all 7 screens | `research.md` `R-14`, `contracts/ui-routes.md` |
| `FR-033` | Never expose passwords, recovery links, or session tokens in errors or logs | `research.md` `R-02`/`R-06` (`POST /validate`, `replaceState`, JSON log redaction), `contracts/email-templates.md` |

### Invariants (`INV-1`–`INV-11`) & Success Criteria (`SC-001`–`SC-010`)

- `INV-1` → `R-09`, `data-model.md` §1 (`ck_users_display_name_len`), `contracts/rest-api.md` §2/§10
- `INV-2` → `R-08`/`R-09`, `data-model.md` §1 (`uq_users_username_normalized`), `contracts/rest-api.md` §2
- `INV-3` → `R-09`, `data-model.md` §1 (`uq_users_email_normalized`, casing preserved), `contracts/rest-api.md` §2/§9
- `INV-4` → `R-05`/`R-09`, `data-model.md` §1, `contracts/rest-api.md` §2/§8
- `INV-5` → `R-02`/`R-05`/`R-07`, `contracts/rest-api.md` §3/§6/§7/§8/429
- `INV-6` → `R-03`/`R-04`/`R-11`, `data-model.md` §2, `contracts/rest-api.md` §4/§5/§8
- `INV-7` → `R-06`, `data-model.md` §3 (`uq_password_reset_tokens_active_user`, atomic `UPDATE`), `contracts/rest-api.md` §6–§8
- `INV-8` → `R-01`/`R-02`, `contracts/email-templates.md`
- `INV-9` → `R-07`, `contracts/rest-api.md` Rate Limiting Summary
- `INV-10` → `R-11`, `contracts/ui-routes.md` (`/`)
- `INV-11` → `R-11`, `contracts/ui-routes.md` (`AuthGuard`, `pageshow`, `BroadcastChannel`)
- `SC-001`–`SC-010` → Measurable design targets verified directly by `V-01`–`V-09` in [quickstart.md](quickstart.md) and automated CI gates (`R-13`).

### Edge Cases → Concrete Technical Decisions

| Edge Case Group (`spec.md`) | Technical Decision |
| --- | --- |
| Concurrent duplicate registration | Unique DB constraints `uq_users_username_normalized` / `uq_users_email_normalized` + catch `pgcode 23505` → `409 Conflict` (`data-model.md` §1) |
| Display name boundaries, emojis, internal spaces, control chars | Outer `.strip()` only, code-point count `Array.from()` / `len()`, ZWJ/VS16 permitted in emojis, reject `Cc`/`Zl`/`Zp`/line breaks/bidi/zero-width (`R-09`) |
| Username boundaries, non-ASCII, whitespace, reserved names, casing | Reject whitespace strictly, regex `^[A-Za-z0-9_-]{3,30}$`, 45-word `RESERVED_USERNAMES`, store raw + `*_normalized` (`R-08`, `R-09`) |
| Password boundaries, whitespace preservation, symbol rule, reuse | Never trim, code-point count 8–128, reject whitespace-only symbol, Unicode category exclusion for control/format chars, skip current-password check on reset (`R-09`, `data-model.md` §3) |
| Multiple invalid fields on registration | Return all failing field errors together inside `error.field_errors` (`contracts/rest-api.md` §2) |
| Recovery link lifecycle (exact 30m, used, superseded, malformed, concurrent double-confirm) | UTC `expires_at > now_utc`, partial unique index + `FOR UPDATE` supersede, atomic conditional `UPDATE ... RETURNING user_id`, uniform `400 invalid_or_expired_token` (`R-06`, `data-model.md` §3) |
| Protected-view access after sign-out, Back button, stale tabs, signed-in recovery | `AuthGuard`, `GuestOnlyGuard` (login/register only), `BroadcastChannel("rtc_auth")`, `window.pageshow` `bfcache` re-check, `Cache-Control: no-store`, `replace: true` (`R-11`, `contracts/ui-routes.md`) |
| Multi-device isolation, 30-day idle expiry, global reset revocation | Separate `device_sessions` row per login/device; logout revokes 1 row; idle `expires_at = last_activity_at + 30d`; reset revokes all rows by `user_id` (`R-03`, `R-04`, `data-model.md` §2) |
| Non-blocking transactional email degradation | Post-commit FastAPI `BackgroundTasks` with 5s/10s timeouts and 2 transient retries; neutral `202` on recovery (`R-02`) |
| Rate-limiting bursts | Bounded sliding-window `InMemoryRateLimiter` keyed symmetrically for registered & unregistered inputs (`R-07`) |
| No-op display name save | Trimmed value equals stored value returns `200 OK` cleanly (`data-model.md` §1, `contracts/rest-api.md` §10) |
| Concurrent multi-tab refresh token rotation | `navigator.locks` + `BroadcastChannel` client-side + `SELECT ... FOR UPDATE` + 15s `409 refresh_in_progress` grace window server-side (`R-03`) |

## Project Structure

### Documentation (this feature)

```text
specs/001-accounts-and-sessions/
├── spec.md                       # Source specification (untouched)
├── checklists/
│   └── requirements.md           # Phase 1 checklist (untouched)
├── plan.md                       # This file (/speckit-plan output)
├── research.md                   # Phase 0 output (R-01 to R-14)
├── data-model.md                 # Phase 1 output (PostgreSQL schema & transitions)
├── quickstart.md                 # Phase 1 output (validation & CI guide)
└── contracts/                    # Phase 1 output
    ├── rest-api.md               # REST API contract (/api/v1/*, /health, test outbox)
    ├── email-templates.md        # EmailSender port & Brevo transactional templates
    └── ui-routes.md              # Frontend routes, guards, WCAG 2.2 AA contracts
```

### Source Code (repository root — greenfield monorepo bootstrap)

```text
RealTimeChat/
├── docker-compose.yml            # Local PostgreSQL 17 service with healthcheck
├── .github/
│   └── workflows/
│       └── ci.yml                # Backend (ruff, mypy strict, pytest+PG) + Frontend (lint, tsc, vitest, playwright)
├── backend/
│   ├── .env.example              # Placeholder env vars only (zero real secrets)
│   ├── pyproject.toml            # uv project, Python 3.13+, ruff, mypy strict, pytest config
│   ├── uv.lock
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py                # Async SQLAlchemy migration runner (uses DATABASE_MIGRATION_URL or DATABASE_URL)
│   │   └── versions/
│   │       └── 0001_accounts_and_sessions.py
│   ├── app/
│   │   ├── main.py               # FastAPI factory, CORS, headers, startup guards, router mounts
│   │   ├── core/
│   │   │   ├── config.py         # Pydantic Settings (env vars, fail-fast Brevo/JWT validation)
│   │   │   ├── database.py       # SQLAlchemy 2.0 async engine (PgBouncer-safe pooling) & session factory
│   │   │   ├── errors.py         # Domain exception base & uniform error envelope handlers
│   │   │   ├── logging.py        # Structured JSON logger with secret redaction
│   │   │   └── rate_limit.py     # RateLimiter port & bounded InMemoryRateLimiter adapter
│   │   └── modules/
│   │       └── accounts/
│   │           ├── domain/
│   │           │   ├── entities.py      # User, DeviceSession, PasswordResetToken, EmailMessage dataclasses
│   │           │   ├── errors.py        # Account domain errors (mapped to HTTP error codes)
│   │           │   ├── ports.py         # EmailSender protocol
│   │           │   └── validators.py    # INV-1..INV-4 rules + 45 RESERVED_USERNAMES
│   │           ├── application/
│   │           │   ├── service.py       # Auth & profile use cases (register, login, refresh, logout, recovery, me)
│   │           │   └── email_dispatch.py # BackgroundTasks non-blocking dispatch + bounded retries
│   │           ├── infrastructure/
│   │           │   ├── models.py        # SQLAlchemy ORM tables (users, device_sessions, password_reset_tokens)
│   │           │   ├── repository.py    # Async PostgreSQL queries (FOR UPDATE, atomic token updates)
│   │           │   ├── security.py      # Argon2id (pwdlib), PyJWT access tokens, CSPRNG/SHA-256 helpers
│   │           │   ├── brevo_email.py   # Brevo HTTP API adapter (httpx)
│   │           │   ├── email_templates.py # Escaped HTML + plain-text builders for 4 email types
│   │           │   └── fake_email.py    # Test-only EmailSender stub (APP_ENV=test only)
│   │           └── api/
│   │               ├── dependencies.py  # get_current_user, get_current_session (reused by 004 ws-ticket)
│   │               ├── router.py        # /api/v1/auth/* and /api/v1/users/me routes
│   │               ├── schemas.py       # Pydantic v2 request/response DTOs
│   │               └── test_router.py   # /api/v1/__test__/outbox (mounted ONLY when APP_ENV=test & EMAIL_PROVIDER=stub)
│   └── tests/
│       ├── conftest.py           # Real PostgreSQL fixtures, test app, FakeEmailSender, rate limiter reset
│       ├── unit/                 # Validators (INV-1..INV-4), reserved usernames, security helpers, email templates, rate limiter
│       └── integration/          # Full auth/recovery/settings endpoints, concurrency races, 30d expiry, rotation grace, email failure
└── frontend/
    ├── .env.example              # VITE_API_BASE_URL placeholder
    ├── package.json
    ├── tsconfig.json             # Strict TS (strict: true, noUncheckedIndexedAccess: true)
    ├── vite.config.ts
    ├── eslint.config.js
    ├── playwright.config.ts
    ├── index.html
    ├── src/
    │   ├── main.tsx
    │   ├── index.css             # Tailwind v4 + accessible semantic theme tokens
    │   ├── app/
    │   │   ├── App.tsx           # QueryClientProvider, AuthBootstrap, Router
    │   │   ├── router.tsx        # Route tree matching contracts/ui-routes.md
    │   │   └── guards.tsx        # AuthGuard, GuestOnlyGuard, pageshow bfcache handler
    │   ├── lib/
    │   │   ├── api-client.ts     # Typed fetch wrapper, Bearer injection, single-flight refresh lock
    │   │   ├── auth-store.ts     # Zustand in-memory access token + BroadcastChannel/storage sync
    │   │   └── utils.ts          # Tailwind cn() helper
    │   ├── components/
    │   │   └── ui/               # Accessible shadcn/ui-style Radix primitives (button, input, label, alert, card)
    │   └── features/
    │       └── accounts/
    │           ├── api.ts        # TanStack Query hooks & API calls for /auth/* and /users/me
    │           ├── types.ts      # UserProfile, AuthSessionResponse, ApiError types
    │           ├── validation.ts # Code-point INV-1..INV-4 & 45 RESERVED_USERNAMES parity
    │           ├── components/   # PasswordInput (show/hide toggle), InlineFieldError, AuthLayout
    │           └── pages/
    │               ├── RegisterPage.tsx
    │               ├── LoginPage.tsx
    │               ├── ForgotPasswordPage.tsx
    │               ├── ResetPasswordPage.tsx
    │               ├── HomePage.tsx        # Minimal INV-10 landing view (seam for 002-responsive-app-shell)
    │               └── SettingsPage.tsx
    └── tests/
        ├── unit/                 # Validation parity, auth store, guard redirects, component accessibility
        └── e2e/                  # Playwright specs covering US-01..US-05, concurrency, multi-tab, outbox reset flow
```

**Structure Decision**: Clean greenfield monorepo separating `backend/` (modular monolith with only `accounts` active in `001` plus `core/` shared infrastructure) and `frontend/` (feature-sliced React 19 SPA with `features/accounts/` structured to plug seamlessly into `002-responsive-app-shell`). Root `docker-compose.yml` and `.github/workflows/ci.yml` anchor local dev and CI quality gates. No empty speculative folders for future sprints (`blocking`, `conversations`, `messaging`, `realtime`) are created ahead of their specs.

## Complexity Tracking

No Constitution Check violations require justification. All abstractions (`EmailSender` port, `RateLimiter` port) directly satisfy Constitution Principles V and VI substitution/testability boundaries.
