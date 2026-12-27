# REST API Contract: Direct Message Hide and Clear

**Feature**: `005-dm-hide-and-clear` | **Date**: 2026-12-27 | **Base Prefix**: `/api/v1`

This contract defines the two new direct message control endpoints and the backward-compatible behavior updates on existing `/api/v1` endpoints. All conventions from `001`–`004` apply: JSON bodies, `Authorization: Bearer <access_token>` required, `Cache-Control: no-store` (already active for `/api/v1/conversations` and `/api/v1/search`), uniform error envelope `{ "error": { "code", "message", "field_errors" } }`, and zero existence leakage (`404 conversation_unavailable`) for non-participants, missing IDs, or malformed UUIDs.

---

## 1. New Endpoints

### 1.1 Hide a Direct Message

- **Method & Path**: `POST /api/v1/conversations/{conversation_id}/hide`
- **Auth**: Active, non-revoked session (`get_current_user`).
- **Rate Limit**: `30` requests / `60s` per `user_id` (`CONVERSATION_HIDE_USER_RULE`).
- **Request Body**: None.
- **Success Response (`200 OK`)**:
  ```json
  {
    "conversation_id": "550e8400-e29b-41d4-a716-446655440000",
    "is_hidden": true
  }
  ```
- **Error Responses**:
  - `401 unauthorized`: Missing, invalid, expired, or revoked access token / session.
  - `404 conversation_unavailable`: Malformed UUID, non-existent conversation, or authenticated user is not a participant (`INV-1`, zero existence leakage).
  - `429 rate_limited`: Exceeds `30/60s` user limit. Includes `Retry-After` header and neutral message (`"Too many requests. Please try again later."`).
- **Side Effects**:
  - Sets `conversation_members.is_hidden = TRUE` strictly for `(conversation_id, current_user.id)`.
  - Idempotent if already hidden (`200 OK`, `is_hidden: true`).
  - Zero mutation to `cleared_at`, `cleared_before_seq`, `last_read_seq`, `last_read_at`, `conversations`, `messages`, or the other participant's row.
  - Post-commit: if `is_hidden` transitioned `FALSE -> TRUE` (`changed == True`), publishes `dm_hidden` WebSocket event strictly to all active sessions of `current_user.id` (never to the other participant).

---

### 1.2 Clear a Direct Message (Per-User Permanent Cutoff)

- **Method & Path**: `POST /api/v1/conversations/{conversation_id}/clear`
- **Auth**: Active, non-revoked session (`get_current_user`).
- **Rate Limit**: `10` requests / `60s` per `user_id` (`CONVERSATION_CLEAR_USER_RULE`).
- **Request Body**: None.
- **Success Response (`200 OK`)**:
  ```json
  {
    "conversation_id": "550e8400-e29b-41d4-a716-446655440000",
    "cleared_at": "2026-12-27T12:05:00.123456Z",
    "cleared_before_seq": 10,
    "last_read_seq": 10,
    "unread_count": 0
  }
  ```
  - On a newly created 0-message DM, `cleared_before_seq` is `0`, `last_read_seq` is `null` (or unchanged if previously set), and `unread_count` is `0`.
- **Error Responses**:
  - `401 unauthorized`: Missing, invalid, expired, or revoked access token / session.
  - `404 conversation_unavailable`: Malformed UUID, non-existent conversation, or authenticated user is not a participant (`INV-1`, zero existence leakage).
  - `429 rate_limited`: Exceeds `10/60s` user limit. Includes `Retry-After` header and neutral message.
- **Side Effects**:
  - Locks `conversations` row and acting user's `conversation_members` row (`data-model.md` §3.3).
  - Monotonically advances `(cleared_at, cleared_before_seq)` for `(conversation_id, current_user.id)` and advances `last_read_seq` / `last_read_at` when `max_msg_seq > 0`.
  - Idempotent on empty or already-cleared DMs (`FR-011`).
  - Zero mutation to `is_hidden`, `conversations.last_message_at`, `messages`, or the other participant's row.
  - Post-commit: publishes `dm_cleared` WebSocket event strictly to all active sessions of `current_user.id` (never to the other participant).

---

## 2. Behavior & Additive Schema Updates on Existing Endpoints

All changes below are strictly backward-compatible with `001`–`004` clients and tests:

| Endpoint | Delta in `005-dm-hide-and-clear` | Compatibility |
| --- | --- | --- |
| `GET /api/v1/conversations` | Excludes rows where `cm.is_hidden = TRUE` across all filters (`all`, `dm`, `groups`, `unread`). Applies per-user `(cleared_at, cleared_before_seq)` cutoff to `last_message_preview`, `last_message_sender_id`, `unread_count`, and `first_unread_seq`. Preserves `effective_activity_at` and `last_message_at` after Clear (`FR-007`). | Response schema unchanged (adds optional `is_hidden: false` on `ConversationSummaryResponse`). |
| `GET /api/v1/conversations/{conversation_id}` | Applies per-user clear cutoff to preview and unread fields. Adds `is_hidden: bool` (defaults to `false`) so frontend direct-link navigation detects hidden DMs cleanly (`R-03`). Remains strictly read-only. | Strictly additive (`is_hidden` boolean). |
| `POST /api/v1/conversations/dm` | When reopening an existing DM where `cm.is_hidden = TRUE`, resets `cm.is_hidden = FALSE` (preserving `cleared_at`, `cleared_before_seq`, `last_read_seq`, `last_read_at`) and publishes `dm_unhidden` strictly to `current_user.id`'s active sessions. | Response schema and `200`/`201` status codes unchanged. |
| `GET /api/v1/search` | Excludes `cm.is_hidden = TRUE` from `conversations` and allows hidden DM partners to appear in `users` (`People`) with zero duplicates (`FR-013`, `FR-015`). Applies clear cutoff to `conversations` preview and unread fields. | Response schema unchanged. |
| `GET /api/v1/conversations/{conversation_id}/messages` | Enforces `(m.created_at, m.seq) > (cm.cleared_at, cm.cleared_before_seq)` on both initial load and `before` cursor pagination (`FR-008`, `FR-009`). Returns `{ items: [], has_more: false, next_cursor: null }` when no messages exist strictly after the cutoff. | Response schema unchanged. |
| `POST /api/v1/conversations/{conversation_id}/messages` | Resets `is_hidden = FALSE` on `conversation_members` for hidden participants of that DM inside the send transaction (`FR-016`). Respects each participant's clear cutoff when computing `unread_count` for `message_created`. | Response schema unchanged. |
| `POST /api/v1/conversations/{conversation_id}/read` | Applies per-user clear cutoff when computing returned `unread_count` and `first_unread_seq`. | Response schema unchanged. |

---

## 3. Rate Limiting Summary (Delta)

| Endpoint | Rule Constant | Limit | Key |
| --- | --- | --- | --- |
| `POST /api/v1/conversations/{id}/hide` | `CONVERSATION_HIDE_USER_RULE` | `30 / 60s` | `conv_hide:user:{user_id}` |
| `POST /api/v1/conversations/{id}/clear` | `CONVERSATION_CLEAR_USER_RULE` | `10 / 60s` | `conv_clear:user:{user_id}` |
