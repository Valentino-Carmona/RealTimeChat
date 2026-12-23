# Data Model: Accounts and Sessions (`001-accounts-and-sessions`)

**Date**: 2026-12-22  
**Feature**: `001-accounts-and-sessions`  
**Database**: PostgreSQL 17 (local Docker / CI) & Neon PostgreSQL Free Tier (production, PgBouncer transaction pooling)  
**ORM / Migrations**: SQLAlchemy 2.0 async (`asyncpg`) + Alembic  
**Time standard**: All timestamps are `TIMESTAMPTZ` stored and evaluated authoritatively in UTC (`A-011`).

---

## Entity Overview

```mermaid
erDiagram
    USERS ||--o{ DEVICE_SESSIONS : owns
    USERS ||--o{ PASSWORD_RESET_TOKENS : requests

    USERS {
        uuid id PK
        varchar_50 display_name
        varchar_30 username
        varchar_30 username_normalized UK
        varchar_254 email
        varchar_254 email_normalized UK
        text password_hash
        timestamptz created_at
        timestamptz updated_at
    }

    DEVICE_SESSIONS {
        uuid id PK
        uuid user_id FK
        char_64 refresh_token_hash UK
        char_64 previous_refresh_token_hash
        timestamptz last_rotated_at
        timestamptz created_at
        timestamptz last_activity_at
        timestamptz expires_at
        timestamptz revoked_at
        varchar_32 revocation_reason
    }

    PASSWORD_RESET_TOKENS {
        uuid id PK
        uuid user_id FK
        char_64 token_hash UK
        timestamptz issued_at
        timestamptz expires_at
        timestamptz used_at
        timestamptz superseded_at
    }
```

> **Note on `Transactional Email Notification` (from `spec.md` §`Key Entities`)**: Modeled as an ephemeral domain value object (`EmailMessage` dataclass passed to the `EmailSender` port — see [contracts/email-templates.md](contracts/email-templates.md)). It is intentionally **not** persisted in PostgreSQL to avoid storing sensitive recovery metadata and to conserve Neon Free Tier storage.

---

## 1. `users` (User Account)

Represents a permanent personal account in RealTimeChat. Single source of truth for visible identity (`display_name`) consumed by this spec and downstream specs (`002`–`009`).

### Fields

| Column | PostgreSQL Type | Nullable | Default | Constraints / Notes |
| --- | --- | --- | --- | --- |
| `id` | `UUID` | NO | `gen_random_uuid()` | Primary key; immutable internal identifier (`sub` claim in Access JWT) |
| `display_name` | `VARCHAR(50)` | NO | — | Trimmed Unicode string, 1–50 code points; mutable (`US-04`, `INV-1`). Note: PostgreSQL `VARCHAR(50)` counts Unicode characters (code points), matching `INV-1` |
| `username` | `VARCHAR(30)` | NO | — | Original letter casing preserved for display; immutable (`INV-2`) |
| `username_normalized` | `VARCHAR(30)` | NO | — | Lowercased `username` (`lower(username)`); unique index key for case-insensitive uniqueness and login lookup (`INV-2`) |
| `email` | `VARCHAR(254)` | NO | — | Trimmed email preserving original registration letter casing for display in settings (`INV-3`, Clarification 2026-12-22); immutable in `001` |
| `email_normalized` | `VARCHAR(254)` | NO | — | Lowercased `email` (`lower(email)`); unique index key for case-insensitive uniqueness, login lookup, and recovery lookup (`INV-3`) |
| `password_hash` | `TEXT` | NO | — | Argon2id encoded hash string (`pwdlib[argon2]`, `time_cost=2`, `memory_cost=19456`, `parallelism=1`). Never returned in API responses or logs (`FR-010`, `FR-033`) |
| `created_at` | `TIMESTAMPTZ` | NO | `now()` | Account creation time in UTC |
| `updated_at` | `TIMESTAMPTZ` | NO | `now()` | Last mutation time in UTC (updated on display name change or password reset) |

### Relationships

- **1-to-many** with `device_sessions` (`ON DELETE CASCADE` on `user_id` for schema integrity; self-service account deletion is out of scope in `001`).
- **1-to-many** with `password_reset_tokens` (`ON DELETE CASCADE` on `user_id`). At most one row may be active (unused and non-superseded) at any instant.

### Database Constraints & Indexes

- `PRIMARY KEY (id)`
- `UNIQUE CONSTRAINT uq_users_username_normalized (username_normalized)` — guarantees concurrent duplicate registration safety (`AC-1.2`, `FR-004`, `SC-001`)
- `UNIQUE CONSTRAINT uq_users_email_normalized (email_normalized)` — guarantees concurrent duplicate registration safety (`AC-1.3`, `FR-006`, `SC-001`)
- `CHECK CONSTRAINT ck_users_display_name_len CHECK (char_length(display_name) BETWEEN 1 AND 50)`
- `CHECK CONSTRAINT ck_users_username_format CHECK (username ~ '^[A-Za-z0-9_-]{3,30}$')`
- `CHECK CONSTRAINT ck_users_username_normalized_lower CHECK (username_normalized = lower(username))`
- `CHECK CONSTRAINT ck_users_email_normalized_lower CHECK (email_normalized = lower(email))`
- `CHECK CONSTRAINT ck_users_email_len CHECK (char_length(email) BETWEEN 3 AND 254)`

### Validation Rules (Enforced at Application Boundary before Persistence)

1. **`display_name` (`INV-1`, `FR-002`, `FR-020`, `FR-021`)**:
   - Trim leading and trailing whitespace only (`strip()`); preserve consecutive internal spaces verbatim.
   - `1 <= code_point_count(trimmed) <= 50`.
   - Allow Unicode letters, numbers, punctuation, spaces, and standard keyboard emojis (including `U+200D` ZWJ and `U+FE0F` VS16 within emoji sequences).
   - Reject line breaks (`\r`, `\n`, `\v`, `\f`, `\u0085`, `\u2028`, `\u2029`), Unicode categories `Cc`, `Zl`, `Zp`, and invisible/bidi format characters (`\u00ad`, `\u034f`, `\u180e`, `\u200b`, `\u200c`, `\u200e`, `\u200f`, `\u202a`–`\u202e`, `\u2060`–`\u206f`, `\ufeff`).
   - Reject values composed solely of `U+200D` / `U+FE0F`.
   - No-op update (trimmed input equals persisted `display_name`) succeeds cleanly (`200 OK`) without error.
2. **`username` (`INV-2`, `FR-003`, `FR-004`, `A-014`)**:
   - Never trimmed; any whitespace (leading, trailing, or internal) is rejected.
   - Matches `^[A-Za-z0-9_-]{3,30}$`.
   - `username.lower()` MUST NOT belong to `RESERVED_USERNAMES` (45 case-insensitive words defined in `research.md` `R-08`):
     `admin`, `administrator`, `api`, `app`, `auth`, `billing`, `chat`, `config`, `contact`, `delete`, `edit`, `help`, `home`, `info`, `login`, `logout`, `me`, `mod`, `moderator`, `new`, `null`, `official`, `owner`, `profile`, `realtimechat`, `register`, `reset`, `root`, `search`, `security`, `settings`, `signin`, `signout`, `signup`, `staff`, `static`, `support`, `sys`, `system`, `team`, `undefined`, `user`, `users`, `web`, `ws`.
   - Immutable after creation (`PATCH /api/v1/users/me` does not accept `username`).
3. **`email` (`INV-3`, `FR-005`, `FR-006`, `A-005`)**:
   - Outer whitespace trimmed; internal whitespace rejected.
   - Max length 254 characters.
   - Validated with `email_validator.validate_email(trimmed, check_deliverability=False, test_environment=False)`.
   - Persists `trimmed` (original casing preserved) in `email` and `trimmed.lower()` in `email_normalized`.
   - Immutable in `001` (`PATCH /api/v1/users/me` does not accept `email`).
4. **`password` (`INV-4`, `FR-007`, `FR-027`, `A-001`)**:
   - Never trimmed (leading and trailing whitespace preserved verbatim).
   - `8 <= code_point_count(password) <= 128`.
   - Must contain at least: 1 uppercase ASCII letter (`A-Z`), 1 lowercase ASCII letter (`a-z`), 1 digit ASCII (`0-9`), and 1 visible non-whitespace symbol (character outside `[A-Za-z0-9]`, not whitespace, Unicode category not in `{"Cc", "Cf", "Zl", "Zp", "Zs"}`).
   - Whitespace alone does NOT satisfy the symbol rule.
   - On reset confirmation, `confirmation == password` (exact untrimmed equality).
   - Reusing the current password on reset is permitted without checking or disclosing equality (Clarification 2026-12-22).

### State Transitions

- Permanent entity (`created → updated`). No soft-delete, deactivation, or email-verification states exist in `001`.

### Concurrency Behavior

- Simultaneous duplicate registrations targeting the same `username_normalized` or `email_normalized` rely on PostgreSQL unique constraints (`uq_users_username_normalized`, `uq_users_email_normalized`). Catch `IntegrityError` (`pgcode == "23505"`), identify the violated constraint name, roll back cleanly, and return `409 Conflict` with the exact field-level error (`username_taken` or `email_taken`).

---

## 2. `device_sessions` (Device Session)

Represents one persistent authenticated session bound to a single device or browser profile. Supports independent per-device sign-out, 30-day sliding inactivity expiration, rotating refresh token theft detection, and instant global revocation on password reset (`INV-6`, `A-013`).

### Fields

| Column | PostgreSQL Type | Nullable | Default | Constraints / Notes |
| --- | --- | --- | --- | --- |
| `id` | `UUID` | NO | `gen_random_uuid()` | Primary key (`sid` claim in Access JWT) |
| `user_id` | `UUID` | NO | — | FK → `users.id` (`ON DELETE CASCADE`) |
| `refresh_token_hash` | `CHAR(64)` | NO | — | SHA-256 lowercase hex digest of the current opaque 256-bit refresh token |
| `previous_refresh_token_hash` | `CHAR(64)` | YES | `NULL` | SHA-256 digest of the immediately preceding rotated token (used strictly for the 15-second multi-tab race window) |
| `last_rotated_at` | `TIMESTAMPTZ` | YES | `NULL` | UTC timestamp of the latest refresh token rotation |
| `created_at` | `TIMESTAMPTZ` | NO | `now()` | UTC session creation timestamp |
| `last_activity_at` | `TIMESTAMPTZ` | NO | `now()` | UTC timestamp updated on creation and each refresh rotation |
| `expires_at` | `TIMESTAMPTZ` | NO | — | UTC sliding inactivity deadline (`last_activity_at + interval '30 days'`; exact value computed in Python from `SESSION_INACTIVITY_DAYS`) |
| `revoked_at` | `TIMESTAMPTZ` | YES | `NULL` | UTC timestamp when explicitly revoked |
| `revocation_reason` | `VARCHAR(32)` | YES | `NULL` | One of `'logout'`, `'password_reset'`, `'token_reuse'` when `revoked_at IS NOT NULL` |

### Relationships

- **Many-to-1** with `users` via `user_id`. A single user may hold multiple concurrent active `device_sessions` (one per device/browser profile).

### Database Constraints & Indexes

- `PRIMARY KEY (id)`
- `UNIQUE CONSTRAINT uq_device_sessions_refresh_token_hash (refresh_token_hash)`
- `INDEX idx_device_sessions_previous_refresh_token_hash (previous_refresh_token_hash) WHERE previous_refresh_token_hash IS NOT NULL` — fast lookup for 15-second race detection during rotation
- `INDEX idx_device_sessions_user_active (user_id) WHERE revoked_at IS NULL` — fast bulk revocation on password reset (`UPDATE device_sessions SET revoked_at = :now, revocation_reason = 'password_reset' WHERE user_id = :uid AND revoked_at IS NULL`)
- `CHECK CONSTRAINT ck_device_sessions_revocation_reason CHECK (revocation_reason IS NULL OR revocation_reason IN ('logout', 'password_reset', 'token_reuse'))`
- `CHECK CONSTRAINT ck_device_sessions_revoked_consistency CHECK ((revoked_at IS NULL) = (revocation_reason IS NULL))`

### Derived Lifecycle Status (Evaluated Authoritatively in UTC)

No `status` column is stored; it is derived deterministically at evaluation time `now_utc`:

```text
if revoked_at is not None       -> "revoked"
elif now_utc >= expires_at      -> "expired"
else                            -> "active"
```

### State Transitions

```mermaid
stateDiagram-v2
    [*] --> active : Register (US-01) / Login (US-02)
    active --> active : Refresh rotation (extends expires_at = now + 30d)
    active --> revoked : Explicit sign-out (reason='logout', this device only)
    active --> revoked : Password reset (reason='password_reset', ALL user sessions)
    active --> revoked : Refresh reuse outside 15s grace (reason='token_reuse', this device only)
    active --> expired : now_utc >= expires_at (30 days idle)
    revoked --> [*]
    expired --> [*]
```

- **Irreversibility**: Once `revoked` or `expired`, a session can never transition back to `active`. A user must authenticate again via `POST /api/v1/auth/login`.
- **Rotation race window**: Presenting `previous_refresh_token_hash` when `revoked_at IS NULL`, `now_utc < expires_at`, and `now_utc - last_rotated_at <= 15 seconds` returns `409 Conflict` (`refresh_in_progress`) without revoking the session. Outside 15 seconds, it sets `revoked_at = now_utc`, `revocation_reason = 'token_reuse'`, and returns `401 Unauthorized`.

---

## 3. `password_reset_tokens` (Password Recovery Link)

Represents a single-use, 30-minute expiring, superseding password recovery token bound to one user account (`INV-7`, `US-05`).

### Fields

| Column | PostgreSQL Type | Nullable | Default | Constraints / Notes |
| --- | --- | --- | --- | --- |
| `id` | `UUID` | NO | `gen_random_uuid()` | Primary key |
| `user_id` | `UUID` | NO | — | FK → `users.id` (`ON DELETE CASCADE`) |
| `token_hash` | `CHAR(64)` | NO | — | SHA-256 lowercase hex digest of the opaque 256-bit recovery token sent in the email URL |
| `issued_at` | `TIMESTAMPTZ` | NO | `now()` | UTC issuance timestamp (`t_issued`) |
| `expires_at` | `TIMESTAMPTZ` | NO | — | UTC expiration timestamp (`t_expires = t_issued + 30 minutes`) |
| `used_at` | `TIMESTAMPTZ` | YES | `NULL` | UTC timestamp when consumed by a successful password reset |
| `superseded_at` | `TIMESTAMPTZ` | YES | `NULL` | UTC timestamp when invalidated by a newer recovery request for the same user |

### Relationships

- **Many-to-1** with `users` via `user_id`.

### Database Constraints & Indexes

- `PRIMARY KEY (id)`
- `UNIQUE CONSTRAINT uq_password_reset_tokens_token_hash (token_hash)`
- `UNIQUE INDEX uq_password_reset_tokens_active_user (user_id) WHERE used_at IS NULL AND superseded_at IS NULL` — PostgreSQL-enforced guarantee that at most one unused, non-superseded token exists per account (`INV-7`)
- `CHECK CONSTRAINT ck_password_reset_tokens_expiry_after_issue CHECK (expires_at > issued_at)`
- `CHECK CONSTRAINT ck_password_reset_tokens_not_both_used_and_superseded CHECK (NOT (used_at IS NOT NULL AND superseded_at IS NOT NULL))`

### Derived Lifecycle Status (Evaluated Authoritatively in UTC)

```text
if used_at is not None          -> "used"
elif superseded_at is not None  -> "superseded"
elif now_utc >= expires_at      -> "expired"
else                            -> "active"
```

Note: Exact boundary `now_utc == expires_at` is treated as `expired` (`INV-7`: usable iff `t < t_expires`, `AC-5.5`: "30 minutes or more since issuance").

### State Transitions

```mermaid
stateDiagram-v2
    [*] --> active : Recovery requested (prior active -> superseded)
    active --> used : Valid password reset confirmed (atomic UPDATE)
    active --> superseded : Newer recovery request issued for same account
    active --> expired : now_utc >= expires_at (30 min elapsed)
    used --> [*]
    superseded --> [*]
    expired --> [*]
```

### Atomic Operations & Concurrency Guarantees

1. **Issuing a new token (`FR-024`, `INV-7`)** inside one DB transaction:
   - Lock user row: `SELECT id FROM users WHERE email_normalized = :email_norm FOR UPDATE`.
   - If found:
     - Supersede any existing open token: `UPDATE password_reset_tokens SET superseded_at = :now WHERE user_id = :uid AND used_at IS NULL AND superseded_at IS NULL`.
     - Insert new row with `issued_at = :now`, `expires_at = :now + 30 min`, `token_hash = sha256(raw_token)`.
   - Commit transaction, then schedule `password_recovery` email via `BackgroundTasks`.
   - If not found: do nothing in DB; return identical neutral HTTP response (`INV-5`).
2. **Validating a token (`FR-026`, `FR-029`)**:
   - Read-only lookup by `token_hash`. Does **not** modify `used_at` (`A-006`).
   - Returns `{ "valid": true }` only if derived status is `active`; otherwise returns `400 Bad Request` with neutral code `invalid_or_expired_token` (same response for unknown, malformed, expired, used, and superseded tokens per `INV-5`).
3. **Confirming password reset (`FR-028`, `INV-6`, `INV-7`)** inside one DB transaction:
   - Validate password policy (`INV-4`) and confirmation match **before** touching the database (`AC-5.3`, `A-006` — invalid submissions never burn the link).
   - Hash new password with Argon2id (in worker thread before opening write lock).
   - Atomically consume token:
     ```sql
     UPDATE password_reset_tokens
     SET used_at = :now
     WHERE token_hash = :token_hash
       AND used_at IS NULL
       AND superseded_at IS NULL
       AND expires_at > :now
     RETURNING user_id;
     ```
   - If 0 rows returned → roll back and return `400 Bad Request` (`invalid_or_expired_token`).
   - Update user password: `UPDATE users SET password_hash = :new_hash, updated_at = :now WHERE id = :user_id RETURNING email, display_name`.
   - Globally revoke all active sessions for that user: `UPDATE device_sessions SET revoked_at = :now, revocation_reason = 'password_reset' WHERE user_id = :user_id AND revoked_at IS NULL`.
   - Commit transaction, then schedule non-blocking `password_changed` email via `BackgroundTasks` (`INV-8`).

---

## Forward Compatibility with Downstream Specs (`002`–`009`)

- `users.id` (UUID) is the immutable foreign-key target for `blocks`, `conversations`, `conversation_members`, `messages`, and `message_receipts` added by future Alembic migrations.
- `users.display_name` is never duplicated into denormalized message rows; downstream queries join `users.display_name` directly so edits under `US-04` propagate everywhere automatically (`INV-1`, `FR-022`).
- `device_sessions.id` (UUID) serves as the `sid` claim for `POST /api/v1/auth/ws-ticket` when WebSockets arrive in `004-realtime-sidebar-and-navigation`, ensuring signing out or resetting a password immediately invalidates WebSocket sessions bound to revoked devices.
