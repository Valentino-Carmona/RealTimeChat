# Contract: REST API (`001-accounts-and-sessions`)

**Date**: 2026-12-22  
**Base path**: `/api/v1` (plus `/health` at root)  
**Format**: JSON (`application/json; charset=utf-8`)  
**OpenAPI docs**: FastAPI auto-generated OpenAPI 3.1 schema at `/openapi.json` (interactive Swagger UI at `/docs` disabled in `APP_ENV=production` or optional; enabled in dev)  
**Backward compatibility**: First API contract in the repository (greenfield). Establishes the canonical error envelope, auth header format, and user profile DTO consumed by specs `002`–`012`.

---

## Cross-Cutting Headers & Conventions

### Security & Caching Headers

- All `/api/v1/auth/*` and `/api/v1/users/me` responses MUST include:
  - `Cache-Control: no-store`
  - `Pragma: no-cache`
- All API responses include:
  - `X-Content-Type-Options: nosniff`
- `CORS`: explicit allowlist via `CORS_ALLOWED_ORIGINS` (e.g., `http://localhost:5173` in dev, Render Static Site origin in prod). `allow_credentials=False` (cookie-free dual-token architecture per Constitution Principle VI). Allowed headers: `Authorization`, `Content-Type`. Exposed headers: `Retry-After`.

### Authentication Header

Protected endpoints require:
```http
Authorization: Bearer <access_jwt>
```
Where `<access_jwt>` is an HS256-signed JWT (15-minute TTL) containing `{ "sub": "<user_uuid>", "sid": "<session_uuid>", "iat": <unix>, "exp": <unix>, "typ": "access" }`.
The server verifies **both** the JWT signature/expiration **and** that `device_sessions(id=sid, user_id=sub)` is currently `active` (`revoked_at IS NULL AND now_utc < expires_at`). This ensures logout (`US-03`) and password reset (`US-05`) revoke access immediately—even before the 15-minute Access JWT TTL elapses!

### Standard Error Envelope

Every `4xx` / `5xx` domain error response uses this uniform schema:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Please correct the highlighted fields.",
    "field_errors": {
      "username": ["This username is reserved and cannot be used."]
    }
  }
}
```

- `code` (string, machine-readable snake_case identifier)
- `message` (string, user-facing English message complying with `INV-5` anti-enumeration neutrality)
- `field_errors` (object mapping field name → array of specific English error strings; empty object `{}` when not field-specific)
- Passwords, refresh tokens, JWTs, and recovery tokens MUST NEVER appear in any error body or log (`FR-033`).

### Shared DTOs

**`UserProfile`**:
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "display_name": "Alex Rivera",
  "username": "Alex_Rivera",
  "email": "Alex@Example.com",
  "created_at": "2026-12-22T18:30:00Z",
  "updated_at": "2026-12-22T18:30:00Z"
}
```

**`AuthSessionResponse`**:
```json
{
  "access_token": "<short-lived-jwt>",
  "refresh_token": "<opaque-256-bit-token>",
  "token_type": "bearer",
  "expires_in": 900,
  "user": { /* UserProfile */ }
}
```

---

## Rate Limiting Summary (`INV-9`, `A-008`, `R-07`)

Throttled responses return HTTP `429 Too Many Requests`, header `Retry-After: <seconds>`, and the exact neutral payload:

```json
{
  "error": {
    "code": "rate_limited",
    "message": "Too many attempts. Please wait a moment and try again.",
    "field_errors": {}
  }
}
```

| Endpoint | Key | Limit |
| --- | --- | --- |
| `POST /api/v1/auth/register` | IP | 5 / 15 min |
| `POST /api/v1/auth/login` | IP | 15 / 5 min |
| `POST /api/v1/auth/login` | IP + `lower(identifier)` | 5 failed / 15 min |
| `POST /api/v1/auth/password-recovery/request` | IP | 5 / 15 min |
| `POST /api/v1/auth/password-recovery/request` | `lower(email)` (well-formed) | 3 / 15 min |
| `POST /api/v1/auth/password-recovery/validate` | IP | 20 / 15 min |
| `POST /api/v1/auth/password-recovery/confirm` | IP | 10 / 15 min |
| `POST /api/v1/auth/refresh` | IP | 30 / 5 min |

---

## Endpoints

### 1. Health Check — `GET /health`

- **Auth**: Public (no auth header, no rate limit).
- **Purpose**: Render Free Tier liveness/readiness probe. Executes `SELECT 1` against PostgreSQL.
- **Response `200 OK`**:
  ```json
  { "status": "ok" }
  ```
- **Response `503 Service Unavailable`** (DB unreachable):
  ```json
  { "status": "unavailable" }
  ```

---

### 2. Register Account — `POST /api/v1/auth/register`

*Covers: `US-01` (`AC-1.1`–`AC-1.4`), `FR-001`–`FR-010`, `FR-030`, `INV-1`–`INV-4`, `INV-8`, `INV-9`.*

- **Auth**: Public.
- **Request Body**:
  ```json
  {
    "display_name": "Alex Rivera",
    "username": "Alex_Rivera",
    "email": "Alex@Example.com",
    "password": "Strong!Password1"
  }
  ```
- **Validation Rules** (all failing fields returned together in one `422` response):
  - `display_name`: outer trim only (`INV-1`), 1–50 code points, allowed Unicode + emojis, no line breaks / control / disallowed invisible chars.
  - `username`: no whitespace anywhere (`INV-2`), `^[A-Za-z0-9_-]{3,30}$`, not in `RESERVED_USERNAMES` case-insensitively.
  - `email`: outer trim, no internal whitespace, valid email syntax (`INV-3`), max 254 chars.
  - `password`: never trimmed (`INV-4`), 8–128 code points, uppercase ASCII, lowercase ASCII, digit ASCII, visible non-whitespace symbol.
- **Side Effects**:
  - Inserts `users` row (preserving `username` and `email` casing, storing `*_normalized` lowercase).
  - Inserts initial `device_sessions` row (`expires_at = now_utc + 30 days`).
  - Schedules **only** `welcome` transactional email via `BackgroundTasks` (never `sign_in_alert`, per Clarification 2026-12-22). Failure/latency does not affect response.
- **Response `201 Created`**: `AuthSessionResponse`.
- **Error Responses**:
  - `422 Unprocessable Entity` (`validation_error`): field-specific messages in `field_errors` (`display_name`, `username`, `email`, `password`), including reserved username (`"This username is reserved and cannot be used."`).
  - `409 Conflict` (`username_taken`, `email_taken`, or `account_conflict`):
    - Username duplicate: `code = "username_taken"`, `field_errors.username = ["This username is already taken."]`
    - Email duplicate: `code = "email_taken"`, `field_errors.email = ["This email address is already registered."]`
    - Dual collision (when both username and email collide sequentially against DB checks before insert): `code = "account_conflict"` with both `field_errors.username` and `field_errors.email` populated. Under concurrent race caught via `IntegrityError`, return the colliding constraint's single-field error code and message.
  - `429 Too Many Requests` (`rate_limited`): neutral message + `Retry-After`.

---

### 3. Sign In — `POST /api/v1/auth/login`

*Covers: `US-02` (`AC-2.1`–`AC-2.3`), `FR-011`–`FR-015`, `FR-030`, `INV-2`–`INV-6`, `INV-8`, `INV-9`.*

- **Auth**: Public.
- **Request Body**:
  ```json
  {
    "identifier": "Alex_Rivera",
    "password": "Strong!Password1"
  }
  ```
  - `identifier`: username **or** email address; outer whitespace trimmed; matched case-insensitively against `username_normalized` or `email_normalized`.
  - `password`: never trimmed.
- **Side Effects (on success)**:
  - Resets `IP + lower(identifier)` failed-attempt counter.
  - Inserts new `device_sessions` row (`expires_at = now_utc + 30 days`).
  - Schedules non-blocking `sign_in_alert` email via `BackgroundTasks`.
- **Side Effects (on invalid credentials)**:
  - Increments `IP + lower(identifier)` failed-attempt counter (only on invalid credentials; `422` blank-field responses do NOT increment this counter).
  - If identifier was unknown, still runs dummy Argon2id verify to prevent timing side-channel (`INV-5`).
- **Response `200 OK`**: `AuthSessionResponse`.
- **Error Responses**:
  - `422 Unprocessable Entity` (`validation_error`): blank `identifier` (after outer trim) or empty `password` (`len(password) == 0`, never trimmed per `INV-4` — a whitespace-only password such as `"   "` is NOT treated as blank and proceeds to credential verification returning `401 invalid_credentials` while incrementing the failure counter). Message prompts user to complete both fields.
  - `401 Unauthorized` (`invalid_credentials`): **exact identical** message for unknown identifier and wrong password: `"Invalid username, email, or password."` (`INV-5`).
  - `429 Too Many Requests` (`rate_limited`): neutral message + `Retry-After`.

---

### 4. Refresh Session (Rotate Tokens) — `POST /api/v1/auth/refresh`

*Covers: `US-02` (`AC-2.1`), `US-03` (`AC-3.2`), `FR-012`, `FR-017`, `INV-6`.*

- **Auth**: Public (authenticates via opaque `refresh_token` in JSON body; no cookie).
- **Request Body**:
  ```json
  {
    "refresh_token": "<opaque-256-bit-token>"
  }
  ```
- **Side Effects**:
  - Locks `device_sessions` row (`SELECT ... FOR UPDATE`).
  - If matched on `refresh_token_hash` and `status == active`: rotates to a brand-new `refresh_token`, moves previous hash to `previous_refresh_token_hash`, sets `last_rotated_at = now_utc`, `last_activity_at = now_utc`, `expires_at = now_utc + 30 days`, issues new 15-minute Access JWT.
  - If matched on `previous_refresh_token_hash` and `status == active` and `now_utc - last_rotated_at <= 15s`: does NOT revoke; returns `409 Conflict` (`refresh_in_progress`).
  - If matched on `previous_refresh_token_hash` outside 15s: sets `revoked_at = now_utc`, `revocation_reason = 'token_reuse'`, returns `401 Unauthorized`.
- **Response `200 OK`**: `AuthSessionResponse`.
- **Error Responses**:
  - `401 Unauthorized` (`session_invalid`): returned identically for unknown, revoked, or expired refresh tokens (`"Your session has ended. Please sign in again."`).
  - `409 Conflict` (`refresh_in_progress`): `"Session refresh already in progress. Please retry."`
  - `422 Unprocessable Entity` (`validation_error`): missing/blank `refresh_token`.
  - `429 Too Many Requests` (`rate_limited`): neutral message + `Retry-After`.

---

### 5. Sign Out (Current Device Only) — `POST /api/v1/auth/logout`

*Covers: `US-03` (`AC-3.1`–`AC-3.3`), `FR-016`–`FR-018`, `INV-6`.*

- **Auth**: Accepts `Authorization: Bearer <access_jwt>` (preferred) and/or optional `{ "refresh_token": "<token>" }` body so sign-out still terminates the PostgreSQL session cleanly even if the 15-minute Access JWT just expired!
- **Request Body** (optional):
  ```json
  {
    "refresh_token": "<opaque-256-bit-token>"
  }
  ```
- **Precedence & Safety Rules**:
  - If a valid active Bearer JWT is present, revoke its `sid` (if a `refresh_token` body is also present and points to a different session, ignore the body token and revoke **only** the Bearer JWT's `sid` so a stale body can never cross-revoke another device's session).
  - If the Bearer JWT is missing, expired, or invalid, never fail with `401`; fall back to revoking the session matching `refresh_token`.
  - If neither credential resolves to a session (or the matched session is already revoked/expired), return `204 No Content` idempotently.
- **Side Effects**:
  - Sets `revoked_at = now_utc`, `revocation_reason = 'logout'` strictly on the single resolved `device_sessions` row. Other devices remain `active`.
- **Response `204 No Content`** (always succeeds cleanly when token is valid or already revoked/expired so client sign-out never deadlocks).

---

### 6. Request Password Recovery — `POST /api/v1/auth/password-recovery/request`

*Covers: `US-05` (`AC-5.1`, `AC-5.4`), `FR-023`–`FR-025`, `FR-030`, `INV-3`, `INV-5`, `INV-7`, `A-007`.*

- **Auth**: Public (also accessible while signed in — Clarification 2026-12-22).
- **Request Body**:
  ```json
  {
    "email": "Alex@Example.com"
  }
  ```
- **Validation**:
  - Outer trim, reject empty or malformed syntax (`422 validation_error` with field error on `email`).
- **Side Effects**:
  - Applies rate limits identically to both registered and unregistered well-formed emails (`R-07`).
  - Inside transaction: locks user row if `email_normalized` exists, marks prior open `password_reset_tokens` as `superseded_at = now_utc`, inserts new 30-minute token (`expires_at = now_utc + 30 min`).
  - Schedules `password_recovery` email via `BackgroundTasks` (never inline, eliminating timing leak and isolating operational email failures).
- **Response `202 Accepted`** (exact identical payload for registered, unregistered, or operationally failing email delivery):
  ```json
  {
    "message": "If an account exists for that email address, we have sent a password recovery link. Please check your inbox."
  }
  ```
- **Error Responses**:
  - `422 Unprocessable Entity` (`validation_error`): empty or syntactically malformed email (`field_errors.email`).
  - `429 Too Many Requests` (`rate_limited`): neutral message + `Retry-After`.

---

### 7. Validate Password Recovery Link — `POST /api/v1/auth/password-recovery/validate`

*Covers: `US-05` (`AC-5.2`, `AC-5.5`), `FR-026`, `FR-029`, `FR-033`, `INV-5`, `INV-7`, `A-006`.*

- **Auth**: Public (also accessible while signed in — Clarification 2026-12-22).
- **Why `POST` instead of `GET`**: Keeps the secret recovery token out of HTTP access logs, proxy logs, and `Referer` headers (`FR-033`, `R-06`).
- **Request Body**:
  ```json
  {
    "token": "<raw-recovery-token-from-email>"
  }
  ```
- **Side Effects**: Strictly **read-only**. Never consumes or modifies the token (`A-006`).
- **Response `200 OK`** (only when derived status is `active`):
  ```json
  {
    "valid": true
  }
  ```
- **Error Responses**:
  - `400 Bad Request` (`invalid_or_expired_token`): **identical** neutral rejection for malformed, unknown, expired (`>= 30 min`), already-used, or superseded tokens:
    `"This password recovery link is invalid or has expired. Please request a new link."`
  - `422 Unprocessable Entity` (`validation_error`): missing/blank token field.
  - `429 Too Many Requests` (`rate_limited`): neutral message + `Retry-After`.

---

### 8. Confirm Password Reset — `POST /api/v1/auth/password-recovery/confirm`

*Covers: `US-05` (`AC-5.2`, `AC-5.3`, `AC-5.5`), `FR-027`–`FR-029`, `INV-4`–`INV-8`, `A-004`, `A-006`.*

- **Auth**: Public (also accessible while signed in — Clarification 2026-12-22).
- **Request Body**:
  ```json
  {
    "token": "<raw-recovery-token-from-email>",
    "new_password": "New!Password2",
    "confirm_password": "New!Password2"
  }
  ```
- **Validation Order** (so invalid passwords never consume the token per `AC-5.3`, `A-006`):
  1. Check `new_password` against `INV-4` (untrimmed, 8–128 code points, 4 classes).
  2. Check `confirm_password == new_password` verbatim.
  3. If either fails → return `422 validation_error` without modifying `password_reset_tokens`.
- **Side Effects (on valid password + confirmation)**:
  - Atomic conditional `UPDATE password_reset_tokens SET used_at = now_utc WHERE token_hash = :hash AND used_at IS NULL AND superseded_at IS NULL AND expires_at > now_utc RETURNING user_id`.
  - Updates `users.password_hash` (current-password reuse allowed without disclosure per Clarification 2026-12-22).
  - Revokes **all** active `device_sessions` for `user_id` (`revocation_reason = 'password_reset'`).
  - Schedules non-blocking `password_changed` email via `BackgroundTasks`.
- **Response `200 OK`** (does **not** auto-login per `A-004`):
  ```json
  {
    "message": "Your password has been updated. Please sign in with your new password."
  }
  ```
- **Error Responses**:
  - `422 Unprocessable Entity` (`validation_error`): failing password rules in `field_errors.new_password` and/or mismatch in `field_errors.confirm_password`. Recovery link stays usable.
  - `400 Bad Request` (`invalid_or_expired_token`): `"This password recovery link is invalid or has expired. Please request a new link."` (also returned to losing race participant on concurrent submission).
  - `429 Too Many Requests` (`rate_limited`): neutral message + `Retry-After`.

---

### 9. Get Current User Profile — `GET /api/v1/users/me`

*Covers: `US-03` (`AC-3.2`), `US-04` (`AC-4.1`), `FR-017`, `FR-019`, `INV-10`, `INV-11`.*

- **Auth**: Protected (`Authorization: Bearer <access_jwt>` + active DB session check).
- **Response `200 OK`**: `UserProfile` (includes `display_name`, read-only `username` preserving original casing, read-only `email` preserving original casing).
- **Error Responses**:
  - `401 Unauthorized` (`session_invalid`): missing, expired, malformed, or revoked token/session.

---

### 10. Update Display Name — `PATCH /api/v1/users/me`

*Covers: `US-04` (`AC-4.1`–`AC-4.3`), `FR-019`–`FR-022`, `INV-1`–`INV-3`.*

- **Auth**: Protected (`Authorization: Bearer <access_jwt>` + active DB session check).
- **Request Body**:
  ```json
  {
    "display_name": "  Alex Rivera  "
  }
  ```
  - Note: Pydantic model uses `extra="forbid"` so attempts to submit `username`, `email`, or unexpected fields fail cleanly with `422` (`INV-2`, `INV-3`).
- **Validation**:
  - Outer trim only (`"  Alex Rivera  "` → `"Alex Rivera"`), internal spaces preserved, 1–50 Unicode code points, allowed Unicode + emojis, no line breaks / control / disallowed invisible chars.
  - No-op save (trimmed value equals stored value) succeeds cleanly with `200 OK`.
- **Side Effects**:
  - Persists trimmed `display_name` and updates `updated_at = now_utc`. Leaves `username` and `email` untouched.
- **Response `200 OK`**: updated `UserProfile`.
- **Error Responses**:
  - `422 Unprocessable Entity` (`validation_error`): `field_errors.display_name` explains the violated rule (e.g., length 1–50 or prohibited characters). Previous valid `display_name` stays unchanged.
  - `401 Unauthorized` (`session_invalid`): missing, expired, or revoked session.

---

## Reserved Future Auth Seam (NOT Implemented in `001`)

- **`POST /api/v1/auth/ws-ticket`**: Reserved for Sprint 3 (`004-realtime-sidebar-and-navigation`) per Constitution Principle VI. `get_current_user` and `get_current_session` FastAPI dependencies created in `backend/app/modules/accounts/api/dependencies.py` are designed to be imported directly by `004` with zero refactor.

## Test-Only Internal Hook (Strictly Mounted ONLY when `APP_ENV == "test"` AND `EMAIL_PROVIDER == "stub"`)

- **`GET /api/v1/__test__/outbox`**: Returns captured `FakeEmailSender` emails as JSON (plus `DELETE /api/v1/__test__/outbox` to clear between tests) so Playwright E2E can extract real generated recovery links for `US-05` without touching Brevo or exposing secrets in any non-test environment. Never registered in `development`, `staging`, or `production` routers.
