# REST API Contract: Presence, Typing Indicators, and Delivery/Read Receipts

**Feature**: `010-presence-typing-and-receipts`  
**Date**: 2026-12-30  
**Spec**: [../spec.md](../spec.md) · **Data Model**: [../data-model.md](../data-model.md)

All endpoints require an active, non-revoked authenticated session (`Authorization: Bearer <access_jwt>` -> `401` if missing/invalid/revoked) and emit `Cache-Control: no-store` (already active for `/api/v1/conversations*`). Error responses follow the standard `AppError` envelope `{ "error": { "code": "...", "message": "...", "field_errors"?: {...} } }`.

---

## 1. New Endpoint

### 1.1. Inspect Group Message Reader Details (`US-38` S3, `FR-011`–`FR-013`, `INV-8`)

- **Method & Path**: `GET /api/v1/conversations/{conversation_id}/messages/{message_id}/details`
- **Authorization**:
  - Active session (`401` otherwise).
  - Caller MUST be an active member (`status = 'active'`) of a **group** conversation `conversation_id` (`404 conversation_unavailable` for non-existent conversation, non-member, departed/removed member, or DM).
  - Target `message_id` MUST exist in `conversation_id` with `kind = 'user_message'` (`404 message_not_found` otherwise).
  - Caller MUST be the message's sender (`message.sender_id == current_user.id`; `403 message_details_forbidden` for other active group members).
  - Target message MUST NOT be deleted (`409 message_already_deleted` via existing `MessageAlreadyDeletedError` when `deleted_at IS NOT NULL`).
- **Rate Limit**: `MESSAGE_DETAILS_USER_RULE` (`30` requests / `60s` per `user_id`) -> `429 rate_limited` + `Retry-After`.
- **Response (`200 OK`)**:
  ```json
  {
    "message_id": "<uuid>",
    "conversation_id": "<uuid>",
    "receipt_status": "delivered",
    "read_by": [
      {
        "user_id": "<uuid>",
        "display_name": "Elena",
        "username": "elena",
        "read_at": "2026-12-30T14:05:12Z"
      }
    ],
    "unread_by": [
      {
        "user_id": "<uuid>",
        "display_name": "Marco",
        "username": "marco"
      }
    ]
  }
  ```
  - **Exact Partition (`INV-8`)**: `users(read_by) ∩ unread_by == ∅` and `users(read_by) ∪ unread_by == E(m)` (excluding sender, departed/removed members, post-send joiners, and absence-gap members).
  - **Ordering (`A-004`)**: `read_by` sorted by `(read_at DESC, lower(display_name) ASC, user_id ASC)`; `unread_by` sorted by `(lower(display_name) ASC, user_id ASC)`.
  - **Solo-member / 0-eligible state (`FR-010`)**: Returns `receipt_status: "sent"`, `read_by: []`, `unread_by: []`.
- **Error Responses**:
  - `401 unauthorized`: missing/invalid/revoked session
  - `403 message_details_forbidden`: `"Only the message sender can view message details."`
  - `404 conversation_unavailable`: `"That conversation is not available."`
  - `404 message_not_found`: `"That message is not available."`
  - `409 message_already_deleted`: `"This message was already deleted."`
  - `429 rate_limited`: `"Too many requests. Please try again later."`

---

## 2. Backward-Compatible Additive Deltas on Existing Endpoints

| Endpoint | Delta for `010` | Compatibility |
| --- | --- | --- |
| `GET /api/v1/conversations`, `GET /api/v1/conversations/{id}`, `POST /api/v1/conversations/dm`, `GET /api/v1/search` | Adds optional additive `partner_presence: { "is_online": boolean, "last_seen_at": string \| null } \| null` on `ConversationSummaryResponse`. For unblocked DMs: populated from `RealtimeBroker.is_user_online(partner.id)` + `users.last_seen_at` (`last_seen_at` is `null` while online or before first disconnect). For blocked DMs (`is_blocked_between == true`) and all groups: strictly `null` (`INV-2`, `INV-3`). | Strictly additive (`default = None`); all `001`–`009` consumers remain 100% compatible. |
| `GET /api/v1/conversations/{id}/messages`, `POST /api/v1/conversations/{id}/messages`, `PATCH /api/v1/conversations/{id}/messages/{mid}` | Adds optional additive `receipt_status: "sent" \| "delivered" \| "read" \| null` on `MessageItemResponse`. Set to `"sent" \| "delivered" \| "read"` for non-deleted `user_message` items; strictly `null` for `system_notice` and deleted messages (`INV-6`, `FR-013`). On `POST .../messages`: initially saved as `"sent"`, clears sender's typing state in `conversation_id`, and after delivering `message_created` to online eligible recipients records `delivered_at` and publishes `message_receipt_updated` if aggregate status advances to `"delivered"`. | Strictly additive (`default = None`). |
| `POST /api/v1/conversations/{id}/read` | In addition to advancing `conversation_members.last_read_seq`, for active participants (unblocked DMs and active group members; skipped for departed group members), upserts `message_receipts` (`delivered_at = COALESCE(delivered_at, now)`, `read_at = COALESCE(read_at, now)`) for newly read visible non-deleted non-isolated user messages, recalculates aggregate `messages.receipt_status` monotonically, and publishes `message_receipt_updated` to affected senders. | Request/response schemas unchanged. |
| `DELETE /api/v1/conversations/{id}/members/{uid}`, `POST /api/v1/conversations/{id}/leave` | In addition to `009` governance updates: (1) clears any active typing state of the departed/removed member in `conversation_id` and broadcasts `typing_updated` to remaining active members, and (2) recalculates aggregate `messages.receipt_status` for all pending (`receipt_status <> 'read'`) non-deleted user messages in `conversation_id` excluding the departed/removed member (`INV-7`), publishing `message_receipt_updated` to affected active senders. | Request/response schemas unchanged. |
| `PUT /api/v1/blocks/{user_id}`, `DELETE /api/v1/blocks/{user_id}` | Post-commit notifies `BlockPresenceNotifier`: on block, clears typing in `DM(A, B)` and pushes `presence_updated(presence=null)` + `typing_updated(typers=[])` to both users with zero block disclosure (`INV-3`); on unblock when `is_blocked_between == false`, pushes each user's live presence to the other if online. | Request/response schemas unchanged. |

---

## 3. Rate Limiting Summary (New Rules)

| Surface | Rule Constant | Limit | Key |
| --- | --- | --- | --- |
| `GET /api/v1/conversations/{id}/messages/{mid}/details` | `MESSAGE_DETAILS_USER_RULE` | `30 / 60s` | `msg_details:user:{user_id}` |
| WS `typing_start` / `typing_stop` client frames | `TYPING_SIGNAL_USER_RULE` | `15 / 10s` | `typing_signal:user:{user_id}` (excess silently dropped without closing socket) |
