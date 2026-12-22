# Phase 0 Research: Accounts and Sessions (`001-accounts-and-sessions`)

**Date**: 2026-12-22  
**Feature**: `001-accounts-and-sessions`  
**Spec**: [spec.md](spec.md)

Every technical decision below follows the strict `Decision / Rationale / Alternatives considered` format and is traced directly to `spec.md` requirements, invariants, clarifications, `.specify/memory/constitution.md` (v1.1.0), and owner-confirmed technical constraints. Zero unapproved dependencies or external services are introduced.

---

## R-01: Production `EmailSender` HTTP API Provider (Resolves Constitution Deferred Item)

**Decision**: Implement **Brevo** transactional HTTP Email API (`POST https://api.brevo.com/v3/smtp/email`) using `httpx.AsyncClient` behind an abstract `EmailSender` port (`backend/app/modules/accounts/domain/ports.py`), with an in-memory `FakeEmailSender` stub strictly restricted to `APP_ENV=test` (`pytest`). Enforce a fail-fast startup check refusing to boot when `APP_ENV != "test"` and Brevo credentials (`BREVO_API_KEY`, `EMAIL_FROM_ADDRESS`) are missing or `EMAIL_PROVIDER != "brevo"`.

**Rationale**: Resolves the deferred provider selection in `.specify/memory/constitution.md` (v1.1.0) per owner confirmation. Brevo offers 300 free transactional emails/day to any recipient using a verified sender address without requiring a custom domain, and uses HTTPS (`httpx`) to bypass Render Free Tier outbound SMTP restrictions (`INV-8`, `FR-009`, `FR-013`, `FR-024`, `FR-028`, `A-012`, Constitution Principle VI). The `EmailSender` port isolates provider specifics so automated tests never emit real network emails and future provider swaps require only one new adapter.

**Alternatives considered**:
- **Resend HTTP API**: Rejected because its free tier restricts sending to the account owner's email until a custom domain is DNS-verified, blocking multi-user testing of `US-05` without purchasing a domain.
- **SMTP (`smtplib` / `aiosmtplib`)**: Rejected because Render Free Tier restricts outbound SMTP ports and Constitution Principle VI mandates an async HTTP Email API.
- **Direct Brevo SDK package**: Rejected because a single `POST` via `httpx` (already authorized) avoids an extra dependency, keeps memory lower on Render Free Tier (512 MB RAM), and gives explicit timeout/retry control.

---

## R-02: Non-Blocking Transactional Email Dispatch & Operational Recovery Failure Handling

**Decision**: Commit all primary database state first, then dispatch all four transactional emails (`welcome`, `sign_in_alert`, `password_changed`, and `password_recovery`) asynchronously via FastAPI `BackgroundTasks` (post-response in-process execution with `httpx` timeout of 5s connect / 10s read). Perform up to 2 short retries with exponential backoff (0.5s, 1.5s) exclusively for transient network/timeout or HTTP `429`/`5xx` responses; never retry `4xx` configuration/payload errors. Log structured JSON metadata (`event`, `email_type`, `provider_status`, `attempt`, `outcome`) strictly omitting email body, recovery token, recovery URL, and plaintext recipient secrets (`FR-033`). Always return the exact same neutral HTTP response on `password_recovery/request` regardless of account existence or delivery outcome.

**Rationale**: Guarantees `outcome(primary_flow)` is fully independent of `latency(email)` and `outcome(email)` for `welcome`, `sign_in_alert`, and `password_changed` (`INV-8`, `SC-006`, `FR-009`, `FR-013`, `FR-028`). Dispatching `password_recovery` after returning the HTTP response also removes response-timing side channels between registered and unregistered emails (`INV-5`, `SC-002`, `A-007`). Sending only `welcome` on registration (and `sign_in_alert` only on explicit `US-02` sign-in) honors the Session 2026-12-22 clarification.

**Alternatives considered**:
- **Inline awaited HTTP call during request**: Rejected because provider latency or outage would delay/fail registration, sign-in, or password reset (`INV-8`) and leak account existence via response latency on recovery requests (`INV-5`).
- **External task queue (Celery / RQ / Redis)**: Rejected because Render Free Tier provides 512 MB RAM and zero Redis; Constitution Principle IV prohibits speculative broker overhead.
- **Database outbox table with polling worker**: Deferred as overengineering for `001-accounts-and-sessions`; bounded in-process retries cover transient blips with zero extra Neon compute hours or polling loops.

---

## R-03: Cross-Origin Multi-Device Authentication & Token Architecture

**Decision**: Use a dual-token, cookie-free architecture tailored to `*.onrender.com` (Public Suffix List cross-site topology):
- **Access Token**: Short-lived signed JWT (`PyJWT`, `HS256`, 15-minute TTL, claims: `sub`, `sid`, `iat`, `exp`, `typ="access"`), held **strictly in memory** inside the frontend Zustand auth store (never persisted to `localStorage` or `sessionStorage`).
- **Refresh Token**: Opaque 256-bit CSPRNG token (`secrets.token_urlsafe(32)`), persisted client-side in `localStorage` under key `rtc_refresh_token` and stored server-side solely as a **SHA-256 hex digest** in `device_sessions.refresh_token_hash`.
- **Rotation & Concurrency Safety**: Every `POST /api/v1/auth/refresh` locks the session row (`SELECT ... FOR UPDATE`), verifies session status and sliding inactivity expiry, issues a new Access JWT and rotates to a brand-new Refresh Token, storing the previous hash in `previous_refresh_token_hash` with `last_rotated_at`.
  - If a client presents `previous_refresh_token_hash` within a **15-second race window** after rotation, return `409 Conflict` (`refresh_in_progress`) so a racing tab re-reads the newly rotated token from `localStorage` without destroying the valid session.
  - If a client presents a stale/revoked token **outside** that 15-second window, immediately revoke that device session (`revocation_reason="token_reuse"`) and return `401 Unauthorized`.
- **Multi-Tab Coordination (`A-009`)**: Frontend serializes refresh calls across tabs sharing the same browser profile using the Web Locks API (`navigator.locks.request("rtc_auth_refresh", ...)`) with an in-memory promise dedupe fallback, and broadcasts `token_rotated` / `signed_out` events via `BroadcastChannel("rtc_auth")` (with `window.storage` event fallback).

**Rationale**: Because separate `*.onrender.com` subdomains are cross-site under the Public Suffix List, third-party `HttpOnly` cookies fail in Safari/Firefox/strict Chrome (Constitution Principle VI). Storing only the opaque refresh token in `localStorage` enables persistent sessions across browser restarts (`US-02` AC-2.1, `INV-6`), keeps distinct devices/profiles cleanly isolated (`US-03` AC-3.1), and leaves Access JWTs memory-only. Hashing tokens at rest prevents raw credential exposure on database leaks (`FR-010`, `FR-033`). Because hashed tokens cannot be re-returned plaintext on race retries, combining `navigator.locks` with the 15-second `409` grace window eliminates accidental multi-tab self-logout while preserving token-reuse theft detection.

**Alternatives considered**:
- **`HttpOnly; SameSite=None; Secure` cookies**: Rejected by Constitution Principle VI because `*.onrender.com` is on the Public Suffix List and strict browsers block cross-site cookies.
- **Storing Access JWT in `localStorage`**: Rejected to minimize exposure window; short-lived memory-only Access JWTs reduce blast radius while refresh handles reloads transparently.
- **Non-rotating static Refresh Tokens**: Rejected because Constitution Principle VI explicitly requires rotating, revocable per-device Refresh tokens.
- **Storing encrypted plaintext refresh tokens for idempotent replay**: Rejected as unnecessary cryptographic surface and secret-management risk compared to `navigator.locks` + SHA-256 hashing + `409` race response.

---

## R-04: Sliding Inactivity Session Expiration (`A-013`)

**Decision**: Configure sliding inactivity expiration to **30 days** (`SESSION_INACTIVITY_DAYS=30`, configurable via environment variable with default `30`). On session creation and every successful refresh rotation, set `last_activity_at = now_utc` and `expires_at = now_utc + timedelta(days=30)`. Evaluate session status authoritatively in UTC on every protected request and refresh: `revoked` if `revoked_at IS NOT NULL`, `expired` if `now_utc >= expires_at`, otherwise `active`. Do not update `last_activity_at` on routine `GET /api/v1/users/me` reads (only on token issuance/refresh, which occurs at most every 15 minutes during active use).

**Rationale**: Resolves `A-013` per owner confirmation. Thirty days keeps active returning users signed in effortlessly across visits (`AC-2.1`, `INV-6`) while expiring abandoned devices automatically without affecting active devices. Updating `last_activity_at` only on refresh (instead of every `GET`) avoids write amplification on Neon PostgreSQL Free Tier while keeping effective sliding accuracy within 15 minutes.

**Alternatives considered**:
- **7-day idle window**: Rejected as too aggressive for casual personal messaging users revisiting after a vacation.
- **No expiration (infinite sessions)**: Rejected by Session 2026-12-22 clarification (`INV-6`).
- **Background cron job marking rows `expired`**: Rejected because UTC evaluation against `expires_at` is deterministic, atomic, and consumes zero idle Neon compute hours.

---

## R-05: Password Hashing & Anti-Enumeration Timing Protection

**Decision**: Use **Argon2id** via `pwdlib[argon2]` (`PasswordHash.recommended()`, wrapping `argon2-cffi`). Size Argon2id parameters conservatively for Render Free Tier (512 MB RAM, 0.1 shared CPU): `time_cost=2`, `memory_cost=19456` (19 MiB), `parallelism=1` (OWASP Password Storage Cheat Sheet baseline for Argon2id, keeping concurrent peak RAM well under Render limits and CPU latency reasonable). Precompute a single startup dummy Argon2id hash and execute a dummy verification whenever sign-in receives an unknown username/email (`INV-5`). Never trim passwords before hashing or verification (`INV-4`). Run Argon2id hashing/verification via `asyncio.to_thread` / `anyio.to_thread.run_sync` so the single Uvicorn async event loop is never blocked.

**Rationale**: Complies with Constitution Principle VI (Argon2id), Principle IV (Render Free Tier 512 MB RAM / 0.1 CPU), `FR-010`, `FR-014`, and `INV-5`. Offloading CPU-bound Argon2id to a worker thread keeps FastAPI responsive under concurrent requests. OWASP 19 MiB / `t=2` / `p=1` balances strong memory-hard protection against Render Free Tier RAM constraints (even 5 concurrent logins use ~95 MiB transiently).

**Alternatives considered**:
- **High-memory Argon2id defaults (64 MiB+ per hash)**: Rejected because a burst of 6–8 concurrent logins/registrations on Render Free Tier (512 MB total RAM including Python + SQLAlchemy) risks OOM termination.
- **`bcrypt` / `pbkdf2`**: Rejected because Constitution Principle VI explicitly mandates Argon2id.
- **Synchronous Argon2id directly on the asyncio event loop**: Rejected because it would stall all other concurrent HTTP requests on a single-worker Uvicorn process.

---

## R-06: Password Recovery Token Storage, Log Safety & Validation Endpoint

**Decision**: Generate password recovery tokens with `secrets.token_urlsafe(32)` (256-bit entropy). Store only the **SHA-256 hex digest** in `password_reset_tokens.token_hash` with `expires_at = issued_at + timedelta(minutes=30)` (UTC). Enforce at most one active link per account using both a transaction-level `SELECT ... FOR UPDATE` on the user row, an update marking prior unused rows `superseded_at = now_utc`, and a PostgreSQL partial unique index (`WHERE used_at IS NULL AND superseded_at IS NULL`). Consume links atomically via conditional `UPDATE ... WHERE token_hash = :hash AND used_at IS NULL AND superseded_at IS NULL AND expires_at > :now RETURNING user_id` strictly on valid password reset submission (`INV-7`, `A-006`). Expose `POST /api/v1/auth/password-recovery/validate` (with `{ "token": "..." }` in the JSON request body) instead of `GET ...?token=...` so secret tokens never appear in HTTP access logs, proxy logs, or `Referer` headers (`FR-033`). Deliver the frontend URL `{FRONTEND_BASE_URL}/reset-password?token={raw_token}`; on mount, the React route reads the token into memory and immediately strips it from the address bar via `window.history.replaceState(..., "/reset-password")` (keeping a fallback reference only in React state for the active page session).

**Rationale**: Enforces `INV-7`, `AC-5.1`–`AC-5.5`, `SC-004`, and `FR-033`. Conditional atomic `UPDATE` guarantees strictly one concurrent reset succeeds even under race conditions. Posting the token in the JSON body prevents leaking recovery tokens to backend access logs. Stripping `?token=` from browser history reduces exposure via browser history or copy-pasted URLs while preserving direct link usability (including reloading? Wait: note in `ui-routes.md` that stripping `?token=` after capturing in React state means a full page refresh requires re-clicking the email link; keeping it clean via `replaceState` protects `Referer` and shoulder-surfing while allowing validation/submission retries without losing React state).

**Alternatives considered**:
- **`GET /api/v1/auth/password-recovery/validate?token=...`**: Rejected because query strings are routinely logged by load balancers, CDNs, and Uvicorn access logs, risking violation of `FR-033`.
- **Signed stateless JWT recovery tokens**: Rejected because single-use consumption (`used_at`) and immediate superseding invalidation (`superseded_at`) require server-side persistent state anyway (`INV-7`).
- **Storing plaintext tokens in Postgres**: Rejected to minimize blast radius if the database is read unexpectedly.

---

## R-07: In-Memory Rate Limiting Behind a Port (`INV-9`, `A-008`)

**Decision**: Define an abstract `RateLimiter` port (`backend/app/shared/rate_limit.py`) with a sliding-window in-memory `InMemoryRateLimiter` implementation suitable for single-worker Render Free Tier (zero Redis overhead, matching Constitution Principle IV). Extract client IP respecting Render's reverse proxy (`X-Forwarded-For` leftmost trusted hop when `TRUST_PROXY_HEADERS=true`, fallback to `request.client.host`). Bound internal dictionary memory via lazy pruning and a hard cap on tracked keys (LRU eviction above 10,000 keys) so attackers cannot exhaust 512 MB RAM with spoofed keys.

Concrete thresholds (all returning HTTP `429 Too Many Requests`, `Retry-After` header, and neutral error message identical regardless of account existence per `INV-5`):

| Endpoint | Limit Key | Threshold / Window | Neutral Error Code & Message |
| --- | --- | --- | --- |
| `POST /api/v1/auth/register` | Client IP | 5 requests / 15 min | `rate_limited` — "Too many attempts. Please wait a moment and try again." |
| `POST /api/v1/auth/login` | Client IP | 15 requests / 5 min | `rate_limited` — "Too many attempts. Please wait a moment and try again." |
| `POST /api/v1/auth/login` | IP + `lower(identifier)` | 5 failed attempts / 15 min | `rate_limited` — "Too many attempts. Please wait a moment and try again." |
| `POST /api/v1/auth/password-recovery/request` | Client IP | 5 requests / 15 min | `rate_limited` — "Too many attempts. Please wait a moment and try again." |
| `POST /api/v1/auth/password-recovery/request` | `lower(email)` (well-formed only) | 3 requests / 15 min | `rate_limited` — "Too many attempts. Please wait a moment and try again." |
| `POST /api/v1/auth/password-recovery/validate` | Client IP | 20 requests / 15 min | `rate_limited` — "Too many attempts. Please wait a moment and try again." |
| `POST /api/v1/auth/password-recovery/confirm` | Client IP | 10 requests / 15 min | `rate_limited` — "Too many attempts. Please wait a moment and try again." |
| `POST /api/v1/auth/refresh` | Client IP | 30 requests / 5 min | `rate_limited` — "Too many attempts. Please wait a moment and try again." |

Notice: keying `login` failures by `IP + lower(identifier)` and `password-recovery/request` by `lower(email)` **always counts both registered and unregistered inputs identically**, ensuring zero account enumeration (`INV-5`, `SC-002`, `SC-009`). On successful login, reset only the `IP + lower(identifier)` failure counter for that key. Make limits overridable via environment/config (and toggleable/resettable per test via dependency override in `pytest`).

**Rationale**: Resolves `A-008` and satisfies `INV-9`, `INV-5`, `FR-030`, and `SC-009` with zero Redis infrastructure. The bounded LRU dictionary prevents memory leaks on Render Free Tier (512 MB RAM).

**Alternatives considered**:
- **Redis-backed rate limiter (Upstash / Redis Cloud)**: Rejected to avoid extra external infrastructure/cost and preserve single-service Render Free Tier simplicity (Constitution Principle IV).
- **Database-backed rate limit table**: Rejected because every brute-force login burst would burn Neon compute hours and write IOPS.
- **Per-account lockout without IP scoping**: Rejected because an attacker could permanently lock out a known username/email (DoS) and leak account existence if unregistered identifiers behave differently.

---

## R-08: Reserved Usernames List (`INV-2`, `A-014`)

**Decision**: Enforce a single authoritative, immutable `frozenset[str]` of lowercase reserved usernames (`RESERVED_USERNAMES`) in `backend/app/modules/accounts/domain/validators.py` (mirrored identically in `frontend/src/features/accounts/validation.ts` for fast inline feedback, with backend authoritative):

```text
admin, administrator, api, app, auth, billing, chat, config, contact,
delete, edit, help, home, info, login, logout, me, mod, moderator,
new, null, official, owner, profile, realtimechat, register, reset,
root, search, security, settings, signin, signout, signup, staff,
static, support, sys, system, team, undefined, user, users, web, ws
```

(45 reserved words.) Match strictly via `username.lower() in RESERVED_USERNAMES`. When matched, return field-specific inline error code `username_reserved` with message `"This username is reserved and cannot be used."`.

**Rationale**: Resolves `A-014` per owner confirmation. Covers platform/brand impersonation (`admin`, `support`, `system`, `official`, `staff`, `moderator`, `realtimechat`), route/API path collisions (`api`, `auth`, `login`, `logout`, `register`, `reset`, `settings`, `search`, `profile`, `me`, `users`, `chat`, `ws`), and common sentinel literals (`null`, `undefined`, `root`). Kept intentionally small so ordinary user handles are rarely blocked.

**Alternatives considered**:
- **Allowing any valid username**: Rejected by Session 2026-12-22 clarification.
- **Database table for reserved usernames**: Rejected as overengineering because there is no administrative UI or moderation dashboard (Constitution Principle I) and changes only happen via code updates.

---

## R-09: Display Name, Email, Username & Password Validation Rules (Cross-Stack Parity)

**Decision**: Implement exact parity between backend (`backend/app/modules/accounts/domain/validators.py`) and frontend (`frontend/src/features/accounts/validation.ts`), with backend always authoritative:
- **Display name (`INV-1`)**:
  - Apply outer trim only (`.strip()` in Python / `.trim()` in JS); preserve consecutive internal spaces verbatim.
  - Measure Unicode code points: `len(trimmed)` in Python / `Array.from(trimmed).length` in TS (`1 <= count <= 50`).
  - Reject line breaks (`\r`, `\n`, `\v`, `\f`, `\u0085`, `\u2028`, `\u2029`), Unicode category `Cc` (control characters including `\t`), `Zl`/`Zp`, and explicit invisible/bidirectional format characters (`\u00ad`, `\u034f`, `\u180e`, `\u200b`, `\u200c`, `\u200e`, `\u200f`, `\u202a`–`\u202e`, `\u2060`–`\u206f`, `\ufeff`).
  - Allow Unicode letters, numbers, punctuation, regular spaces, and standard keyboard emojis—explicitly permitting `U+200D` (ZWJ) and `U+FE0F` (VS16) so compound emojis (e.g., `👩‍💻`, `❤️`) work cleanly without opening arbitrary invisible-name spoofing. Reject a name consisting solely of ZWJ/VS16 characters or containing leading/trailing/standalone invisible chars.
- **Username (`INV-2`)**:
  - Never trim silently; reject any leading, trailing, or internal whitespace with a clear error.
  - Regex: `^[A-Za-z0-9_-]{3,30}$`.
  - Reject reserved names case-insensitively (`R-08`).
  - Preserve original casing in `users.username`; store `username_normalized = username.lower()` with a `UNIQUE` constraint for case-insensitive uniqueness and lookup.
- **Email (`INV-3`, `A-005`)**:
  - Trim leading and trailing whitespace; reject empty or internal whitespace.
  - Validate syntax with `email_validator.validate_email(trimmed, check_deliverability=False, test_environment=False)` (`pydantic[email]`). Note: store **`trimmed` (original casing after trimming)** in `users.email` rather than `email_validator`'s lowercased domain `normalized` value, and store `trimmed.lower()` in `users.email_normalized` for unique constraint and lookup.
  - Max length check: 254 characters (RFC 5321 practical max) to match column sizing cleanly.
- **Password (`INV-4`)**:
  - Never trim.
  - Measure Unicode code points (`len(pw)` in Python / `Array.from(pw).length` in TS): `8 <= count <= 128`.
  - Require all 4 classes:
    1. Uppercase ASCII: `[A-Z]`
    2. Lowercase ASCII: `[a-z]`
    3. Digit ASCII: `[0-9]`
    4. Visible non-whitespace symbol: at least one char outside `[A-Za-z0-9]` that is not whitespace and whose Unicode category is not in `{"Cc", "Cf", "Zl", "Zp", "Zs"}`.
  - On registration and reset, return all failing rule messages simultaneously (`field_errors.password`) so the user can fix every issue in one pass.
  - On sign-in, check only non-empty (`FR-015`) and never reveal complexity rules (`INV-4`, `INV-5`).

**Rationale**: Guarantees identical validation semantics across client and server, prevents JavaScript UTF-16 `.length` bugs on emojis and astral Unicode characters, preserves compound emojis alongside invisible-character rejection, and keeps original email/username casing intact for display (`INV-1`–`INV-4`, Clarifications 2026-12-22).

**Alternatives considered**:
- **Rejecting all Unicode category `Cf` characters unconditionally**: Rejected because compound emojis (e.g., `👨‍💻`, `🏳️‍🌈`) require `U+200D` (ZWJ).
- **Counting UTF-8 bytes or UTF-16 code units for password/display-name length**: Rejected because Session 2026-12-22 clarification explicitly requires Unicode code points.
- **Using `email_validator`'s lowercased `normalized` string as display email**: Rejected because it silently lowercases the domain part, violating Session 2026-12-22 clarification to preserve original registration casing.

---

## R-10: Neon PostgreSQL PgBouncer Pooling & Local Docker Setup

**Decision**: Configure SQLAlchemy 2.0 async engine (`postgresql+asyncpg://...`) with Neon Free Tier / PgBouncer transaction-mode compatibility:
- `pool_pre_ping=True`
- `pool_size=5`, `max_overflow=5`, `pool_recycle=300`, `pool_timeout=15`
- `connect_args={"statement_cache_size": 0, "prepared_statement_cache_size": 0}` (disables asyncpg prepared statements that collide under PgBouncer transaction pooling)
- Provide root `docker-compose.yml` running `postgres:17-alpine` on local port `5432` with healthcheck (`pg_isready`) and persistent volume for local development and integration testing (`pytest` against real PostgreSQL).
- Manage schema via **Alembic** configured with `async_engine` (using direct/unpooled `DATABASE_MIGRATION_URL` when supplied on Neon, falling back to `DATABASE_URL` locally).
- Store all timestamps as `TIMESTAMPTZ` (timezone-aware UTC, enforced via `datetime.now(timezone.utc)` and `server_default=text("now()")`).

**Rationale**: Satisfies Constitution Principle IV (Neon Free Tier + PgBouncer compatibility), Principle V (root `docker-compose.yml`), and Principle III / `A-011` (authoritative UTC timestamps). Disabling asyncpg prepared statement caching avoids `DuplicatePreparedStatementError` under Neon PgBouncer.

**Alternatives considered**:
- **SQLite for unit/integration tests**: Rejected because Constitution Principle VIII requires integration tests against **real PostgreSQL**, and partial unique indexes / `SELECT ... FOR UPDATE` / case-insensitive constraints behave differently on SQLite.
- **Large SQLAlchemy pool (`pool_size=20+`)**: Rejected because Render Free Tier + Neon Free Tier have low memory and connection budgets.

---

## R-11: Protected-View Guard, Back-Button (`bfcache`) Protection & Route Matrix

**Decision**: Use `react-router-dom` with explicit `AuthGuard` (protected routes) and `GuestOnlyGuard` (sign-in & registration only) plus unguarded shared routes (`/forgot-password`, `/reset-password`):
- `/register` and `/login`: guarded by `GuestOnlyGuard` → redirects authenticated users to `/` (`FR-031`).
- `/forgot-password` and `/reset-password`: accessible to **both** unauthenticated visitors and already signed-in users (`FR-026`, Clarification 2026-12-22). Completing a reset revokes all sessions globally, clears local auth state, clears TanStack Query cache, broadcasts `signed_out` to sibling tabs, and navigates to `/login` with a neutral success banner.
- `/` (minimal authenticated main view per `INV-10`) and `/settings` (display name editing + read-only username & email + sign-out): guarded by `AuthGuard` → unauthenticated, revoked, or expired visitors render **zero private data** and are redirected immediately to `/login` with `replace: true`.
- **Sign-out cleanup (`FR-016`, `FR-017`, `INV-11`)**: On sign-out, call `POST /api/v1/auth/logout` (best-effort; clear client even if request fails/already expired), wipe `localStorage.removeItem("rtc_refresh_token")`, clear Zustand auth state, call `queryClient.clear()`, broadcast `signed_out` via `BroadcastChannel`, and `navigate("/login", { replace: true })`.
- **Back-button & `bfcache` protection (`AC-3.2`, `FR-017`)**: Listen for `window.pageshow` where `event.persisted === true` and re-check auth state immediately; if unauthenticated, redirect to `/login` with `replace: true` before rendering protected content. Set `Cache-Control: no-store` on all authenticated API responses (`/api/v1/auth/*`, `/api/v1/users/me`).

**Rationale**: Guarantees `INV-6`, `INV-10`, `INV-11`, `AC-3.2`, `FR-017`, `FR-026`, `FR-031`, and `SC-003`. Using `replace: true` plus `pageshow` listener stops browser Back navigation from flashing cached private account data. Keeping `/forgot-password` and `/reset-password` outside `GuestOnlyGuard` directly fulfills the Session 2026-12-22 clarification.

**Alternatives considered**:
- **Redirecting signed-in users away from `/forgot-password` or `/reset-password`**: Explicitly rejected by Session 2026-12-22 clarification.
- **Full page reload (`window.location.href`) on sign-out**: Acceptable secondary fallback, but SPA state wipe + `queryClient.clear()` + `replace: true` + `pageshow` check works reliably and smoothly with instant `BroadcastChannel` tab sync.

---

## R-12: Backend Modular Monolith Layout & `002`/`004` Extension Seams

**Decision**: Bootstrap the greenfield monorepo with `backend/`, `frontend/`, `docker-compose.yml`, and `.github/workflows/ci.yml`. Inside `backend/app/modules/accounts/`, organize cleanly into:
- `domain/`: pure Python entities/value concepts, `validators.py` (`INV-1`–`INV-4`, `RESERVED_USERNAMES`), `errors.py`, and `ports.py` (`EmailSender` protocol).
- `application/`: use cases (`register`, `login`, `refresh`, `logout`, `request_password_recovery`, `validate_password_recovery`, `confirm_password_recovery`, `get_current_user`, `update_display_name`).
- `infrastructure/`: SQLAlchemy ORM models (`users`, `device_sessions`, `password_reset_tokens`), async repository helpers, `security.py` (Argon2id + `PyJWT` + SHA-256 token helpers), `brevo_email.py`, `email_templates.py`, and `fake_email.py` (test-only module guard).
- `api/`: FastAPI router (`/api/v1/auth/*`, `/api/v1/users/me`), Pydantic v2 request/response schemas, FastAPI dependencies (`get_current_user`, `get_current_session`).

Shared cross-cutting helpers live in `backend/app/core/` (`config.py`, `database.py`, `logging.py`, `rate_limit.py`, `errors.py`). Placeholder domain packages (`blocking`, `conversations`, `messaging`, `realtime`) are NOT created speculatively—only `accounts` exists in `001`, keeping the codebase free of empty stubs. Reserve the route path `POST /api/v1/auth/ws-ticket` in documentation only (do NOT implement in `001`); `get_current_user` / `get_current_session` dependencies will be reused directly by `004-realtime-sidebar-and-navigation`.

**Rationale**: Satisfies Constitution Principle V (modular monolith, no speculative overengineering) and Principle IV (typed REST OpenAPI `/api/v1/...`), while keeping clean seams for `002-responsive-app-shell` and `004-realtime-sidebar-and-navigation`.

**Alternatives considered**:
- **Flat MVC layout (`models/`, `services/`, `routes/`)**: Rejected because Constitution Principle V specifies domain modules (`accounts`, `blocking`, `conversations`, `messaging`, `realtime`) to prevent circular dependencies as Sprints 2–9 land.
- **Scaffolding empty folders for future modules now**: Rejected to avoid unused placeholder code (`programming-rules.md` §6).

---

## R-13: Frontend Architecture, Styling & Testing Gates

**Decision**: Bootstrap `frontend/` with React 19, TypeScript (`strict: true`, `noUncheckedIndexedAccess: true`), Vite, Tailwind CSS v4 (`@tailwindcss/vite`), shadcn/ui-style accessible primitives built on Radix UI (`@radix-ui/react-label`, `@radix-ui/react-slot`, class-variance-authority, `clsx`, `tailwind-merge`, `lucide-react` — NO portfolio `.agents/skills/shadcn/SKILL.md` rules!), TanStack Query v5, Zustand v5, and `react-router-dom` v7.

Quality & CI gates (`.github/workflows/ci.yml`):
- **Backend**: `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy --strict app tests`, `uv run pytest` (unit + integration against GitHub Actions `postgres:17-alpine` service container).
- **Frontend**: `npm run lint` (ESLint), `npm run typecheck` (`tsc --noEmit`), `npm run test` (Vitest + React Testing Library), `npm run test:e2e` (Playwright E2E against live backend + PostgreSQL + test email stub inspection hook — strictly gated behind `APP_ENV=test`!).
- **E2E Password Recovery Token Seam**: In `APP_ENV=test` **only**, expose zero public unauthenticated HTTP endpoint for tokens; instead, have Playwright tests drive the real backend with a lightweight test runner helper or dedicated `APP_ENV=test`-only email capture file/endpoint disabled and unregistered outside `APP_ENV=test`. **Preferred clean approach**: when `APP_ENV=test` and `EMAIL_PROVIDER=stub`, write captured emails to a JSONL file configured via `TEST_EMAIL_OUTBOX_PATH` (or query an internal `APP_ENV=test`-only router mounted conditionally only if `settings.app_env == "test"` AND `settings.email_provider == "stub"`, returning 404 in staging/prod). That lets Playwright test the real end-to-end `US-05` recovery link journey against real PostgreSQL with zero risk in non-test environments!

**Rationale**: Fulfills Constitution Principle VIII (mandatory CI gates including real PostgreSQL and Playwright E2E) and Principle II (WCAG 2.2 AA, English UI, modern React 19 + Tailwind CSS v4 + shadcn/ui/Radix stack). Note: `.agents/skills/shadcn/SKILL.md` is explicitly excluded by Constitution Principle II & Governance.

**Alternatives considered**:
- **Skipping Playwright E2E for `US-05` recovery link flow**: Rejected because `US-05` (5 SP) is a critical multi-step journey requiring real end-to-end verification of `SC-004`.
- **Hardcoding mock APIs in Playwright**: Rejected because E2E must verify real backend + real PostgreSQL constraints and session revocation.
- **Using `.env` credentials for Brevo inside CI**: Rejected because Constitution Principle VI explicitly restricts automated tests (`pytest` / CI E2E) to the fake email stub and prohibits committing secrets.

---

## R-14: Static Hosting & Visual Palette Baseline (Minimal Brand Alignment)

**Decision**: Deploy `frontend/` as a **Render Static Site** (`npm run build` → `dist/`) with SPA fallback rewrite rule `/* -> /index.html` and security headers (`X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, strict `Content-Security-Policy` permitting `connect-src` solely to `VITE_API_BASE_URL`). Enforce WCAG 2.2 AA contrast ratios (`>= 4.5:1` for body text, `>= 3:1` for large text and UI controls), minimum 44×44 px touch targets on primary interactive controls, visible focus rings, `aria-invalid` + `aria-describedby` linked inline errors, and `role="alert"` / `aria-live="polite"` status announcements. Use a clean, calm light/dark-ready semantic Tailwind CSS v4 theme token palette (neutral high-contrast palette suitable for WhatsApp-inspired messaging) so `002-responsive-app-shell` extends it seamlessly without rewrite.

**Rationale**: Satisfies `FR-032`, `SC-010`, Constitution Principle II (WCAG 2.2 AA), Principle IV (Render Static Site, zero frontend RAM), and Principle VI (`Referrer-Policy: no-referrer` further protects password reset links).

**Alternatives considered**:
- **SSR / Next.js frontend**: Rejected because Constitution Principle IV mandates React 19 + Vite deployed as a Render Static Site (zero server RAM / cold starts).
