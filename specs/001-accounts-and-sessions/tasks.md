# Tasks: Accounts and Sessions (`001-accounts-and-sessions`)

**Input**: Design documents from `specs/001-accounts-and-sessions/`  
**Prerequisites**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/rest-api.md](contracts/rest-api.md), [contracts/email-templates.md](contracts/email-templates.md), [contracts/ui-routes.md](contracts/ui-routes.md), [quickstart.md](quickstart.md)  
**Constitution**: `.specify/memory/constitution.md` (v1.1.0)

**TDD Policy**: Strict `[RED] → [GREEN]` pairs are enforced across all verifiable foundational units and every User Story (backend and frontend). Write each `[RED]` test first, run it to confirm it fails for the expected reason, then implement the minimal `[GREEN]` code to make it pass.

**Story Label Mapping** *(aligned with `spec.md` priority order `P1 → P2 → P3`)*:
- `[US1]` = `spec.md` User Story 1 — Register a new personal account *(Source: `US-01`, P1, 3 SP)*
- `[US2]` = `spec.md` User Story 2 — Sign in to an existing account *(Source: `US-02`, P1, 2 SP)*
- `[US3]` = `spec.md` User Story 3 — Sign out of an account *(Source: `US-03`, P1, 1 SP)*
- `[US4]` = `spec.md` User Story 4 — Recover a forgotten password via email *(Source: `US-05`, P2, 5 SP)*
- `[US5]` = `spec.md` User Story 5 — Edit display name *(Source: `US-04`, P3, 2 SP)*

## Format: `[ID] [P?] [Story?] [RED|GREEN?] Description`

- **`[P]`**: Can run in parallel (distinct files, no pending dependencies). Never placed on a `[GREEN]` task relative to its own `[RED]` task.
- **`[USx]`**: Present on User Story phases only (`Phase 3`–`Phase 7`).
- **`[RED]` / `[GREEN]`**: Test-first failing test task paired with its immediately dependent minimal implementation task.
- Every task names exact repository file paths relative to repo root (`RealTimeChat/`).

---

## Phase 1: Setup (Shared Infrastructure & Monorepo Bootstrap)
**GitHub Issue**: [#1](https://github.com/Valentino-Carmona/RealTimeChat/issues/1)

**Purpose**: Initialize the greenfield monorepo (`docker-compose.yml`, `backend/`, `frontend/`, styling baseline, and accessible UI primitives) with zero speculative future-sprint module folders.

- [ ] T001 Create local PostgreSQL 17 service (`postgres:17-alpine`, port `5432`, `pg_isready` healthcheck, named volume) in `docker-compose.yml` and extend root `.gitignore` for Python/Node/env/test artifacts while keeping `.agents/mcp_config.json` ignored
- [ ] T002 [P] Initialize backend `uv` project (Python 3.13+, FastAPI, `pydantic[email]`, Uvicorn, SQLAlchemy 2.0 async, `asyncpg`, Alembic, `pwdlib[argon2]`, `PyJWT`, `httpx`; dev: `ruff`, `mypy`, `pytest`, `pytest-asyncio`) with `ruff`, `mypy --strict`, and `pytest` config in `backend/pyproject.toml` and `backend/uv.lock`
- [ ] T003 [P] Create placeholder-only backend env template (`APP_ENV`, `DATABASE_URL`, `DATABASE_MIGRATION_URL`, `JWT_SECRET_KEY`, `CORS_ALLOWED_ORIGINS`, `FRONTEND_BASE_URL`, `SESSION_INACTIVITY_DAYS=30`, `EMAIL_PROVIDER`, `BREVO_API_KEY`, `EMAIL_FROM_ADDRESS`, `EMAIL_FROM_NAME`, `TRUST_PROXY_HEADERS`) in `backend/.env.example`
- [ ] T004 [P] Initialize frontend Vite + React 19 + TypeScript strict project (`strict: true`, `noUncheckedIndexedAccess: true`), Tailwind CSS v4 (`@tailwindcss/vite`), Radix UI primitives, `lucide-react`, `class-variance-authority`, `clsx`, `tailwind-merge`, TanStack Query v5, Zustand v5, `react-router-dom` v7, ESLint, Vitest + React Testing Library, and Playwright in `frontend/package.json`, `frontend/package-lock.json`, `frontend/tsconfig.json`, `frontend/vite.config.ts`, `frontend/eslint.config.js`, and `frontend/index.html`
- [ ] T005 [P] Create placeholder-only frontend env template (`VITE_API_BASE_URL`) in `frontend/.env.example` and E2E test runner config targeting live frontend and test-mode backend in `frontend/playwright.config.ts`
- [ ] T006 [P] Configure Tailwind CSS v4 semantic high-contrast WCAG 2.2 AA theme tokens (without using `.agents/skills/shadcn/SKILL.md`) in `frontend/src/index.css` and class-merge helper in `frontend/src/lib/utils.ts`
- [ ] T007 Create accessible Radix-backed UI primitives with `>= 44px` touch targets and `focus-visible:ring-2` styles in `frontend/src/components/ui/button.tsx`, `frontend/src/components/ui/input.tsx`, `frontend/src/components/ui/label.tsx`, `frontend/src/components/ui/alert.tsx`, and `frontend/src/components/ui/card.tsx` (depends on T004, T006)

**Checkpoint**: Monorepo scaffold installs cleanly (`docker compose up -d db`, `uv sync --dev`, `npm ci`).

---

## Phase 2: Foundational (Blocking Prerequisites)
**GitHub Issue**: [#2](https://github.com/Valentino-Carmona/RealTimeChat/issues/2)

**Purpose**: Core configuration, logging, database pooling & Alembic migration, domain entities/ports/validators, security helpers, Brevo + stub email adapters, rate limiting, FastAPI bootstrap, pytest fixtures, and frontend auth client/validation parity.

**CRITICAL**: No User Story phase begins until Phase 2 is complete.

### Backend Core Config, Logging & Database Schema

- [ ] T008 [P] [RED] Write failing unit tests for `Settings` fail-fast boot guard (refuses `APP_ENV != "test"` when `EMAIL_PROVIDER != "brevo"` or missing `BREVO_API_KEY`/`EMAIL_FROM_ADDRESS`; requires `JWT_SECRET_KEY` with minimum length `>= 32` characters when `APP_ENV != "test"`; defaults `SESSION_INACTIVITY_DAYS=30`) and structured JSON log redaction (strips passwords, JWTs, refresh tokens, recovery tokens, API keys) in `backend/tests/unit/test_config_and_logging.py` (covers FR-033, A-012, A-013, Constitution Principle VI)
- [ ] T009 [GREEN] Implement Pydantic `Settings` with fail-fast startup validation (including `JWT_SECRET_KEY >= 32` characters when `APP_ENV != "test"`) in `backend/app/core/config.py` and redacted structured JSON logger in `backend/app/core/logging.py` to pass T008 (depends on T008, T002)
- [ ] T010 Implement SQLAlchemy 2.0 async engine/session factory with Neon PgBouncer-compatible pooling (`pool_pre_ping=True`, `pool_size=5`, `max_overflow=5`, `pool_recycle=300`, `statement_cache_size=0`, `prepared_statement_cache_size=0`) in `backend/app/core/database.py` (depends on T009)
- [ ] T011 [P] Implement uniform error envelope exception handlers in `backend/app/core/errors.py` and domain entities, error types, and `EmailSender` protocol in `backend/app/modules/accounts/domain/entities.py`, `backend/app/modules/accounts/domain/errors.py`, and `backend/app/modules/accounts/domain/ports.py` (depends on T002)
- [ ] T012 Implement SQLAlchemy ORM models (`users`, `device_sessions`, `password_reset_tokens`) with all unique, check, and partial indexes from `data-model.md` in `backend/app/modules/accounts/infrastructure/models.py` (depends on T010)
- [ ] T013 Configure async Alembic migration runner (`DATABASE_MIGRATION_URL` fallback to `DATABASE_URL`) in `backend/alembic.ini` and `backend/alembic/env.py`, and create versioned migration `backend/alembic/versions/0001_accounts_and_sessions.py` (depends on T012; covers INV-1, INV-2, INV-3, INV-6, INV-7)

### Rate Limiting, Domain Validators, Security & Email Infrastructure

- [ ] T014 [P] [RED] Write failing unit tests for bounded sliding-window `InMemoryRateLimiter` (per-IP and composite keys, `Retry-After`, reset on login success, LRU eviction above 10,000 keys, `TRUST_PROXY_HEADERS` IP extraction, symmetric counting for unknown identifiers) in `backend/tests/unit/test_rate_limiter.py` (covers FR-030, INV-5, INV-9, SC-009)
- [ ] T015 [GREEN] Implement `RateLimiter` port and bounded `InMemoryRateLimiter` in `backend/app/core/rate_limit.py` to pass T014 (depends on T014, T009)
- [ ] T016 [P] [RED] Write failing unit tests for backend domain validators covering INV-1 (outer trim only, internal spaces preserved, 1–50 code points, emojis incl. ZWJ/VS16, reject line breaks/`Cc`/`Zl`/`Zp`/invisible/bidi/sole ZWJ-VS16), INV-2 (reject all whitespace, 3–30 `[A-Za-z0-9_-]`, all 45 `RESERVED_USERNAMES` case-insensitively, original casing preserved), INV-3 (outer trim, no internal whitespace, syntax, `<= 254`, original casing preserved), and INV-4 (untrimmed, 8–128 code points, 4 char classes, whitespace does not satisfy symbol, simultaneous error list, exact confirmation match) in `backend/tests/unit/test_validators.py` (covers FR-002, FR-003, FR-005, FR-007, FR-020, FR-021, FR-023, FR-027, INV-1, INV-2, INV-3, INV-4, Edge Cases)
- [ ] T017 [GREEN] Implement `RESERVED_USERNAMES` (45 lowercase entries) and validation functions in `backend/app/modules/accounts/domain/validators.py` to pass T016 (depends on T016, T011)
- [ ] T018 [P] [RED] Write failing unit tests for Argon2id hashing/verification (`time_cost=2`, `memory_cost=19456`, `parallelism=1`, untrimmed whitespace sensitivity, startup dummy hash check), `PyJWT` access tokens (15-min TTL, `sub`, `sid`, `typ="access"`, rejects expired/tampered/wrong `typ`), and CSPRNG + SHA-256 token digest helpers in `backend/tests/unit/test_security.py` (covers FR-010, FR-014, INV-4, INV-5, INV-6)
- [ ] T019 [GREEN] Implement Argon2id (via `asyncio.to_thread`), `PyJWT`, and CSPRNG/SHA-256 helpers in `backend/app/modules/accounts/infrastructure/security.py` to pass T018 (depends on T018, T009)
- [ ] T020 [P] [RED] Write failing unit tests for all 4 email templates (`welcome`, `sign_in_alert`, `password_recovery`, `password_changed` with HTML escaping, plain-text fallback, `FRONTEND_BASE_URL` link construction, UTC timestamp format), `BrevoEmailSender` HTTP payload/headers and retry policy (2 retries on 429/5xx/network, no retry on 4xx, log redaction), and non-blocking `email_dispatch` error swallowing in `backend/tests/unit/test_email.py` (covers FR-009, FR-013, FR-024, FR-028, FR-033, INV-8, SC-006)
- [ ] T021 [GREEN] Implement `backend/app/modules/accounts/infrastructure/email_templates.py`, `backend/app/modules/accounts/infrastructure/brevo_email.py`, `backend/app/modules/accounts/infrastructure/fake_email.py`, and `backend/app/modules/accounts/application/email_dispatch.py` to pass T020 (depends on T020, T011, T009)

### Repository, FastAPI App Bootstrap & Test Harness

- [ ] T022 Implement async PostgreSQL repository operations (`users` CRUD, `device_sessions` create/`FOR UPDATE` lock/rotate/single & global revoke, `password_reset_tokens` `FOR UPDATE` supersede & atomic conditional consume) in `backend/app/modules/accounts/infrastructure/repository.py` (depends on T012)
- [ ] T023 Create Pydantic v2 DTO schemas (`UserProfile`, `AuthSessionResponse`, request payloads, `extra="forbid"` on profile patch) in `backend/app/modules/accounts/api/schemas.py`, fail-closed auth dependencies (`get_current_user`, `get_current_session` seam for `004`, returning `401` until `T041` implements active-session verification) in `backend/app/modules/accounts/api/dependencies.py`, and test-only outbox router (`GET/DELETE /api/v1/__test__/outbox`) in `backend/app/modules/accounts/api/test_router.py` (depends on T011, T019, T021, T022)
- [ ] T024 Create minimal FastAPI app factory in `backend/app/main.py` and real-PostgreSQL `pytest` fixtures (Alembic migrate, DB cleanup isolation, `AsyncClient`, `FakeEmailSender`, rate limiter reset) in `backend/tests/conftest.py` (depends on T013, T015, T023)
- [ ] T025 [RED] Write failing integration tests for `GET /health` (`200 ok` / `503 unavailable` when DB fails), `Cache-Control: no-store` / `Pragma: no-cache` on `/api/v1/auth/*` and `/api/v1/users/me`, `X-Content-Type-Options: nosniff`, CORS allowlist (`allow_credentials=False`, exposes `Retry-After`), and `/api/v1/__test__/outbox` returning `404` when `APP_ENV != "test"` or `EMAIL_PROVIDER != "stub"` in `backend/tests/integration/test_app_bootstrap.py` (depends on T024; covers FR-033, Constitution Principles VI & VIII)
- [ ] T026 [GREEN] Complete `backend/app/main.py` with `GET /health` DB probe, security/caching headers middleware, explicit CORS allowlist, error handlers, startup Brevo fail-fast check, and conditional `test_router` mount (`APP_ENV == "test"` AND `EMAIL_PROVIDER == "stub"`) to pass T025 (depends on T025)

### Frontend Validation Parity, Auth Store, API Client & Shared Components

- [ ] T027 [P] [RED] Write failing Vitest unit tests for frontend code-point validators (`Array.from` length for emojis/astral chars, INV-1–INV-4, all 45 `RESERVED_USERNAMES` parity, simultaneous multi-rule password feedback, confirmation equality) in `frontend/tests/unit/validation.test.ts` (depends on T004; covers FR-002, FR-003, FR-005, FR-007, FR-020, FR-021, FR-023, FR-027, INV-1, INV-2, INV-3, INV-4)
- [ ] T028 [GREEN] Implement TypeScript DTO types in `frontend/src/features/accounts/types.ts` and code-point validators + 45 `RESERVED_USERNAMES` in `frontend/src/features/accounts/validation.ts` to pass T027 (depends on T027)
- [ ] T029 [P] [RED] Write failing Vitest unit tests for Zustand auth store (memory-only access token, `localStorage` `rtc_refresh_token` persistence, `BroadcastChannel("rtc_auth")` + `storage` event sync) and `api-client.ts` (Bearer injection, single-flight `navigator.locks` refresh, `409 refresh_in_progress` single retry, `401` cleanup) in `frontend/tests/unit/auth-client.test.ts` (depends on T004; covers FR-012, FR-016, FR-017, INV-6, INV-11, A-009)
- [ ] T030 [GREEN] Implement `frontend/src/lib/auth-store.ts` and `frontend/src/lib/api-client.ts` to pass T029 (depends on T029, T028)
- [ ] T031 [P] Implement shared accessible account UI components (`AuthLayout`, `PasswordInput` with show/hide toggle, `InlineFieldError` linked via `aria-describedby`) in `frontend/src/features/accounts/components/AuthLayout.tsx`, `frontend/src/features/accounts/components/PasswordInput.tsx`, and `frontend/src/features/accounts/components/InlineFieldError.tsx` (depends on T007)

**Checkpoint**: Phase 2 complete — all core backend/frontend tests pass against real PostgreSQL; User Story phases can proceed cleanly.

---

## Phase 3: User Story 1 — Register a new personal account (Source: `US-01`, Priority: P1, 3 SP) 🎯 MVP Core
**GitHub Issue**: [#3](https://github.com/Valentino-Carmona/RealTimeChat/issues/3)

**Goal**: Enable unauthenticated visitors to register a permanent personal account, land signed in immediately on the minimal authenticated main view (`INV-10`), and dispatch only the non-blocking `welcome` email; reject duplicates (including concurrent races), reserved usernames, and invalid fields with clear inline errors.

**Independent Test**: Submit valid, duplicate (mixed-case and concurrent), reserved, and multi-field invalid registrations via API and UI; verify `201` + `welcome`-only email + immediate landing view, `409` on duplicates, `422` with all failing fields, and `429` throttling.

- [ ] T032 [US1] [RED] Write failing integration tests for `POST /api/v1/auth/register` (`201` persists `users` + `device_sessions` with 30-day `expires_at`, preserves `username` and `email` casing, dispatches **only** `welcome` email without `sign_in_alert`; single case-insensitive duplicate username/email returns `409` `username_taken`/`email_taken`, and sequential dual collision returns `409` `account_conflict` with both `field_errors`; 2 concurrent identical-normalized registrations produce strictly one `201` and one `409`; reserved username & multi-field invalid payload return `422` with all `field_errors`; rate limit returns neutral `429` + `Retry-After`; `FakeEmailSender` failure/latency still returns `201`) in `backend/tests/integration/test_register.py` (depends on T026; covers FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007, FR-008, FR-009, FR-010, FR-030, FR-033, INV-1, INV-2, INV-3, INV-4, INV-8, INV-9, SC-001, SC-006, SC-009, Edge Cases)
- [ ] T033 [US1] [GREEN] Implement `register` use case in `backend/app/modules/accounts/application/service.py`, `POST /api/v1/auth/register` route in `backend/app/modules/accounts/api/router.py` (returning `username_taken`, `email_taken`, or `account_conflict` on dual sequential collision; catching `pgcode 23505`; enforcing rate limits; dispatching `welcome` post-commit via `BackgroundTasks`), and mount the accounts router in `backend/app/main.py` to pass T032 (depends on T032, T022, T026; covers FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007, FR-008, FR-009, FR-010, FR-030, FR-033)
- [ ] T034 [P] [US1] [RED] Write failing Vitest component tests for `RegisterPage` (valid submission navigates to `/`, simultaneous inline errors for invalid/reserved/duplicate fields, accessible labels/`aria-invalid`/`aria-describedby`, password visibility toggle, link to `/login`) and `HomePage` minimal landing view (shows `display_name`, `@username`, calm empty state, settings link, sign-out control) in `frontend/tests/unit/register-page.test.tsx` (depends on T030, T031; covers FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007, FR-008, FR-031, FR-032, INV-10, SC-001, SC-010)
- [ ] T035 [US1] [GREEN] Implement `useRegister` mutation in `frontend/src/features/accounts/api.ts`, registration screen in `frontend/src/features/accounts/pages/RegisterPage.tsx`, and minimal `INV-10` landing view (seam for `002-responsive-app-shell`) in `frontend/src/features/accounts/pages/HomePage.tsx` to pass T034 (depends on T034; covers FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007, FR-008, FR-031, FR-032, INV-10)

**Checkpoint (`US-01`)**: Registration and immediate landing view verified independently (backend real PostgreSQL integration + frontend component tests pass).

---

## Phase 4: User Story 2 — Sign in to an existing account (Source: `US-02`, Priority: P1, 2 SP)
**GitHub Issue**: [#4](https://github.com/Valentino-Carmona/RealTimeChat/issues/4)

**Goal**: Enable registered users to sign in with case-insensitive username or email and untrimmed password, persist sessions across reloads/revisits via 30-day sliding inactivity tokens with rotation and concurrency race safety, receive non-blocking `sign_in_alert`, and enforce anti-enumeration neutrality and throttling.

**Independent Test**: Sign in with mixed-case username and email, verify `sign_in_alert`, reload/reopen persistence, rotation & 15s grace vs reuse revocation, 30-day idle expiry, blank field errors, identical `401` errors, and `GuestOnlyGuard` redirecting signed-in users away only from `/login` and `/register`.

- [ ] T036 [US2] [RED] Write failing integration tests for `POST /api/v1/auth/login` and `POST /api/v1/auth/refresh` (mixed-case username/email login; untrimmed password whitespace preservation; `sign_in_alert` dispatched non-blocking even on email error; empty `identifier` or `len(password) == 0` returns `422` without incrementing `IP + lower(identifier)`; whitespace-only password `"   "` returns `401 invalid_credentials` and increments the counter; wrong password vs unknown identifier return byte-identical `401 invalid_credentials`; symmetric `IP + lower(identifier)` rate limit resets on success; refresh rotates token and extends `expires_at` by 30 days; `previous_refresh_token_hash` within 15s returns `409 refresh_in_progress` without revoking; outside 15s revokes session with `token_reuse`; idle `>= 30 days` returns `401`) in `backend/tests/integration/test_login_and_refresh.py` (depends on T033; covers FR-011, FR-012, FR-013, FR-014, FR-015, FR-030, INV-2, INV-3, INV-4, INV-5, INV-6, INV-8, INV-9, SC-002, SC-003, SC-006, SC-009, A-013, Edge Cases)
- [ ] T037 [US2] [GREEN] Implement `login` and `refresh` use cases in `backend/app/modules/accounts/application/service.py` (dummy Argon2id verify on unknown identifier, `SELECT ... FOR UPDATE` rotation + 15s race window, non-blocking `sign_in_alert`) and wire `POST /api/v1/auth/login` and `POST /api/v1/auth/refresh` in `backend/app/modules/accounts/api/router.py` to pass T036 (depends on T036; covers FR-011, FR-012, FR-013, FR-014, FR-015, FR-030, INV-5, INV-6, INV-8, INV-9)
- [ ] T038 [P] [US2] [RED] Write failing Vitest tests for `LoginPage` (blank field prompt, neutral invalid-credentials banner, post-reset confirmation banner, password toggle, links to `/forgot-password` and `/register`), `GuestOnlyGuard` (redirects signed-in users from `/login` and `/register` to `/`), and `AuthBootstrap` reload hydration in `frontend/tests/unit/login-and-guards.test.tsx` (depends on T030, T031; covers FR-011, FR-012, FR-014, FR-015, FR-031, FR-032, SC-002, SC-010)
- [ ] T039 [US2] [GREEN] Implement `useLogin` mutation in `frontend/src/features/accounts/api.ts`, `frontend/src/features/accounts/pages/LoginPage.tsx`, `AuthGuard`/`GuestOnlyGuard` in `frontend/src/app/guards.tsx`, route tree in `frontend/src/app/router.tsx`, `AuthBootstrap` in `frontend/src/app/App.tsx`, and entrypoint in `frontend/src/main.tsx` to pass T038 (depends on T038, T035; covers FR-011, FR-012, FR-014, FR-015, FR-031, FR-032)

**Checkpoint (`US-02`)**: Registration, persistent sign-in, token rotation, reload hydration, and guest redirects pass independently.

---

## Phase 5: User Story 3 — Sign out of an account (Source: `US-03`, Priority: P1, 1 SP)
**GitHub Issue**: [#5](https://github.com/Valentino-Carmona/RealTimeChat/issues/5)

**Goal**: Terminate strictly the current device session on sign-out, prevent Back-button / direct-URL / stale-tab access to protected views with zero private data leakage, preserve other active devices, and keep saved account data completely intact.

**Independent Test**: Sign in on Device A and Device B, sign out on Device A, verify Device A immediately rejects protected calls/routes (including unexpired Access JWT, Back button, and sibling tab) while Device B remains active and re-login preserves account data.

- [ ] T040 [US3] [RED] Write failing integration tests for `POST /api/v1/auth/logout` and protected `GET /api/v1/users/me` (logout revokes strictly the single device session immediately even while Access JWT is unexpired; expired/missing Bearer JWT falls back to revoking by `refresh_token` body without returning `401`; mismatched valid Bearer JWT + different-session `refresh_token` revokes ONLY the Bearer JWT's `sid`; neither/already-revoked/expired returns idempotent `204`; Device B stays `active`; re-login preserves saved profile intact) in `backend/tests/integration/test_logout.py` (depends on T037; covers FR-016, FR-017, FR-018, INV-6, INV-11, SC-003, SC-007, Edge Cases)
- [ ] T041 [US3] [GREEN] Implement active-session DB check in `backend/app/modules/accounts/api/dependencies.py`, `logout` (Bearer `sid` precedence, expired-JWT fallback to `refresh_token`, idempotent `204`) and `get_current_user` use cases in `backend/app/modules/accounts/application/service.py`, and `POST /api/v1/auth/logout` + `GET /api/v1/users/me` routes in `backend/app/modules/accounts/api/router.py` to pass T040 (depends on T040; covers FR-016, FR-017, FR-018, INV-6, INV-11)
- [ ] T042 [P] [US3] [RED] Write failing Vitest tests for sign-out cleanup (`localStorage` wipe, Zustand clear, `queryClient.clear()`, `BroadcastChannel` `signed_out` event, `navigate("/login", { replace: true })`), `AuthGuard` rendering zero private data while unauthenticated, and `window.pageshow` (`event.persisted === true`) Back-button redirect in `frontend/tests/unit/logout-and-guard.test.tsx` (depends on T039; covers FR-016, FR-017, INV-6, INV-11, SC-003, A-009)
- [ ] T043 [US3] [GREEN] Implement `useLogout` mutation in `frontend/src/features/accounts/api.ts`, sign-out button wiring in `frontend/src/features/accounts/pages/HomePage.tsx`, and `pageshow` `bfcache` re-check inside `frontend/src/app/guards.tsx` to pass T042 (depends on T042; covers FR-016, FR-017, INV-6, INV-11)

**Checkpoint (`US-03`)**: Full P1 MVP authentication lifecycle (`US-01` + `US-02` + `US-03`) is complete and independently verifiable.

---

## Phase 6: User Story 4 — Recover a forgotten password via email (Source: `US-05`, Priority: P2, 5 SP)
**GitHub Issue**: [#6](https://github.com/Valentino-Carmona/RealTimeChat/issues/6)

**Goal**: Provide email-based password recovery with neutral anti-enumeration responses, 30-minute single-use superseding links, log-safe `POST` validation and URL token stripping, current-password reuse allowed, global revocation of all device sessions on completion, non-blocking `password_changed` email, and full access to `/forgot-password` and `/reset-password` even while signed in.

**Independent Test**: Verify neutral `202` on registered vs unregistered email, superseding invalidation, read-only `/validate` rejecting invalid/expired/used/superseded/malformed tokens identically, weak/mismatched reset failing without burning token, valid reset allowing reuse and revoking Device A + B globally, and concurrent double-confirm allowing strictly one success.

- [ ] T044 [US4] [RED] Write failing integration tests for `POST /api/v1/auth/password-recovery/request`, `/validate`, and `/confirm` (registered vs unregistered email return byte-identical `202`, including when `FakeEmailSender` raises/delays on `password_recovery`; empty/malformed email returns `422`; second request supersedes first token; `/validate` is read-only and rejects unknown/malformed/expired-at-30m/used/superseded identically with `400`; invalid/mismatched password returns `422` without consuming link; valid confirm allows current-password reuse, consumes token, revokes ALL active sessions across Device A & B, schedules non-blocking `password_changed` email; concurrent double-confirm yields strictly one `200` and one `400`; neutral `429` throttling; zero raw tokens/links in logs) in `backend/tests/integration/test_password_recovery.py` (depends on T041; covers FR-023, FR-024, FR-025, FR-026, FR-027, FR-028, FR-029, FR-030, FR-033, INV-4, INV-5, INV-6, INV-7, INV-8, INV-9, SC-002, SC-004, SC-006, SC-007, SC-009, A-004, A-006, A-007, Edge Cases)
- [ ] T045 [US4] [GREEN] Implement `request_password_recovery`, `validate_password_recovery`, and `confirm_password_recovery` use cases in `backend/app/modules/accounts/application/service.py` (with `FOR UPDATE` supersede, atomic conditional `UPDATE ... RETURNING user_id`, global session revocation, non-blocking `password_changed` dispatch) and wire the 3 recovery endpoints in `backend/app/modules/accounts/api/router.py` to pass T044 (depends on T044; covers FR-023, FR-024, FR-025, FR-026, FR-027, FR-028, FR-029, FR-030, FR-033, INV-5, INV-6, INV-7, INV-8)
- [ ] T046 [P] [US4] [RED] Write failing Vitest tests for `ForgotPasswordPage` (inline email format error, identical neutral confirmation, accessible while signed in with `"Back to app"` link) and `ResetPasswordPage` (captures `?token=` synchronously before `window.history.replaceState` so React 19 `StrictMode` double-mount preserves the token, validates via `POST`, renders invalid/expired/missing screen with `"Request a new recovery link"` CTA including on simulated reload after strip, rejects weak/mismatched passwords without losing token state, on success clears local auth/cache, broadcasts `signed_out`, navigates to `/login` with success banner) in `frontend/tests/unit/password-recovery-pages.test.tsx` (depends on T043; covers FR-023, FR-024, FR-025, FR-026, FR-027, FR-028, FR-029, FR-031, FR-032, FR-033, INV-5, INV-7, SC-004, SC-010, A-004)
- [ ] T047 [US4] [GREEN] Implement password recovery API mutations in `frontend/src/features/accounts/api.ts`, `frontend/src/features/accounts/pages/ForgotPasswordPage.tsx`, `frontend/src/features/accounts/pages/ResetPasswordPage.tsx` (capturing `?token=` synchronously via `useState` lazy initializer or `useRef` guard before `replaceState` for `StrictMode` safety), and mount both unguarded routes in `frontend/src/app/router.tsx` to pass T046 (depends on T046; covers FR-023, FR-024, FR-025, FR-026, FR-027, FR-028, FR-029, FR-031, FR-032, FR-033)

**Checkpoint (`US-05`)**: Password recovery flow works end-to-end with anti-enumeration, single-use 30-min superseding links, and global session revocation.

---

## Phase 7: User Story 5 — Edit display name (Source: `US-04`, Priority: P3, 2 SP)
**GitHub Issue**: [#7](https://github.com/Valentino-Carmona/RealTimeChat/issues/7)

**Goal**: Enable signed-in users to view read-only username and email (preserving original registration casing) and update their trimmed Unicode display name (1–50 code points, internal spaces preserved) as the single authoritative visible identity across the app.

**Independent Test**: Open `/settings`, confirm read-only fields preserve casing, save `"  Alex  Rivera  "` → `"Alex  Rivera"` persisting across reload and on `/`, verify no-op save, reject invalid values leaving prior name unchanged, and reject attempts to patch `username`/`email`.

- [ ] T048 [US5] [RED] Write failing integration tests for `PATCH /api/v1/users/me` (`"  Alex  Rivera  "` trims outer whitespace to `"Alex  Rivera"` preserving internal spaces and persists across `GET /api/v1/users/me`; no-op save returns `200`; `""`, `"   "`, 51-char, newline, tab, and invisible chars return `422` leaving prior name unchanged; extra fields `username`/`email` rejected with `422`; original email and username casing preserved; unauthenticated returns `401`) in `backend/tests/integration/test_profile_settings.py` (depends on T041; covers FR-019, FR-020, FR-021, FR-022, INV-1, INV-2, INV-3, SC-001, SC-005, Edge Cases)
- [ ] T049 [US5] [GREEN] Implement `update_display_name` use case in `backend/app/modules/accounts/application/service.py` and `PATCH /api/v1/users/me` route (`extra="forbid"`) in `backend/app/modules/accounts/api/router.py` to pass T048 (depends on T048; covers FR-019, FR-020, FR-021, FR-022, INV-1, INV-2, INV-3)
- [ ] T050 [P] [US5] [RED] Write failing Vitest tests for `SettingsPage` (editable display name, read-only username & email with original casing, auto-trim on save updating cached user reflected on `/`, invalid input error leaving displayed persisted name unchanged, `role="status"` confirmation announcement, sign-out action) in `frontend/tests/unit/settings-page.test.tsx` (depends on T043; covers FR-019, FR-020, FR-021, FR-022, FR-032, INV-1, INV-2, INV-3, SC-005, SC-010)
- [ ] T051 [US5] [GREEN] Implement `useUpdateDisplayName` mutation in `frontend/src/features/accounts/api.ts`, `frontend/src/features/accounts/pages/SettingsPage.tsx`, and mount protected `/settings` route in `frontend/src/app/router.tsx` to pass T050 (depends on T050; covers FR-019, FR-020, FR-021, FR-022, FR-032)

**Checkpoint (`US-04`)**: All 5 user stories (`US-01`–`US-05`) are complete and independently verified across backend and frontend.

---

## Phase 8: Polish, E2E Verification, CI & Cross-Cutting Concerns
**GitHub Issue**: [#8](https://github.com/Valentino-Carmona/RealTimeChat/issues/8)

**Purpose**: Verify full end-to-end journeys against live backend + real PostgreSQL + test outbox seam, enforce WCAG 2.2 AA accessibility and English copy, wire blocking GitHub Actions CI gates, and execute `quickstart.md` validation.

- [ ] T052 [P] Write Playwright E2E suite covering registration (`welcome`-only via `/api/v1/__test__/outbox`), case-insensitive duplicates and reserved names, sign-in persistence & anti-enumeration, Device A vs B isolation, multi-tab sign-out & Back-button protection, display name editing + read-only casing, and full password recovery flow (supersede, `?token=` strip, invalid password keeps link, current-password reuse, global revocation, `password_changed` email) in `frontend/tests/e2e/accounts-and-sessions.spec.ts` (depends on T035, T039, T043, T047, T051; covers SC-001, SC-002, SC-003, SC-004, SC-005, SC-006, SC-007, SC-008, SC-009, quickstart V-01..V-07)
- [ ] T053 [P] Write Playwright WCAG 2.2 AA keyboard navigation, visible focus ring, label/`aria-invalid`/`aria-describedby` linkage, `>= 44px` mobile touch target, contrast, and English-only copy checks across all 7 views in `frontend/tests/e2e/accessibility.spec.ts` (depends on T035, T039, T043, T047, T051; covers FR-032, SC-010, quickstart V-08)
- [ ] T054 Create GitHub Actions CI workflow running backend (`ruff check`, `ruff format --check`, `mypy --strict app tests`, Alembic round-trip `upgrade head` → `downgrade base` → `upgrade head`, and `pytest` against `postgres:17-alpine`) and frontend (`ESLint`, `tsc --noEmit`, `Vitest`, `npm run build`, Playwright E2E against live test-mode backend) in `.github/workflows/ci.yml` (depends on T002, T004, T052, T053; covers Constitution Principle VIII)
- [ ] T055 Execute all local CI commands (including Alembic round-trip `upgrade head` → `downgrade base` → `upgrade head`) and end-to-end scenarios `V-01`–`V-08` (and record pre-release manual Brevo smoke check `V-09` status) per `specs/001-accounts-and-sessions/quickstart.md` (depends on T054; covers SC-001, SC-002, SC-003, SC-004, SC-005, SC-006, SC-007, SC-008, SC-009, SC-010)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup: `T001`–`T007`)**: No dependencies — starts immediately.
- **Phase 2 (Foundational: `T008`–`T031`)**: Depends on Phase 1 — **blocks all User Story phases**.
- **Phase 3 (`US1` / `US-01`: `T032`–`T035`)**: Depends on Phase 2.
- **Phase 4 (`US2` / `US-02`: `T036`–`T039`)**: Depends on Phase 3 (reuses `service.py`/`router.py` registration baseline and `HomePage.tsx`).
- **Phase 5 (`US3` / `US-03`: `T040`–`T043`)**: Depends on Phase 4 (requires `login`/`refresh`/`guards.tsx`).
- **Phase 6 (`US4` / `US-05`: `T044`–`T047`)**: Depends on Phase 5 (verifies global revocation of active Device A + B sessions and signed-in recovery UX).
- **Phase 7 (`US5` / `US-04`: `T048`–`T051`)**: Depends on Phase 5 (reuses `GET /api/v1/users/me` and `AuthGuard`; independent of Phase 6 so Phase 6 and Phase 7 backend/frontend files can run in parallel once Phase 5 finishes if coordinated carefully on `service.py`/`router.py`).
- **Phase 8 (Polish & E2E: `T052`–`T055`)**: Depends on Phases 3–7.

### Within Each User Story

- Backend `[RED]` → Backend `[GREEN]` (strictly sequential)
- Frontend `[RED]` → Frontend `[GREEN]` (strictly sequential; `[RED]` can start in parallel with backend once Phase 2 finishes)
- Every story ends with an independent Checkpoint.

### Parallel Opportunities

- **Phase 1**: `T002`, `T003`, `T004`, `T005`, `T006` run concurrently after/alongside `T001`.
- **Phase 2**: `T008`, `T011`, `T014`, `T016`, `T018`, `T020`, `T027`, `T029`, `T031` run in parallel (distinct files).
- **Phases 3–7**: Frontend `[RED]` test tasks (`T034`, `T038`, `T042`, `T046`, `T050`) run in parallel with their corresponding backend `[RED]`/`[GREEN]` pairs.
- **Phase 8**: `T052`, `T053`, and `T054` (after E2E files are drafted) can be authored concurrently.

### Parallel Example: User Story 1 (`Phase 3`)

```text
Backend lane:  T032 [US1] [RED] test_register.py  →  T033 [US1] [GREEN] service.py + router.py
Frontend lane: T034 [P] [US1] [RED] register-page.test.tsx  →  T035 [US1] [GREEN] api.ts + RegisterPage.tsx + HomePage.tsx
```

---

## Implementation Strategy

### MVP First (P1 Lifecycle Only)

1. Complete **Phase 1 (Setup)** + **Phase 2 (Foundational)** → verified backend core, migrations, validators, Brevo/stub adapters, and frontend auth client.
2. Complete **Phase 3 (`US-01`)** + **Phase 4 (`US-02`)** + **Phase 5 (`US-03`)** → full permanent accounts, persistent multi-device sessions, and clean sign-out MVP.
3. Validate P1 checkpoint before layering `US-05` and `US-04`.

### Incremental Full Delivery (`001-accounts-and-sessions`)

4. Complete **Phase 6 (`US-05`)** → email-based password recovery with 30-min single-use superseding links and global revocation.
5. Complete **Phase 7 (`US-04`)** → display name editing as single authoritative visible identity + read-only casing-preserved username/email.
6. Complete **Phase 8 (Polish & E2E)** → Playwright E2E, WCAG 2.2 AA audit, GitHub Actions CI, and `quickstart.md` verification (`V-01`–`V-08`, plus manual `V-09` Brevo smoke test pre-release).

---

## Summary & Traceability Check

- **Total tasks**: **55** (`T001`–`T055`)
- **Breakdown by phase**:
  - Phase 1 (Setup): 7 tasks (`T001`–`T007`)
  - Phase 2 (Foundational): 24 tasks (`T008`–`T031`, including **8** `[RED] → [GREEN]` pairs)
  - Phase 3 (`[US1]` / `US-01` P1, 3 SP): 4 tasks (`T032`–`T035`, **2** `[RED] → [GREEN]` pairs)
  - Phase 4 (`[US2]` / `US-02` P1, 2 SP): 4 tasks (`T036`–`T039`, **2** `[RED] → [GREEN]` pairs)
  - Phase 5 (`[US3]` / `US-03` P1, 1 SP): 4 tasks (`T040`–`T043`, **2** `[RED] → [GREEN]` pairs)
  - Phase 6 (`[US4]` / `US-05` P2, 5 SP): 4 tasks (`T044`–`T047`, **2** `[RED] → [GREEN]` pairs)
  - Phase 7 (`[US5]` / `US-04` P3, 2 SP): 4 tasks (`T048`–`T051`, **2** `[RED] → [GREEN]` pairs)
  - Phase 8 (Polish, E2E & CI): 4 tasks (`T052`–`T055`)
- **Total `[RED] → [GREEN]` pairs**: **18 pairs** (36 TDD tasks)
- **Coverage**: 5/5 User Stories (`US-01`–`US-05`), 33/33 Functional Requirements (`FR-001`–`FR-033`), 11/11 Invariants (`INV-1`–`INV-11`), 10/10 Success Criteria (`SC-001`–`SC-010`), 12/12 Edge Case groups, 3/3 PostgreSQL entities (`users`, `device_sessions`, `password_reset_tokens`), 9/9 REST endpoints (+ `/health` + test-only outbox), 4/4 email templates, and 6/6 frontend routes (7 views).
