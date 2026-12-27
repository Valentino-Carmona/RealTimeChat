# WebSocket Protocol Contract (Delta): Direct Message Hide and Clear

**Feature**: `005-dm-hide-and-clear` | **Date**: 2026-12-27 | **Protocol Version**: `v: 1`

Extends `specs/004-realtime-sidebar-and-navigation/contracts/websocket-protocol.md` with three strictly user-scoped **Personal DM Control Events**. Handshake authentication (`POST /api/v1/auth/ws-ticket`), `Origin` CSWSH validation, `30s` heartbeat, close codes (`4401`/`4403`), and reconnect quiet-refresh behavior remain unchanged.

---

## 1. Delivery Isolation Guarantee (`INV-1`, `INV-6`)

All three events below are published exclusively via `RealtimeBroker.publish_to_user(acting_user_id, envelope.to_dict())` **after** the PostgreSQL transaction commits. They MUST NEVER be delivered to the other DM participant.

---

## 2. New Server-to-Client Events (`v: 1`)

### 2.1 `dm_hidden`

Emitted when the acting user hides a direct message (`POST /api/v1/conversations/{id}/hide`).

```json
{
  "v": 1,
  "type": "dm_hidden",
  "event_id": "a1b2c3d4-0000-4000-8000-000000000001",
  "occurred_at": "2026-12-27T12:05:00Z",
  "payload": {
    "conversation_id": "550e8400-e29b-41d4-a716-446655440000"
  }
}
```

**Client Handling (`applyRealtimeServerEvent` + `useRealtimeControlStore`)**:
1. Remove `conversation_id` from all cached `["conversations", ...]` list queries (`all`, `dm`, `groups`, `unread`) and remove `["conversations", "detail", conversation_id]`.
2. Discard any unsent in-memory composer draft (`useDraftStore.getState().clearDraft(conversation_id)`).
3. Invoke `useRealtimeControlStore.getState().notifyConversationHidden(conversation_id)`: if `AppShell` has `activeConversationId === conversation_id`, immediately navigate to `/` (`replace: true, state: null`) without displaying `"That conversation is not available."`, reset the direct-link un-hide guard ref for `conversation_id`, and restore mobile focus to the list container (`FR-014`, `FR-018`).

---

### 2.2 `dm_unhidden`

Emitted when the acting user reopens a previously hidden direct message via search or direct link (`POST /api/v1/conversations/dm` transitioning `is_hidden: TRUE -> FALSE`).

```json
{
  "v": 1,
  "type": "dm_unhidden",
  "event_id": "a1b2c3d4-0000-4000-8000-000000000002",
  "occurred_at": "2026-12-27T12:05:05Z",
  "payload": {
    "conversation": {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "type": "dm",
      "title": "Jordan Lee",
      "partner": {
        "id": "660e8400-e29b-41d4-a716-446655440001",
        "display_name": "Jordan Lee",
        "username": "jordan_l"
      },
      "created_at": "2026-12-27T11:00:00Z",
      "last_message_at": "2026-12-27T11:50:00Z",
      "effective_activity_at": "2026-12-27T11:50:00Z",
      "last_message_preview": "See you soon",
      "last_message_sender_id": "660e8400-e29b-41d4-a716-446655440001",
      "unread_count": 3,
      "first_unread_seq": 8,
      "last_read_seq": 7
    }
  }
}
```

**Client Handling (`applyRealtimeServerEvent`)**:
1. Upsert `payload.conversation` (with `is_hidden: false` explicitly normalized in `toCachedSummary` for both `dm_unhidden` and `message_created`) into matching cached `["conversations", ...]` queries (`all`, `dm`, and `unread` when `unread_count > 0`) sorted by `(effective_activity_at DESC, id ASC)`.
2. Update `["conversations", "detail", conversation.id]` if present (ensuring `is_hidden: false`).
3. MUST NOT change the session's active open conversation or route (`FR-015`, `FR-018`).

---

### 2.3 `dm_cleared`

Emitted when the acting user confirms Clear on a direct message (`POST /api/v1/conversations/{id}/clear`).

```json
{
  "v": 1,
  "type": "dm_cleared",
  "event_id": "a1b2c3d4-0000-4000-8000-000000000003",
  "occurred_at": "2026-12-27T12:05:10Z",
  "payload": {
    "conversation_id": "550e8400-e29b-41d4-a716-446655440000",
    "cleared_at": "2026-12-27T12:05:10.123456Z",
    "cleared_before_seq": 10,
    "last_read_seq": 10,
    "unread_count": 0
  }
}
```

**Client Handling (`applyRealtimeServerEvent` + `useRealtimeControlStore`)**:
1. Update all cached `["conversations", ...]` queries for `conversation_id`:
   - `last_message_preview: null`
   - `last_message_sender_id: null`
   - `unread_count: 0`
   - `first_unread_seq: null`
   - `last_read_seq: payload.last_read_seq`
   - Keep `effective_activity_at` and `last_message_at` unchanged (no sidebar reorder).
   - Remove `conversation_id` from the `unread` filter cache.
2. Update `["messages", conversation_id]` cache: prune every cached message at or prior to the monotonic cutoff using `m.seq <= cleared_before_seq` as the primary authoritative bound (avoiding JS `Date.parse()` sub-millisecond truncation against PostgreSQL microsecond `TIMESTAMPTZ`), combined with microsecond-safe UTC string comparison when `cleared_before_seq === 0` or timestamps differ. If zero messages remain, set to a single empty page `{ items: [], has_more: false, next_cursor: null }`; otherwise preserve remaining post-clear messages with `has_more: false, next_cursor: null`.
3. Discard any unsent in-memory composer draft (`useDraftStore.getState().clearDraft(conversation_id)`).
4. Call `useRealtimeControlStore.getState().bumpClearGeneration(conversation_id)` so `AppShell` re-keys `MessageFeed` and immediately resets visit-scoped unread divider and `"Jump to latest"` state (`FR-006`, `INV-4`).

---

## 3. Interaction with Existing `message_created`

When partner `B` sends a message in a DM that user `A` hid:
- Backend resets `is_hidden = FALSE` for `A` inside the send transaction (`data-model.md` §3.5).
- Backend publishes standard `message_created` to `A` with the updated `ConversationSnapshotPayload` (new preview, timestamp, and cumulative `unread_count = prior_unread + 1`).
- Existing `applyMessageCreatedToConversationsCache` automatically upserts the DM at the top of `A`'s `all`, `dm`, and `unread` sidebar lists (`FR-016`, `INV-3`).
