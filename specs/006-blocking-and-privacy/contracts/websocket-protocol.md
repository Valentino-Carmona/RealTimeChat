# WebSocket Protocol Contract (Delta): Blocking and Privacy

**Feature**: `006-blocking-and-privacy` | **Date**: 2026-12-27 | **Protocol Version**: `v: 1`

Extends `specs/004-realtime-sidebar-and-navigation/contracts/websocket-protocol.md` and `specs/005-dm-hide-and-clear/contracts/websocket-protocol.md` with two strictly acting-user-scoped **Personal Block State Events**. Handshake authentication, `Origin` CSWSH validation, `30s` heartbeat, close codes (`4401`/`4403`), and reconnect quiet-refresh behavior remain unchanged.

---

## 1. Strict Discretion & Delivery Isolation Guarantee (`INV-2`, `INV-9`)

Both events below are published exclusively via `RealtimeBroker.publish_to_user(acting_user_id, envelope.to_dict())` **after** the PostgreSQL transaction commits, and **only** when state actually transitioned (`changed == True`). They MUST NEVER be delivered to the blocked or unblocked user (`block_state_realtime_events_to(B) == 0`).

---

## 2. New Server-to-Client Events (`v: 1`)

### 2.1 `user_blocked`

Emitted when the acting user blocks another user (`PUT /api/v1/blocks/{user_id}` transitioning unblocked -> blocked).

```json
{
  "v": 1,
  "type": "user_blocked",
  "event_id": "b1c2d3e4-0000-4000-8000-000000000001",
  "occurred_at": "2026-12-27T12:10:00Z",
  "payload": {
    "blocked_user": {
      "id": "660e8400-e29b-41d4-a716-446655440001",
      "display_name": "Samantha",
      "username": "sam_dev",
      "blocked_at": "2026-12-27T12:10:00.123456Z"
    }
  }
}
```

**Client Handling (`applyRealtimeServerEvent`)**:
1. Update `["blocks"]` TanStack Query cache (if present): prepend `payload.blocked_user` (deduplicated by `id`).
2. Update all cached `["conversations", ...]` list queries and `["conversations", "detail", ...]` entries where `partner.id === payload.blocked_user.id`:
   - Set `is_blocked_by_me: true`.
   - Leave `last_message_preview`, `last_message_sender_id`, `effective_activity_at`, `last_message_at`, `unread_count`, `first_unread_seq`, `last_read_seq`, and `is_hidden` 100% untouched (`INV-3`, `INV-5`).
   - For every matching `conversation.id`, discard any unsent in-memory composer draft (`useDraftStore.getState().clearDraft(conversation.id)`) (`INV-8`, `FR-006`).

---

### 2.2 `user_unblocked`

Emitted when the acting user unblocks another user (`DELETE /api/v1/blocks/{user_id}` transitioning blocked -> unblocked).

```json
{
  "v": 1,
  "type": "user_unblocked",
  "event_id": "b1c2d3e4-0000-4000-8000-000000000002",
  "occurred_at": "2026-12-27T12:15:00Z",
  "payload": {
    "unblocked_user_id": "660e8400-e29b-41d4-a716-446655440001"
  }
}
```

**Client Handling (`applyRealtimeServerEvent`)**:
1. Update `["blocks"]` TanStack Query cache (if present): remove any entry where `id === payload.unblocked_user_id`.
2. Update all cached `["conversations", ...]` list queries and `["conversations", "detail", ...]` entries where `partner.id === payload.unblocked_user_id`:
   - Set `is_blocked_by_me: false`.
   - Leave all other conversation fields untouched (`INV-5`).

---

## 3. Interaction with `message_created` During Active Block (`INV-2`, `INV-3`)

When user `B` sends a DM to user `A` while `blocks(A, B) == true` and `blocks(B, A) == false`:
- Backend publishes `message_created` **strictly to `B`** (`RealtimeBroker.publish_to_user(B, ...)`), with `B`'s updated `ConversationSnapshotPayload` (including `B`'s new `last_message_preview` and `B`'s updated `effective_activity_at` from `cm_B.last_isolated_message_at`).
- Backend emits **`0` events to `A`**. `A`'s sidebar, unread count, hidden status, and open conversation feed receive zero updates.
- `ConversationSnapshotPayload` in `message_created` and `dm_unhidden` preserves `is_blocked_by_me` (default `false`; never exposes `is_blocked_by_partner`).
