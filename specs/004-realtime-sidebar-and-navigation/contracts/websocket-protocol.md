# WebSocket Protocol Contract: Realtime Sidebar and Navigation

**Feature**: `004-realtime-sidebar-and-navigation` | **Date**: 2026-12-26 | **Spec**: [spec.md](spec.md)

Defines the native WebSocket transport, authentication handshake, versioned `v: 1` JSON event envelope, active `004` events, extensible cross-sprint seam event contracts (`007`/`008`/`009`), close codes, heartbeat, and reconnection behavior. Implements Constitution Principles IV and VI.

---

## 1. Endpoint & Handshake

- **Channel**: `WS /api/v1/ws?ticket=<single-use-opaque-ticket>` (uses `wss://` in staging/production, `ws://` in local dev/CI).
- **Ticket Acquisition**: Client calls `POST /api/v1/auth/ws-ticket` with `Authorization: Bearer <access_jwt>` immediately before opening the socket. Long-lived JWTs and refresh tokens MUST NEVER appear in WebSocket URLs or query strings.
- **Handshake Validation Order**:
  1. **`Origin` check (CSWSH protection)**: If the `Origin` header is present and its normalized value (trimmed, trailing slash stripped) is not in `settings.cors_origins_list`, reject immediately with close code `4403` (`"Origin not allowed"`). In `staging` and `production`, missing `Origin` is also rejected with `4403`.
  2. **Ticket validation**: Atomically consume `ticket` via `InMemoryWsTicketStore.consume(raw_ticket, now_monotonic)`. Missing, unknown, expired (`> 30s`), or reused tickets reject immediately with close code `4401` (`"Invalid or expired ticket"`).
  3. **Authoritative session re-check**: Query `device_sessions` in PostgreSQL once to confirm `session.user_id == ticket.user_id` and `session.status_at(now_utc) == "active"`. Release the DB session immediately before accepting the loop. Revoked/expired sessions reject with close code `4401`.
  4. **Registration & accept**: Register `ClientConnection` inside `InMemoryRealtimeBroker` indexed by `user_id` and `session_id`, accept the WebSocket, and emit `connected`.

---

## 2. Close Codes

| Code | Meaning | Client Behavior |
| --- | --- | --- |
| `1000` | Normal closure (explicit sign-out or tab unmount) | Do not reconnect |
| `4401` | Invalid/expired ticket, revoked session, password reset, or idle session expiry | Attempt at most **1** `refreshSessionSingleFlight()`. If refresh succeeds, reconnect with a fresh ticket; if refresh fails, clear auth session and redirect to `/login` (`INV-1`) |
| `4403` | Disallowed `Origin` (CSWSH rejected) | Stop reconnecting |
| `1006` / network drop | Transient disconnect (server restart, idle drop, brief network loss) | Automatic reconnect with bounded exponential backoff (`500ms -> 1s -> 2s -> 4s -> 8s -> 15s` cap, `±20%` jitter). Upon reconnect, quietly refetch `["conversations"]` and active `["messages", activeConversationId]` (`FR-006`) |

---

## 3. Versioned JSON Envelope (`v: 1`)

Every server-to-client and client-to-server message is a UTF-8 JSON object:

```json
{
  "v": 1,
  "type": "<event_type>",
  "event_id": "<uuid>",
  "occurred_at": "2026-12-26T12:15:00.123456Z",
  "payload": {}
}
```

Unknown event types or future `v` values MUST be safely ignored without crashing the client (`INV-7`). Message bodies inside payloads are NEVER written to structured server logs (`Constitution Technical Stack §Observability`).

---

## 4. Client-to-Server Messages (Active in `004`)

### 4.1 `ping` (Heartbeat)

Sent every `30s` while connected to keep the connection healthy across proxies without hitting PostgreSQL:

```json
{ "v": 1, "type": "ping" }
```

Malformed or oversized (`> 4096` bytes) client frames are ignored safely or close with `1003`/`1009`; `004` accepts no state-mutating client frames over WebSocket (all mutations go through typed REST APIs per Constitution Principle IV).

---

## 5. Server-to-Client Events (Active in `004`)

### 5.1 `connected`

Emitted once immediately after handshake succeeds:

```json
{
  "v": 1,
  "type": "connected",
  "event_id": "uuid",
  "occurred_at": "2026-12-26T12:15:00Z",
  "payload": {
    "server_time": "2026-12-26T12:15:00Z"
  }
}
```

*Client note*: On the first connection after sign-in, no extra refetch is triggered. On any subsequent automatic reconnect (`reconnectAttempt > 0`), receiving `connected` triggers a quiet background invalidation/refetch of `["conversations"]` (all cached filters) and the currently open conversation's `["messages", activeConversationId]` query (`FR-006`, `INV-2`).

### 5.2 `pong`

Immediate reply to `ping` (zero DB access):

```json
{
  "v": 1,
  "type": "pong",
  "event_id": "uuid",
  "occurred_at": "2026-12-26T12:15:30Z",
  "payload": {}
}
```

### 5.3 `message_created` (Targeted Per-Viewer Payload)

Published immediately after `POST /api/v1/conversations/{id}/messages` commits to PostgreSQL, targeted individually to **every** active session of **each** authorized participant (`sender` and `recipient` in DMs; all active members in future groups):

```json
{
  "v": 1,
  "type": "message_created",
  "event_id": "uuid",
  "occurred_at": "2026-12-26T12:15:00Z",
  "payload": {
    "conversation": {
      "id": "uuid",
      "type": "dm",
      "title": "Alice Vance",
      "partner": {
        "id": "uuid",
        "display_name": "Alice Vance",
        "username": "alice_v"
      },
      "created_at": "2026-12-26T10:00:00Z",
      "last_message_at": "2026-12-26T12:15:00Z",
      "effective_activity_at": "2026-12-26T12:15:00Z",
      "last_message_preview": "Hey! Are we still on for 5?",
      "last_message_sender_id": "uuid",
      "unread_count": 1,
      "first_unread_seq": 42,
      "last_read_seq": 41
    },
    "message": {
      "id": "uuid",
      "seq": 42,
      "conversation_id": "uuid",
      "sender_id": "uuid",
      "sender_display_name": "Alice Vance",
      "body": "Hey! Are we still on for 5?",
      "created_at": "2026-12-26T12:15:00Z"
    }
  }
}
```

*Client handling*:
- Deduplicate `message.id` inside `["messages", conversation.id]` cache before appending (handles REST `onSuccess` + WS `message_created` racing on the sender's tab seamlessly).
- Upsert and re-sort `conversation` to the top of `["conversations", "all"]`, `["conversations", "dm"]` (or `"groups"`), and insert/remove in `["conversations", "unread"]` strictly by `conversation.unread_count > 0`.
- For `last_message_preview`, client prepends `"You: "` when `conversation.type === "dm"` and `conversation.last_message_sender_id === currentUser.id`.
- If the conversation is open in this tab, `MessageFeed` derives new bottom arrivals directly from `items` growth (reusing its existing `prevLastItemIdRef` pattern with zero extra event-bus coupling, so WS delivery and quiet reconnect refetches behave identically):
  - When `distanceFromBottom <= 120` (even when `document.hidden === true`) and `!hasUnloadedUnreadAbove`: auto-scroll gently and immediately call `POST /api/v1/conversations/{id}/read` with `{ last_read_seq: message.seq }`.
  - When scrolled upward (`distanceFromBottom > 120`): keep `scrollTop` strictly unchanged, increment `pendingNewCount` on `"Jump to latest"`, and do **not** call `POST .../read`.

### 5.4 `read_state_updated` (Multi-Tab Sync for Viewer)

Published to all active sessions of `current_user.id` when `POST /api/v1/conversations/{id}/read` strictly advances `last_read_seq`:

```json
{
  "v": 1,
  "type": "read_state_updated",
  "event_id": "uuid",
  "occurred_at": "2026-12-26T12:15:05Z",
  "payload": {
    "conversation_id": "uuid",
    "last_read_seq": 42,
    "unread_count": 0,
    "first_unread_seq": null,
    "last_read_at": "2026-12-26T12:15:05Z"
  }
}
```

*Client handling*: Update `unread_count`, `first_unread_seq`, and `last_read_seq` in every cached `["conversations", filter]` query; when `unread_count === 0`, remove the conversation cleanly from `["conversations", "unread"]` across all active tabs of the viewer. Does **not** dismiss an already-rendered `"Unread messages"` divider inside an open visit (`FR-024`).

---

## 6. Extensible Cross-Sprint Seam Events (Defined & Verified via Unit/Integration Tests — NOT Emitted in `004` Production)

These event types establish the typed `v: 1` contract consumed by `007`, `008`, and `009` (`FR-004`, `FR-005`, `INV-7`). Production `004` code never emits synthetic edits, deletions, or group events; frontend event handlers recognize these shapes behind clean unit-tested reducer helpers without rendering unbuilt UI actions.

### 6.1 `message_edited` (`007-message-actions-and-search`)

```json
{
  "v": 1,
  "type": "message_edited",
  "event_id": "uuid",
  "occurred_at": "2026-12-26T12:16:00Z",
  "payload": {
    "conversation_id": "uuid",
    "message": {
      "id": "uuid",
      "seq": 42,
      "body": "Updated text",
      "edited_at": "2026-12-26T12:16:00Z"
    },
    "affected_reply_ids": ["uuid"],
    "updated_preview": "Updated text"
  }
}
```

### 6.2 `message_deleted` (`007-message-actions-and-search`)

```json
{
  "v": 1,
  "type": "message_deleted",
  "event_id": "uuid",
  "occurred_at": "2026-12-26T12:17:00Z",
  "payload": {
    "conversation_id": "uuid",
    "message_id": "uuid",
    "seq": 42,
    "deleted_placeholder": "This message was deleted",
    "affected_reply_ids": ["uuid"],
    "updated_preview": "This message was deleted"
  }
}
```

### 6.3 `group_updated` (`008-groups-creation-and-membership` & `009-groups-governance-and-departures`)

```json
{
  "v": 1,
  "type": "group_updated",
  "event_id": "uuid",
  "occurred_at": "2026-12-26T12:18:00Z",
  "payload": {
    "conversation_id": "uuid",
    "action": "renamed | member_added | member_removed | role_promoted | role_demoted | member_left",
    "group_name": "Design Team",
    "read_only_for_viewer": false,
    "system_notice": {
      "id": "uuid",
      "seq": 55,
      "text": "Alice renamed the group to Design Team",
      "created_at": "2026-12-26T12:18:00Z"
    },
    "effective_activity_at": "2026-12-26T12:18:00Z",
    "affected_user_ids": ["uuid"]
  }
}
```

---

## 7. Security & Resource Guarantees

- `post_revocation_events == 0`: Immediate in-process socket closure (`4401`) on logout, token-reuse revocation, and password reset; per-frame `now_utc >= conn.session_expires_at` expiry check before every `send_json`.
- `send_timeout_seconds = 5.0` per socket under `conn.send_lock`; slow/dead sockets are removed without delaying other participants.
- `existence_leakage == 0`: Broker dispatches exclusively to active connections whose `user_id` is in the server-computed authorized participant set.
- Zero Redis, zero DB polling loops, zero idle DB transactions during open WebSocket lifetime.
