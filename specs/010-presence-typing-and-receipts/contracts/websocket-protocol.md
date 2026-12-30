# WebSocket Protocol Contract: Presence, Typing Indicators, and Delivery/Read Receipts

**Feature**: `010-presence-typing-and-receipts`  
**Date**: 2026-12-30  
**Spec**: [../spec.md](../spec.md) · **Data Model**: [../data-model.md](../data-model.md)

Extends the `v: 1` JSON WebSocket envelope (`WS /api/v1/ws?ticket=...`) established in `004`–`009` using the existing `InMemoryRealtimeBroker`. All timestamps are UTC ISO-8601 (`Z`).

---

## 1. Additive Fields on Existing `v: 1` Payloads

- `ConversationSnapshotPayload` / `RealtimeConversationSummary`: optional `partner_presence?: { is_online: boolean; last_seen_at: string | null } | null` (`null` for groups and blocked DMs).
- `MessageItemPayload` / `RealtimeMessagePayload`: optional `receipt_status?: "sent" | "delivered" | "read" | null` (`null` for `system_notice` and deleted messages).

---

## 2. New Client-to-Server `v: 1` Frames

Sent over the authenticated `WS /api/v1/ws` socket (`MAX_CLIENT_FRAMES_PER_WINDOW` raised from `20` to `40` per `10.0s`; typing frames additionally rate-limited by `TYPING_SIGNAL_USER_RULE = 15 / 10s` with silent drop on excess):

### 2.1. `typing_start`

```json
{
  "v": 1,
  "type": "typing_start",
  "payload": {
    "conversation_id": "<uuid>"
  }
}
```

- **Server validation**: Must be a valid UUID where caller is an **active** participant (unblocked DM or active group member). If invalid, non-member, departed group member, or blocked DM (`is_blocked_between == true`), server silently ignores the frame with **zero** error frame and **zero** broadcast (`INV-1`, `INV-3`, `INV-5`).
- **Client cadence**: Sent on transition to non-empty typing, refreshed at most every `2.5s` while actively typing.
- **Server TTL**: Refreshes `5.0s` auto-expiration timer (`TYPING_TTL_SECONDS = 5.0`).

### 2.2. `typing_stop`

```json
{
  "v": 1,
  "type": "typing_stop",
  "payload": {
    "conversation_id": "<uuid>"
  }
}
```

- **Client cadence**: Sent immediately when composer draft becomes empty, on message send, on conversation switch, or after `3.5s` of local typing inactivity.
- **Server behavior**: Immediately removes caller from `InMemoryTypingTracker` for `conversation_id` and broadcasts `typing_updated` to remaining active participants.

---

## 3. New Server-to-Client `v: 1` Events

### 3.1. `presence_updated` (`US-14`, `FR-015`, `FR-016`, `INV-2`, `INV-3`)

Delivered strictly to currently connected DM partners of `user_id` when:
- `user_id` transitions `0 -> 1` active WS connections (`is_online: true, last_seen_at: null`),
- `user_id` transitions `1 -> 0` active WS connections (`is_online: false, last_seen_at: "<utc-iso>"`),
- a block is created between `user_id` and partner (`presence: null`, zero block-named fields), or
- a block is lifted with no reverse block active (`presence: { is_online, last_seen_at }`).

```json
{
  "v": 1,
  "type": "presence_updated",
  "event_id": "<uuid>",
  "occurred_at": "2026-12-30T14:05:00Z",
  "payload": {
    "user_id": "<uuid>",
    "presence": {
      "is_online": false,
      "last_seen_at": "2026-12-30T14:05:00Z"
    }
  }
}
```

- When presence is hidden due to a block in either direction, `"presence"` is `null`.

### 3.2. `typing_updated` (`US-36`, `FR-018`–`FR-022`, `INV-5`)

Delivered strictly to active participants of `conversation_id` (zero delivery to departed group members or across blocked DMs, except `typers: []` to clear an active indicator immediately upon block).

```json
{
  "v": 1,
  "type": "typing_updated",
  "event_id": "<uuid>",
  "occurred_at": "2026-12-30T14:05:10Z",
  "payload": {
    "conversation_id": "<uuid>",
    "typers": [
      {
        "user_id": "<uuid>",
        "display_name": "Alex"
      }
    ]
  }
}
```

- `typers` is deterministically ordered by `(started_at_utc ASC, user_id ASC)` (`A-003`).
- Clients strictly filter out `currentUserId` before formatting (`"[Name] is typing..."`, `"[Name 1] and [Name 2] are typing..."`, `"Several people are typing..."`).

### 3.3. `message_receipt_updated` (`US-37`, `US-38`, `FR-003`, `FR-005`, `FR-007`–`FR-009`, `FR-012`)

Delivered strictly to the message sender (`message.sender_id`, while active in the conversation) whenever:
- one or more of the sender's messages advance monotonically (`sent -> delivered`, `sent -> read`, `delivered -> read`), OR
- in a group, an eligible active member reads a message or departs/is removed (even if aggregate `receipt_status` remains `"delivered"`), so any open **Message details** panel refreshes live without reload.

```json
{
  "v": 1,
  "type": "message_receipt_updated",
  "event_id": "<uuid>",
  "occurred_at": "2026-12-30T14:05:12Z",
  "payload": {
    "conversation_id": "<uuid>",
    "updates": [
      {
        "message_id": "<uuid>",
        "seq": 42,
        "receipt_status": "read"
      }
    ]
  }
}
```

---

## 4. Client Cache & Store Reconciliation

1. **`presence_updated`**: Update `usePresenceTypingStore.setPresence(payload.user_id, payload.presence)` and patch matching DM entries in `["conversations", *]` and `["conversations", "detail", *]` so DM headers update live without reload.
2. **`typing_updated`**: Update `usePresenceTypingStore.setTypers(payload.conversation_id, payload.typers.filter(t => t.user_id !== currentUserId))`.
3. **`message_created`**: Remove `payload.message.sender_id` from `usePresenceTypingStore` typers for `payload.conversation.id` in the same frame that inserts the message (so the ephemeral typing bubble is replaced in place by the sent message per `FR-022`).
4. **`message_receipt_updated`**:
   - Surgically update `receipt_status` (enforcing client-side monotonicity `sent < delivered < read`) for matching `message_id`s in `["messages", payload.conversation_id]`.
   - For each affected `message_id` that currently has a cached/active `["message-details", payload.conversation_id, message_id]` query, invalidate that query so an open `MessageDetailsDrawer` updates live without reload (`FR-012`).
5. **`message_deleted` / `group_updated` (`member_removed`, `member_left`)**:
   - On `message_deleted`: set `receipt_status = null` in `["messages", conversation_id]` and notify `useRealtimeControlStore` if `MessageDetailsDrawer` is open for `message_id` so it closes cleanly or displays `"This message was deleted"` (`FR-013`).
   - On `group_updated` with `read_only_for_viewer == true`: clear typing state for `conversation_id` and close `MessageDetailsDrawer` if open.
   - On `group_updated` (`member_removed` / `member_left`, `read_only_for_viewer == false`): invalidate any active `["message-details", conversation_id]` queries so departed members disappear live from open drawers (`FR-012`).
6. **WS reconnect (`connected` after `hasConnectedOnce`)**: Clear stale ephemeral typing state in `usePresenceTypingStore` and invalidate `["conversations"]`, `["messages", activeConversationId]`, and active `["message-details"]` queries so any presence or receipt transitions missed during disconnect catch up automatically.
