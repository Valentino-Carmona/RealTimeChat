# REST API Contract: Realtime Sidebar and Navigation

**Feature**: `004-realtime-sidebar-and-navigation` | **Date**: 2026-12-26 | **Spec**: [spec.md](spec.md)

Delta contract over `001-accounts-and-sessions` (`specs/001-accounts-and-sessions/contracts/rest-api.md`) and `003-direct-messages-and-text-core` (`specs/003-direct-messages-and-text-core/contracts/rest-api.md`). All endpoints share the existing `{"error": {"code", "message", "field_errors"}}` envelope, `Authorization: Bearer <access_jwt>` + active `device_sessions` verification (`get_current_user` / `get_current_session`), and `Cache-Control: no-store` + `Pragma: no-cache` headers (`_NO_STORE_PREFIXES` extended to include `/api/v1/search`).

The WebSocket protocol is specified separately in [websocket-protocol.md](websocket-protocol.md).

---

## 1. Issue Single-Use WebSocket Ticket — `POST /api/v1/auth/ws-ticket`

*Covers: `US-35`, `FR-001`, `FR-002`, `INV-1`, `SC-002` (fulfills seam reserved in `001`).*

- **Auth**: Protected (`get_current_session` + `get_current_user`).
- **Rate Limit**: `WS_TICKET_USER_RULE` — `30` requests / `60s` per `user_id` (`429 rate_limited` + `Retry-After`).
- **Request Body**: None (empty body or `{}`).
- **Response `200 OK`**:
  ```json
  {
    "ticket": "<256-bit-base64url-opaque-string>",
    "expires_in": 30
  }
  ```
- **Side Effects**: Stores SHA-256 hash of `ticket` in `InMemoryWsTicketStore` bound to `(user_id, session_id, session_expires_at)` with 30s TTL. Never logged.
- **Error Responses**:
  - `401 session_invalid`: missing, expired, malformed, or revoked session.
  - `429 rate_limited`: neutral message + `Retry-After`.

---

## 2. List Unified Conversations (Extended) — `GET /api/v1/conversations`

*Covers: `US-24`, `US-25`, `FR-001`, `FR-007`–`FR-016`, `INV-1`, `INV-3`, `INV-4`, `INV-7`, `INV-8`.*

- **Auth**: Protected (`get_current_user`).
- **Query Parameters**:
  - `filter`: `"all" | "dm" | "groups" | "unread"` (optional, default `"all"`). Invalid value → `422 validation_error`.
  - `limit`: integer `1..100` (optional, default `50`).
  - `cursor`: opaque base64url keyset cursor (optional). Malformed cursor → `422 validation_error`.
- **Ordering**: Strict descending `effective_activity_at = last_message_at ?? created_at`, deterministic tie-breaker `id ASC` (`R-06`).
- **Response `200 OK`** (strictly additive over `003`):
  ```json
  {
    "items": [
      {
        "id": "uuid",
        "type": "dm",
        "title": "Bob Martin",
        "partner": {
          "id": "uuid",
          "display_name": "Bob Martin",
          "username": "bob_m"
        },
        "created_at": "2026-12-26T10:00:00Z",
        "last_message_at": "2026-12-26T12:15:00Z",
        "effective_activity_at": "2026-12-26T12:15:00Z",
        "last_message_preview": "See you at 5",
        "last_message_sender_id": "uuid",
        "unread_count": 3,
        "first_unread_seq": 42,
        "last_read_seq": 41
      }
    ],
    "has_more": false,
    "next_cursor": null
  }
  ```
- **Field Notes**:
  - `last_message_preview` is `null` when the conversation has `0` messages (or cleared DM seam in `005`). Server collapses line breaks to single spaces and truncates to `200` Unicode code points (`"…"` if truncated); viewer-neutral (no `"You: "` prefix on wire).
  - `unread_count` is `>= 0` and never counts the viewer's own messages.
  - `first_unread_seq` is `null` when `unread_count == 0`, else `MIN(seq)` of unread messages from other participants.
  - `filter=groups` returns `{"items": [], "has_more": false, "next_cursor": null}` during `004` (zero synthetic groups).
- **Error Responses**:
  - `401 session_invalid`
  - `422 validation_error` (invalid `filter`, `limit`, or malformed `cursor`)
- **Backward Compatibility Note**: Preserves every `003` field inside each `items[i]`. Adds `has_more` and `next_cursor` on the top-level object (`backend/tests/integration/test_conversations.py` line 100 strict equality `== {"items": []}` must be updated to assert `items == []`, `has_more is False`, `next_cursor is None`). Because ordering switches from alphabetical (`lower(display_name) ASC`) to `effective_activity_at DESC, id ASC` (`INV-3`, `R-06`), existing ordering assertions in `test_conversations.py` at line 265 (`test_list_dms_deterministic_order_and_live_display_name_edit`) and lines 488–492 (`test_list_conversations_enforces_limit_cap_and_deterministic_order`) must also be updated to match activity-descending order.

---

## 3. Get Conversation Detail (Extended) — `GET /api/v1/conversations/{conversation_id}`

*Covers: `US-24`, `US-27`, `FR-001`, `FR-009`, `FR-023`, `INV-1`, `INV-3`, `INV-6`.*

- **Auth**: Protected (`get_current_user`) + participant check.
- **Response `200 OK`**: Same extended `ConversationSummaryResponse` shape as an item in §2 (includes `title`, `effective_activity_at`, `last_message_preview`, `last_message_sender_id`, `unread_count`, `first_unread_seq`, `last_read_seq`).
- **Error Responses**:
  - `401 session_invalid`
  - `404 conversation_unavailable`: neutral message for malformed ID, unknown ID, or non-participant (`existence_leakage == 0`).

---

## 4. Advance Conversation Read Cursor — `POST /api/v1/conversations/{conversation_id}/read`

*Covers: `US-24` (`AC-2.4`), `US-25` (`AC-3.2`), `US-27` (`AC-5.1`–`AC-5.4`), `FR-001`, `FR-012`, `FR-015`, `FR-023`, `FR-025`, `FR-027`, `FR-032`, `INV-1`, `INV-2`, `INV-6`.*

- **Auth**: Protected (`get_current_user`) + participant check.
- **Rate Limit**: `CONVERSATION_READ_USER_RULE` — `60` requests / `10s` per `user_id` (`429 rate_limited` + `Retry-After`).
- **Request Body** (`extra="forbid"`):
  ```json
  {
    "last_read_seq": 45
  }
  ```
  - `last_read_seq`: optional integer `>= 0` and `<= 9223372036854775807` (nullable). When omitted or `null`, defaults to the conversation's current maximum `seq`. When greater than the conversation's current maximum `seq`, clamped authoritatively to current max `seq`.
- **Side Effects**:
  - If the conversation has `0` messages, or if `effective_seq == 0` (no messages read yet, since PostgreSQL `Identity` `seq` starts at `1`): no-op returning current state without updating `last_read_at` or emitting `read_state_updated` (`last_read_seq: null, unread_count: 0, last_read_at: null` when `0` messages exist).
  - Otherwise executes monotonic update `GREATEST(COALESCE(last_read_seq, 0), effective_seq)` and updates `last_read_at = now_utc` strictly when `COALESCE(last_read_seq, 0) < effective_seq`.
  - Commits DB transaction, then (if `last_read_seq` strictly advanced) publishes `read_state_updated` to **all** active sessions/tabs of `current_user.id` via `RealtimeBroker.publish_to_user`.
- **Response `200 OK`**:
  ```json
  {
    "conversation_id": "uuid",
    "last_read_seq": 45,
    "unread_count": 0,
    "first_unread_seq": null,
    "last_read_at": "2026-12-26T12:20:00Z"
  }
  ```
- **Error Responses**:
  - `401 session_invalid`
  - `404 conversation_unavailable`: malformed ID, unknown ID, or non-participant (`read_state_mutated == false`, `existence_leakage == 0`).
  - `422 validation_error`: negative `last_read_seq` or unexpected extra field.
  - `429 rate_limited`: neutral message + `Retry-After`.

---

## 5. Combined Sidebar Search — `GET /api/v1/search`

*Covers: `US-26` (`AC-4.1`–`AC-4.3`), `FR-001`, `FR-017`–`FR-022`, `FR-029`, `FR-032`, `INV-1`, `INV-5`, `INV-8`.*

- **Auth**: Protected (`get_current_user`).
- **Rate Limit**: `SIDEBAR_SEARCH_USER_RULE` — `30` requests / `60s` per `user_id` (`429 rate_limited` + `Retry-After`).
- **Query Parameters**:
  - `q`: string, max length `100` (optional, default `""`). Normalized via `normalize_directory_query`: `""`, whitespace-only, or lone `"@"` returns `{"conversations": [], "users": []}` with zero DB scans. `\x00` → `422 validation_error`. Leading `"@"` matches usernames only (case-insensitive); `%`, `_`, `\` treated literally.
- **Response `200 OK`**:
  ```json
  {
    "conversations": [
      {
        "id": "uuid",
        "type": "dm",
        "title": "Diana Prince",
        "partner": {
          "id": "uuid",
          "display_name": "Diana Prince",
          "username": "diana"
        },
        "created_at": "2026-12-26T09:00:00Z",
        "last_message_at": "2026-12-26T11:00:00Z",
        "effective_activity_at": "2026-12-26T11:00:00Z",
        "last_message_preview": "See you soon",
        "last_message_sender_id": "uuid",
        "unread_count": 1,
        "first_unread_seq": 12,
        "last_read_seq": 11
      }
    ],
    "users": [
      {
        "id": "uuid",
        "display_name": "Derek Hale",
        "username": "derek"
      }
    ]
  }
  ```
- **Invariants**:
  - `conversations` capped at `20`, ordered `effective_activity_at DESC, id ASC`. Matches titles/usernames only — **never** `messages.body` (`global_message_body_matches == 0`).
  - `users` capped at `20`, ordered `lower(display_name) ASC, username_normalized ASC, id ASC`. Excludes `current_user.id` and strictly excludes any user who already has a **visible** DM with `current_user.id` (`003` `INV-3` preserved).
- **Error Responses**:
  - `401 session_invalid`
  - `422 validation_error` (`q` > 100 chars or contains `\x00`)
  - `429 rate_limited`: neutral message + `Retry-After`.

---

## 6. Side-Effect Deltas on Existing Endpoints (No Request/Response Breakage)

- **`POST /api/v1/conversations/{conversation_id}/messages` (`003`)**: After DB commit, computes authoritative per-participant `unread_count` and `first_unread_seq` + `ConversationSummaryResponse` fields, and publishes `message_created` via `RealtimeBroker` to **all** active sessions of **both** DM participants (sender receives their own summary/unread state; recipient receives theirs so newly revealed `0 -> 1` DMs appear live in the recipient's sidebar without reloading). Message body is never logged.
- **`POST /api/v1/auth/logout` (`001`)**: After DB commit revoking `session_id`, calls `session_disconnector.disconnect_sessions([session_id])` (`close code 4401`).
- **`POST /api/v1/auth/refresh` (`001`)**: On `token_reuse` revocation, calls `session_disconnector.disconnect_sessions([session_id])` (`4401`). On successful rotation, calls `session_disconnector.update_session_expiry(session_id, new_expires_at)`.
- **`POST /api/v1/auth/password-recovery/confirm` (`001`)**: After DB commit revoking all sessions of `user_id`, calls `session_disconnector.disconnect_user(user_id)` (`4401`).
- **`GET /api/v1/users/search` (`003`)**: Unchanged — 100% backward compatible with `003` integration tests.
- **`POST /api/v1/conversations/dm` (`003`)**: Response `conversation` now carries the additive fields from `ConversationSummaryResponse` (existing `003` assertions remain compatible).

---

## Rate Limiting Summary (Delta over `001` & `003`)

| Endpoint | Rule Name | Limit | Window | Key |
| --- | --- | --- | --- | --- |
| `POST /api/v1/auth/ws-ticket` | `WS_TICKET_USER_RULE` | `30` | `60s` | `ws_ticket:user:{user_id}` |
| `GET /api/v1/search` | `SIDEBAR_SEARCH_USER_RULE` | `30` | `60s` | `sidebar_search:user:{user_id}` |
| `POST /api/v1/conversations/{id}/read` | `CONVERSATION_READ_USER_RULE` | `60` | `10s` | `conv_read:user:{user_id}` |

*Note*: `GET /api/v1/users/search` (`30/60s`), `POST /api/v1/conversations/dm` (`20/60s`), and `POST /api/v1/conversations/{id}/messages` (`20/10s`) remain unchanged.

---

## CORS & Security Header Delta

- `_NO_STORE_PREFIXES` in `backend/app/main.py` adds `"/api/v1/search"` (alongside existing `"/api/v1/auth"`, `"/api/v1/users/me"`, `"/api/v1/users/search"`, `"/api/v1/conversations"`).
- `POST /api/v1/auth/ws-ticket` already inherits `Cache-Control: no-store` via `"/api/v1/auth"`.
