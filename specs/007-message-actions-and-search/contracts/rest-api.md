# REST API Contract: Message Actions and Search

**Feature**: `007-message-actions-and-search` | **Date**: 2026-12-28 | **Spec**: [spec.md](spec.md)

All endpoints live under `/api/v1/conversations` (already covered by `Cache-Control: no-store` in `backend/app/main.py`), require `Authorization: Bearer <access_token>` validated via `get_current_user` (active non-revoked `device_sessions` record), and follow the standard error envelope `{ "error": { "code", "message", "field_errors"? } }`.

---

## 1. New Endpoints

### 1.1. Edit Own Message — `PATCH /api/v1/conversations/{conversation_id}/messages/{message_id}`

Updates the text of the authenticated user's own non-deleted message within 15 minutes of server-recorded `created_at` (`US-31`, `FR-001`–`FR-007`).

- **Path parameters**: `conversation_id: str` (UUID), `message_id: str` (UUID).
- **Rate limit**: `MESSAGE_EDIT_USER_RULE` (`20` attempts / `60s` per `user_id`).
- **Request body** (`EditMessageRequest`, `extra="forbid"`):
  ```json
  {
    "body": "Updated plain text message"
  }
  ```
  - `body`: `str`, `max_length=8000` raw (server validates trimmed `1..2000` Unicode code points via `validate_message_body`).
- **Response `200 OK`** (`MessageItemResponse`):
  ```json
  {
    "id": "uuid",
    "seq": 42,
    "conversation_id": "uuid",
    "sender_id": "uuid",
    "sender_display_name": "Alice",
    "body": "Updated plain text message",
    "created_at": "2026-12-28T14:00:00Z",
    "edited_at": "2026-12-28T14:05:12Z",
    "is_deleted": false,
    "deleted_at": null,
    "quoted_message": null
  }
  ```
  - *Identical-text no-op*: If trimmed `body` equals the current message text, returns `200 OK` with unchanged `edited_at` (stays `null` if never edited) and emits zero WebSocket events.
- **Error responses**:
  - `401 unauthorized`: missing, expired, or revoked session (`INV-6`).
  - `403 message_modification_forbidden`: `"This message cannot be modified."` — returned when `current_user_id != message.sender_id`, when `conversation` is read-only (departed group seam), OR when `is_blocked_between(A, B)` is true (discreet neutral message; never reveals blocking per `INV-4`).
  - `404 conversation_unavailable`: `"That conversation is not available."` — invalid UUID, unknown conversation, or non-participant (`INV-6`).
  - `404 message_not_found`: `"That message is not available."` — invalid message UUID, message absent from conversation, or outside viewer's visibility cutoff.
  - `409 message_already_deleted`: `"This message was already deleted."` — message is in terminal deleted state (`INV-2`).
  - `409 message_window_expired`: `"The 15-minute window to edit or delete this message has passed."` — `server_now_utc > message.created_at + 15 minutes` (`INV-1`).
  - `422 validation_error`: empty/whitespace-only body, `> 2,000` Unicode code points, or extra fields (`INV-3`).
  - `429 rate_limited`: `"Too many attempts. Please wait a moment and try again."` + `Retry-After` header (`FR-025`).

---

### 1.2. Delete Own Message — `DELETE /api/v1/conversations/{conversation_id}/messages/{message_id}`

Permanently replaces the authenticated user's own non-deleted message with `"This message was deleted"` for all participants within 15 minutes of `created_at` (`US-32`, `FR-008`–`FR-012`).

- **Path parameters**: `conversation_id: str` (UUID), `message_id: str` (UUID).
- **Rate limit**: `MESSAGE_DELETE_USER_RULE` (`20` attempts / `60s` per `user_id`).
- **Request body**: None.
- **Response `200 OK`** (`DeleteMessageResponse`):
  ```json
  {
    "id": "uuid",
    "seq": 42,
    "conversation_id": "uuid",
    "body": "This message was deleted",
    "is_deleted": true,
    "deleted_at": "2026-12-28T14:10:00Z"
  }
  ```
- **Error responses**:
  - `401 unauthorized`, `403 message_modification_forbidden` (non-author, read-only departed group, or blocked DM — neutral message with 0% block disclosure), `404 conversation_unavailable`, `404 message_not_found`, `409 message_already_deleted`, `409 message_window_expired` (`"The 15-minute window to edit or delete this message has passed."`), `429 rate_limited` + `Retry-After`.

---

### 1.3. Search Messages Within Open Conversation — `GET /api/v1/conversations/{conversation_id}/messages/search`

Searches visible, non-deleted messages strictly inside `{conversation_id}` using case-insensitive literal substring matching (`US-34`, `FR-019`–`FR-022`).

- **Path parameters**: `conversation_id: str` (UUID).
- **Query parameters**:
  - `q: str` (required, trimmed `0..200` code points; if `q.strip() == ""` returns `200 OK` with `total_matches: 0, matches: [], truncated: false`; if `len(q.strip()) > 200` returns `422 validation_error`).
- **Rate limit**: `MESSAGE_SEARCH_USER_RULE` (`30` attempts / `60s` per `user_id`; skipped for empty/whitespace-only `q` or enforced consistently—enforced on every request to prevent abuse).
- **Response `200 OK`** (`MessageSearchResponse`):
  ```json
  {
    "query": "deadline",
    "total_matches": 3,
    "matches": [
      { "id": "uuid-3", "seq": 98, "created_at": "2026-12-28T13:40:00Z" },
      { "id": "uuid-2", "seq": 51, "created_at": "2026-12-27T18:10:00Z" },
      { "id": "uuid-1", "seq": 12, "created_at": "2026-12-26T09:05:00Z" }
    ],
    "truncated": false
  }
  ```
  - Matches are ordered **newest-first** (`created_at DESC, seq DESC`) so `matches[0]` corresponds to `"1 of N"`.
  - Capped at `500` returned match entries (`truncated = total_matches > 500`).
  - Strictly excludes: deleted messages (`deleted_at IS NOT NULL`), `"This message was deleted"` placeholders, messages at or before the viewer's DM clear cutoff (`005` `INV-2`), blocked-send isolated messages hidden from the viewer (`006` `INV-3`), messages from other conversations, and (in Sprints 6–7) out-of-range group messages.
- **Error responses**:
  - `401 unauthorized`, `404 conversation_unavailable` (non-participant / unknown / malformed UUID), `422 validation_error` (`q` > 200 code points), `429 rate_limited` + `Retry-After`.

---

## 2. Backward-Compatible Extensions to Existing Endpoints

### 2.1. `POST /api/v1/conversations/{conversation_id}/messages` (`003` / `006`)

- **Request body (`SendMessageRequest`, `extra="forbid"`)**: Adds optional `quoted_message_id: UUID | None = None`.
- **New error response**:
  - `400 invalid_quoted_message`: `"The quoted message is no longer available."` — returned if `quoted_message_id` does not exist in `{conversation_id}`, is already deleted, or is outside the sender's visible history (`INV-2`, `INV-7`).
  - `403 message_modification_forbidden`: returned if conversation is read-only (Sprint 7 departed group seam).
- **Response `201 Created` (`MessageItemResponse`)**: Includes additive fields `edited_at`, `is_deleted`, `deleted_at`, and `quoted_message` (populated when `quoted_message_id` was provided).
- **Discreet blocked-DM behavior**: When `partner_blocks_viewer == True`, a quoted reply from the blocked user persists with `visible_only_to_user_id = sender_id` and returns `201 Created` to the blocked user without notifying or delivering to the blocker (`006` `INV-3`, `007` Clarification #2).

### 2.2. `GET /api/v1/conversations/{conversation_id}/messages` (`003` / `005` / `006`)

- **Response `200 OK` (`MessagePageResponse`)**: Each `MessageItemResponse` includes strictly additive fields:
  ```json
  {
    "id": "uuid",
    "seq": 45,
    "conversation_id": "uuid",
    "sender_id": "uuid",
    "sender_display_name": "Bob",
    "body": "Sounds good!",
    "created_at": "2026-12-28T14:06:00Z",
    "edited_at": null,
    "is_deleted": false,
    "deleted_at": null,
    "quoted_message": {
      "id": "uuid-orig",
      "seq": 42,
      "sender_id": "uuid-alice",
      "sender_display_name": "Alice",
      "body_snippet": "Updated plain text message",
      "is_deleted": false,
      "is_visible_to_viewer": true
    }
  }
  ```
  - When a message itself is deleted (`is_deleted: true`), `body` is `"This message was deleted"` and `edited_at` is `null`.
  - When a quoted original is deleted (`quoted_message.is_deleted: true`), `quoted_message.body_snippet` is `null`.
  - When a quoted original is outside the viewer's visible history (`quoted_message.is_visible_to_viewer: false`, e.g., cleared DM), `quoted_message.body_snippet` is `null` so zero cleared text leaks.

### 2.3. `GET /api/v1/conversations`, `GET /api/v1/conversations/{id}`, `POST /api/v1/conversations/dm`, `GET /api/v1/search` (`003`–`006`)

- **`ConversationSummaryResponse`** adds two strictly additive fields with safe defaults:
  - `last_message_is_deleted: bool = False` — `true` when the viewer's latest visible message is deleted (`last_message_preview == "This message was deleted"`), instructing the sidebar to omit the `"You: "` prefix (`FR-013`, Clarification #3).
  - `can_modify_messages: bool = True` — neutral capability flag (`false` for read-only departed groups and blocked DMs, without revealing block state per `INV-4`).
- **`GET /api/v1/search`** (`004` `US-26`): Explicitly unchanged in search scope — searches strictly conversation titles/partner names and directory users, NEVER message bodies (`FR-023`, `INV-5`).

---

## 3. Rate Limiting Summary (Delta over `006`)

| Rule Constant | Endpoint | Key | Limit | Window | Status / Header |
| --- | --- | --- | --- | --- | --- |
| `MESSAGE_EDIT_USER_RULE` | `PATCH /api/v1/conversations/{id}/messages/{mid}` | `msg_edit:user:{uid}` | 20 | 60s | `429` + `Retry-After` |
| `MESSAGE_DELETE_USER_RULE` | `DELETE /api/v1/conversations/{id}/messages/{mid}` | `msg_delete:user:{uid}` | 20 | 60s | `429` + `Retry-After` |
| `MESSAGE_SEARCH_USER_RULE` | `GET /api/v1/conversations/{id}/messages/search` | `msg_search:user:{uid}` | 30 | 60s | `429` + `Retry-After` |
