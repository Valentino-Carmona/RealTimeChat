# Contract: REST API (`003-direct-messages-and-text-core`)

**Date**: 2026-12-26  
**Base path**: `/api/v1`  
**Format**: JSON (`application/json; charset=utf-8`)  
**Backward compatibility**: Additive extension over `001-accounts-and-sessions` (`contracts/rest-api.md`). Zero modifications to existing `/api/v1/auth/*`, `/api/v1/users/me`, `/health`, or `/api/v1/__test__/*` routes, payloads, or status codes.

---

## Cross-Cutting Headers, Auth & Error Envelope

- **Authentication**: All 6 endpoints below require `Authorization: Bearer <access_jwt>` validated by `get_current_user` (checks JWT signature/expiry **and** active `device_sessions` row in PostgreSQL). Unauthenticated, expired, or revoked sessions return `401 Unauthorized` (`code: "session_invalid"`).
- **Security & Caching Headers**: Extend `_NO_STORE_PREFIXES` in `backend/app/main.py` with `"/api/v1/users/search"` and `"/api/v1/conversations"` so all responses carry `Cache-Control: no-store` and `Pragma: no-cache` alongside existing `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Content-Security-Policy`.
- **Error Envelope**: Reuses `001`'s exact schema:
  ```json
  {
    "error": {
      "code": "conversation_unavailable",
      "message": "That conversation is not available.",
      "field_errors": {}
    }
  }
  ```
- **Logging hygiene**: Private message `body` text MUST NEVER be written to structured JSON logs (`Constitution Technical Stack`). Add `"message_body"` to `_SENSITIVE_KEY_PARTS` in `backend/app/core/logging.py`.
- **Strict text-only boundary (`Constitution Principle I`)**: Zero `multipart/form-data`, file-upload, attachment, media, voice, sticker, reaction, or link-preview endpoints exist.

---

## Rate Limiting Summary (`INV-9`, `A-011`, `R-09`)

Uses existing `app.core.rate_limit.InMemoryRateLimiter` (`DELETE /api/v1/__test__/rate-limits` resets all buckets in test mode). Throttled responses return HTTP `429 Too Many Requests`, header `Retry-After: <seconds>`, and the exact neutral `001` payload:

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
| `GET /api/v1/users/search` | `dir_search:user:{user_id}` | 30 / 60 sec |
| `POST /api/v1/conversations/{conversation_id}/messages` | `msg_send:user:{user_id}` | 20 / 10 sec |

---

## Shared DTOs

**`DirectoryUserEntry`**:
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440001",
  "display_name": "Marco Diaz",
  "username": "marco_d"
}
```
*Note: Never exposes `email`, `password_hash`, `created_at`, or `updated_at`. Preserves internal spaces in `display_name` and original casing in `username`.*

**`ConversationSummaryResponse`**:
```json
{
  "id": "7f3a1c20-4b11-4d8a-9c52-1a2b3c4d5e6f",
  "type": "dm",
  "partner": {
    "id": "550e8400-e29b-41d4-a716-446655440001",
    "display_name": "Marco Diaz",
    "username": "marco_d"
  },
  "created_at": "2026-12-26T14:00:00Z",
  "last_message_at": "2026-12-26T14:05:12.345678Z"
}
```

**`MessageItemResponse`**:
```json
{
  "id": "9a8b7c6d-5e4f-3a2b-1c0d-ef9876543210",
  "seq": 42,
  "conversation_id": "7f3a1c20-4b11-4d8a-9c52-1a2b3c4d5e6f",
  "sender_id": "550e8400-e29b-41d4-a716-446655440000",
  "sender_display_name": "Alex Rivera",
  "body": "Hey Marco! Check https://example.com 👋",
  "created_at": "2026-12-26T14:05:12.345678Z"
}
```

---

## Endpoints

### 1. Search Open User Directory — `GET /api/v1/users/search`

*Covers: `US-10` (`AC-1.1`–`AC-1.4`), `FR-001`–`FR-007`, `FR-030`, `FR-032`, `INV-1`, `INV-2`, `INV-7`, `INV-9`.*

- **Module**: `backend/app/modules/accounts/`
- **Auth**: Protected (`Bearer` JWT + active DB session).
- **Rate limit**: `DIRECTORY_SEARCH_USER_RULE` (30 / 60 sec per `user_id`). Note: check rate limit **before** returning empty list for empty queries so scripted bursts are still bounded.
- **Query Parameters**:
  - `q` (`string`, optional, default `""`, max length 100): search input.
- **Behavior**:
  - Outer-trim `q`. If `q` starts with a single `@`, strip that leading `@` and match `username_normalized` only; otherwise match `username_normalized` OR `lower(display_name)`.
  - If `0` searchable characters remain (`""`, `"   "`, `"@"`), return `200 OK` with `{"items": []}` without querying all users.
  - Escape `\`, `%`, `_` strictly as literal characters (`ESCAPE '\'`).
  - Always exclude `current_user.id`.
  - Sort deterministically: `lower(display_name) ASC, username_normalized ASC, id ASC`.
  - Cap at `20` items (`MAX_DIRECTORY_RESULTS = 20`).
- **Response `200 OK`**:
  ```json
  {
    "items": [
      {
        "id": "550e8400-e29b-41d4-a716-446655440001",
        "display_name": "Marco Diaz",
        "username": "marco_d"
      }
    ]
  }
  ```
- **Error Responses**:
  - `401 Unauthorized` (`session_invalid`)
  - `422 Unprocessable Entity` (`validation_error`): `q` exceeds 100 characters
  - `429 Too Many Requests` (`rate_limited`): neutral message + `Retry-After`

---

### 2. List Visible Direct Messages — `GET /api/v1/conversations`

*Covers: `US-11` (`AC-2.1`, `AC-2.2`), `FR-001`, `FR-008`, `FR-009`, `FR-013`, `FR-030`, `INV-1`, `INV-3`, `INV-7`.*

- **Module**: `backend/app/modules/conversations/`
- **Auth**: Protected (`Bearer` JWT + active DB session).
- **Behavior**:
  - Returns all DMs where `(conversation_id, current_user.id)` exists in `conversation_members` **AND** `(opened_at IS NOT NULL OR last_message_at IS NOT NULL)`.
  - Joins live `users.display_name` and `users.username` for the partner so `001` display-name edits reflect everywhere automatically.
  - Deterministic `003` ordering (`A-007`): `lower(partner.display_name) ASC, partner.username_normalized ASC, conversation.id ASC`.
- **Response `200 OK`**:
  ```json
  {
    "items": [
      { /* ConversationSummaryResponse */ }
    ]
  }
  ```
- **Error Responses**:
  - `401 Unauthorized` (`session_invalid`)

---

### 3. Start or Reopen a Direct Message — `POST /api/v1/conversations/dm`

*Covers: `US-11` (`AC-2.1`–`AC-2.3`), `FR-001`, `FR-008`–`FR-012`, `INV-1`, `INV-3`.*

- **Module**: `backend/app/modules/conversations/`
- **Auth**: Protected (`Bearer` JWT + active DB session).
- **Request Body** (`extra="forbid"`, `recipient_id: str` parsed explicitly via `UUID(...)` inside the handler/service so malformed strings return `404` rather than FastAPI's `422`):
  ```json
  {
    "recipient_id": "550e8400-e29b-41d4-a716-446655440001"
  }
  ```
- **Validation & Side Effects**:
  - If `recipient_id` is not a valid UUID → `404 conversation_unavailable` (`"That conversation is not available."`).
  - If `recipient_id == current_user.id` → `400 self_chat_not_allowed` (`"You cannot start a direct message with yourself."`). Zero DB insert.
  - Look up target user via `accounts` read helper; if missing → `404 conversation_unavailable` (`"That conversation is not available."`). Zero DB insert.
  - Compute canonical pair `(low_id, high_id)` and run race-safe `INSERT ... ON CONFLICT (dm_user_low_id, dm_user_high_id) DO NOTHING` + `SELECT` + `conversation_members` upsert setting caller's `opened_at = COALESCE(opened_at, now_utc)` (leaving partner's `opened_at = NULL` on initial insert).
- **Response**:
  - `201 Created` when a brand-new DM conversation row was inserted (`created: true`).
  - `200 OK` when an existing DM conversation was reopened (`created: false`).
  ```json
  {
    "conversation": { /* ConversationSummaryResponse */ },
    "created": true
  }
  ```
- **Error Responses**:
  - `400 Bad Request` (`self_chat_not_allowed`): `"You cannot start a direct message with yourself."`
  - `401 Unauthorized` (`session_invalid`)
  - `404 Not Found` (`conversation_unavailable`): `"That conversation is not available."`
  - `422 Unprocessable Entity` (`validation_error`): missing `recipient_id` or extra forbidden field

---

### 4. Get Conversation Details — `GET /api/v1/conversations/{conversation_id}`

*Covers: `US-11` (`AC-2.2`), `FR-001`, `FR-012`, `FR-030`, `INV-1`, `INV-3`.*

- **Module**: `backend/app/modules/conversations/`
- **Auth**: Protected (`Bearer` JWT + active DB session).
- **Path Parameter**: `conversation_id` (`str`, parsed explicitly to `UUID`; malformed strings map to `404 conversation_unavailable` to avoid leaking syntax differences).
- **Behavior**:
  - Read-only (does **not** mutate `opened_at`).
  - Verifies `(conversation_id, current_user.id)` exists in `conversation_members`; otherwise returns `404 conversation_unavailable`.
- **Response `200 OK`**: `ConversationSummaryResponse`.
- **Error Responses**:
  - `401 Unauthorized` (`session_invalid`)
  - `404 Not Found` (`conversation_unavailable`): `"That conversation is not available."` (uniform for malformed, non-existent, and non-participant IDs)

---

### 5. List Conversation Messages (Newest Page First) — `GET /api/v1/conversations/{conversation_id}/messages`

*Covers: `US-28`, `US-29` (`AC-4.1`–`AC-4.3`), `FR-001`, `FR-012`, `FR-021`, `FR-025`, `INV-1`, `INV-5`, `INV-7`.*

- **Module**: `backend/app/modules/messaging/`
- **Auth**: Protected (`Bearer` JWT + active DB session).
- **Path Parameter**: `conversation_id` (`str`, parsed explicitly to `UUID`; malformed strings map to `404 conversation_unavailable`).
- **Query Parameters**:
  - `limit` (`int`, optional, default `50`, min `1`, max `100`): page size (`A-004`).
  - `before` (`string`, optional): opaque base64url keyset cursor returned by a previous page's `next_cursor`.
- **Behavior**:
  - Verifies `(conversation_id, current_user.id)` membership via `conversations` authorization check; non-members / missing / malformed IDs return `404 conversation_unavailable`.
  - Fetches `limit + 1` rows ordered `(created_at DESC, seq DESC)`, determines `has_more`, slices `limit`, and reverses `items` to chronological ascending `(created_at ASC, seq ASC)`.
  - Joins `users.display_name` as `sender_display_name` so `001` display-name updates always reflect accurately.
- **Response `200 OK`**:
  ```json
  {
    "items": [
      { /* MessageItemResponse (oldest first, newest last) */ }
    ],
    "has_more": true,
    "next_cursor": "eyJjcmVhdGVkX2F0IjoiMjAyNi0xMi0yNlQxMzo1MDowMFoiLCJzZXEiOjEwfQ"
  }
  ```
- **Error Responses**:
  - `401 Unauthorized` (`session_invalid`)
  - `404 Not Found` (`conversation_unavailable`): `"That conversation is not available."`
  - `422 Unprocessable Entity` (`validation_error`): malformed `before` cursor or out-of-range `limit`

---

### 6. Send Plain-Text Message — `POST /api/v1/conversations/{conversation_id}/messages`

*Covers: `US-28` (`AC-3.1`–`AC-3.5`), `US-30` (`AC-5.1`–`AC-5.3`), `FR-001`, `FR-012`, `FR-014`–`FR-018`, `FR-032`, `INV-1`, `INV-4`, `INV-6`, `INV-9`.*

- **Module**: `backend/app/modules/messaging/`
- **Auth**: Protected (`Bearer` JWT + active DB session).
- **Rate limit**: `MESSAGE_SEND_USER_RULE` (20 / 10 sec per `user_id`), enforced immediately after `get_current_user` and **before** `require_participant` so non-participants cannot flood `404` probes.
- **Path Parameter**: `conversation_id` (`str`, parsed explicitly to `UUID`; malformed strings map to `404 conversation_unavailable`).
- **Request Body** (`extra="forbid"` — rejects any unexpected attachment/media/formatting fields):
  ```json
  {
    "body": "Hello Marco! Check https://example.com 👋\nSecond line."
  }
  ```
- **Validation Rules**:
  - `body = payload.body.strip()` (trims outer whitespace; preserves internal spaces and internal newlines verbatim).
  - If `len(body) == 0` → `422 validation_error`, `field_errors.body = ["Message cannot be empty."]`.
  - If `len(body) > 2000` (Unicode code points) → `422 validation_error`, `field_errors.body = ["Message cannot exceed 2,000 characters."]`.
- **Side Effects (single DB transaction)**:
  - Inserts row into `messages` with authoritative server UTC `created_at = datetime.now(UTC)` and DB-assigned `seq`.
  - Updates `conversations.last_message_at = GREATEST(COALESCE(last_message_at, :created_at), :created_at)` so the DM becomes visible in **both** participants' sidebars immediately on query/reload.
- **Response `201 Created`**: `MessageItemResponse`.
- **Error Responses**:
  - `401 Unauthorized` (`session_invalid`)
  - `404 Not Found` (`conversation_unavailable`): `"That conversation is not available."`
  - `422 Unprocessable Entity` (`validation_error`): empty/oversized `body` or unexpected forbidden media/attachment fields (`extra="forbid"`)
  - `429 Too Many Requests` (`rate_limited`): neutral retry-later message + `Retry-After` (client preserves unsent draft intact)

---

## Test-Only Internal Hook (Strictly Mounted ONLY when `APP_ENV == "test"` AND `EMAIL_PROVIDER == "stub"`)

Consistent with `001-accounts-and-sessions`'s `/api/v1/__test__/outbox` and `/api/v1/__test__/rate-limits` routes, `backend/app/modules/messaging/api/test_router.py` registers the following route **only** when `settings.app_env == "test" and settings.email_provider == "stub"` (returning `404 Not Found` in `development`, `staging`, and `production`), keeping `messaging -> conversations -> accounts` strictly acyclic:

### `POST /api/v1/__test__/seed-messages`

- **Purpose**: Seed backdated multi-day messages (`V-05`) and bulk 120-message pagination fixtures (`V-07`) over HTTP from Playwright without adding backdating or rate-limit-bypass flags to production endpoints.
- **Request Body** (`extra="forbid"`):
  ```json
  {
    "conversation_id": "7f3a1c20-4b11-4d8a-9c52-1a2b3c4d5e6f",
    "messages": [
      {
        "sender_id": "550e8400-e29b-41d4-a716-446655440000",
        "body": "Earlier message",
        "created_at": "2026-12-21T14:05:00Z"
      }
    ]
  }
  ```
- **Behavior**: Inserts each message in order with its explicit UTC `created_at` (bypassing `MESSAGE_SEND_USER_RULE`) and updates `conversations.last_message_at = GREATEST(COALESCE(last_message_at, max_created_at), max_created_at)` in one transaction.
- **Response `201 Created`**: `{ "inserted_count": 1 }`.
