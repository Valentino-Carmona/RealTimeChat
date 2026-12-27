# REST API Contract: Blocking and Privacy

**Feature**: `006-blocking-and-privacy` | **Date**: 2026-12-27 | **Base Prefix**: `/api/v1`

This contract defines the three new endpoints exposed by the `blocking` module (`/api/v1/blocks`), the backward-compatible behavior updates on existing `/api/v1` endpoints, and rate-limiting rules. All `001`–`005` conventions apply: JSON bodies, `Authorization: Bearer <access_token>` (`get_current_user`), `Cache-Control: no-store` (`"/api/v1/blocks"` added to `_NO_STORE_PREFIXES`), and uniform error envelope `{ "error": { "code", "message", "field_errors" } }`.

---

## 1. New Endpoints (`/api/v1/blocks`)

### 1.1 List Blocked Users (`US-08`)

- **Method & Path**: `GET /api/v1/blocks`
- **Auth**: Active, non-revoked session (`get_current_user`).
- **Rate Limit**: Standard authenticated read (no mutation throttle).
- **Success Response (`200 OK`)**:
  ```json
  {
    "items": [
      {
        "id": "660e8400-e29b-41d4-a716-446655440001",
        "display_name": "Samantha",
        "username": "sam_dev",
        "blocked_at": "2026-12-27T12:10:00.123456Z"
      }
    ]
  }
  ```
  - Ordered deterministically by `blocked_at DESC, id ASC` (`A-002`).
  - Returns `{ "items": [] }` when the signed-in user has blocked nobody (`FR-019`).
  - Always resolves live authoritative `display_name` and original-casing immutable `username` from `users` (`FR-020`, `INV-6`).
- **Error Responses**:
  - `401 session_invalid`: Missing, invalid, expired, or revoked access token / session (`FR-001`, `INV-1`).

---

### 1.2 Block a User (`US-06`)

- **Method & Path**: `PUT /api/v1/blocks/{user_id}`
- **Auth**: Active, non-revoked session (`get_current_user`).
- **Rate Limit**: `20` requests / `60s` per `user_id` (`USER_BLOCK_USER_RULE`, `FR-024`).
- **Request Body**: None.
- **Success Response (`200 OK`)**:
  ```json
  {
    "blocked_user": {
      "id": "660e8400-e29b-41d4-a716-446655440001",
      "display_name": "Samantha",
      "username": "sam_dev",
      "blocked_at": "2026-12-27T12:10:00.123456Z"
    }
  }
  ```
- **Error Responses**:
  - `400 self_block_not_allowed`: `user_id` equals the authenticated user's own ID (`"You cannot block yourself."`) (`FR-002`, `INV-1`).
  - `401 session_invalid`: Missing, invalid, expired, or revoked access token / session.
  - `404 user_unavailable`: Malformed UUID or non-existent target user (`"That user is not available."`) (`FR-002`, `INV-1`, zero existence leakage).
  - `429 rate_limited`: Exceeds `20/60s` user limit. Includes `Retry-After` header and neutral message (`"Too many attempts. Please wait a moment and try again."`).
- **Side Effects**:
  - Idempotently inserts `(current_user.id, target_user_id, now_utc)` into `user_blocks` (`FR-012`, `INV-6`).
  - Zero mutation to `conversations`, `conversation_members` (`is_hidden`, `last_read_seq`, `last_read_at`, `cleared_at`), or `messages` (`INV-5`).
  - Post-commit: if a new block row was inserted (`changed == True`), publishes `user_blocked` WebSocket event strictly to `current_user.id`'s active sessions; emits `0` events/notifications to `target_user_id` (`INV-2`, `INV-9`).

---

### 1.3 Unblock a User (`US-09`)

- **Method & Path**: `DELETE /api/v1/blocks/{user_id}`
- **Auth**: Active, non-revoked session (`get_current_user`).
- **Rate Limit**: `20` requests / `60s` per `user_id` (`USER_UNBLOCK_USER_RULE`, `FR-024`).
- **Request Body**: None.
- **Success Response (`200 OK`)**:
  ```json
  {
    "unblocked_user_id": "660e8400-e29b-41d4-a716-446655440001"
  }
  ```
- **Error Responses**:
  - `401 session_invalid`: Missing, invalid, expired, or revoked access token / session.
  - `404 user_unavailable`: Malformed UUID (`"That user is not available."`).
  - `429 rate_limited`: Exceeds `20/60s` user limit. Includes `Retry-After` header and neutral message (`"Too many attempts. Please wait a moment and try again."`).
- **Side Effects**:
  - Deletes `(current_user.id, target_user_id)` from `user_blocks` if present. If not currently blocked, succeeds idempotently (`200 OK`, `changed == False`) (`FR-017`, `INV-6`).
  - Never deletes or mutates pre-block messages or previously isolated blocked-period messages (`FR-015`, `FR-016`, `INV-3`, `INV-5`).
  - Post-commit: if a block row was removed (`changed == True`), publishes `user_unblocked` WebSocket event strictly to `current_user.id`'s active sessions; emits `0` events/notifications to `target_user_id` (`INV-2`, `INV-9`).

---

## 2. Behavior & Additive Schema Updates on Existing Endpoints

All updates preserve backward compatibility with `001`–`005` clients and tests:

| Endpoint | Delta in `006-blocking-and-privacy` | Privacy / Compatibility |
| --- | --- | --- |
| `POST /api/v1/conversations/{conversation_id}/messages` | Checks directional block state under the conversation row lock: (1) if `blocks(sender, partner) == true`, rejects with `403 conversation_blocked` (`"Unblock this user to send messages."`); (2) if `blocks(partner, sender) == true` and `blocks(sender, partner) == false`, persists with `visible_only_to_user_id = sender.id`, updates strictly `cm_sender.last_isolated_message_at` and `cm_sender.is_hidden = FALSE`, leaves `conversations.last_message_at` and `cm_partner` untouched, returns normal `201 Created`, and publishes `message_created` strictly to `sender` (0 events to `partner`); (3) otherwise normal send. | Zero block error or signal leaked to blocked user (`INV-2`, `INV-3`). |
| `GET /api/v1/conversations/{conversation_id}/messages` | Applies `(m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = :user_id)` alongside `005`'s clear cutoff on both initial load and `before` pagination. | Response schema unchanged. |
| `GET /api/v1/conversations` | Adds optional `is_blocked_by_me: bool` (defaults `false`) on `ConversationSummaryResponse`. Applies viewer-scoped visibility predicate to previews/unreads and uses `GREATEST(c.last_message_at, cm.last_isolated_message_at)` for `last_message_at`/`effective_activity_at`. | Strictly additive; never exposes `is_blocked_by_partner` (`INV-2`). |
| `GET /api/v1/conversations/{conversation_id}` | Adds optional `is_blocked_by_me: bool` (defaults `false`). Applies viewer-scoped visibility predicate and activity timestamp. | Strictly additive; never exposes `is_blocked_by_partner`. |
| `POST /api/v1/conversations/dm` | Returns `is_blocked_by_me` on the reopened/created `ConversationSummaryResponse`. Reopening a hidden blocked DM restores it with `is_blocked_by_me: true` (`FR-009`). | Strictly additive. |
| `GET /api/v1/search` | Includes `is_blocked_by_me` on `conversations` items; applies viewer-scoped visibility predicate. Does NOT hide blocked or blocking users from directory search (`A-006`). | Strictly additive. |
| `POST /api/v1/conversations/{conversation_id}/read` | Filters `max_seq` and `unread` calculation by `(m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = :user_id)`. | Response schema unchanged. |
| `POST /api/v1/conversations/{conversation_id}/clear` | Filters `max_seq` and `max_created_at` by `(m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = :user_id)`. Keeps `user_blocks` untouched (`FR-009`). | Response schema unchanged. |
| `POST /api/v1/conversations/{conversation_id}/hide` | Unchanged; works normally on blocked DMs (`FR-009`). | Unchanged. |

---

## 3. Rate Limiting Summary (Delta)

| Endpoint | Rule Constant | Limit | Key |
| --- | --- | --- | --- |
| `PUT /api/v1/blocks/{user_id}` | `USER_BLOCK_USER_RULE` | `20 / 60s` | `block_user:user:{user_id}` |
| `DELETE /api/v1/blocks/{user_id}` | `USER_UNBLOCK_USER_RULE` | `20 / 60s` | `unblock_user:user:{user_id}` |
