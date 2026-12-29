# WebSocket Protocol Contract: Groups Governance and Departures

**Feature**: `009-groups-governance-and-departures`  
**Date**: 2026-12-29  
**Spec**: [spec.md](spec.md) · **Data Model**: [../data-model.md](../data-model.md)

Extends the `v: 1` JSON WebSocket envelope (`WS /api/v1/ws?ticket=...`) established in `004`–`008` using the existing `InMemoryRealtimeBroker.publish_to_user`. All timestamps are UTC ISO-8601 (`Z`).

---

## 1. Additive Snapshot Field (`ConversationSnapshotPayload`)

Add one optional backward-compatible field to `ConversationSnapshotPayload` / `RealtimeConversationSummary`:
- `membership_status?: "active" | "left" | "removed" | null` (`null` for DMs; `"active"` / `"left"` / `"removed"` for groups).

---

## 2. Extended & New `v: 1` Server Events

### 2.1. `group_updated` *(extended for `member_removed`, `member_left`, `role_promoted`, `role_demoted`)*

Adds optional fields to `GroupUpdatedPayload` (preserving 100% compatibility with `008` `renamed` and `description_updated`):
- `active_member_count?: int | null` (`null` when `read_only_for_viewer == true`)
- `viewer_role?: "admin" | "member" | null` (viewer-specific role after mutation; `null` when `read_only_for_viewer == true`)
- `membership_status?: "active" | "left" | "removed" | null`

**Recipient Scoping & Exact Payloads**:

1. **Member Removed (`DELETE .../members/{target_id}`)**:
   - **To each remaining active member**:
     ```json
     {
       "v": 1,
       "type": "group_updated",
       "event_id": "<uuid>",
       "occurred_at": "2026-12-29T12:10:00Z",
       "payload": {
         "conversation_id": "<uuid>",
         "action": "member_removed",
         "group_name": "Engineering",
         "group_description": null,
         "read_only_for_viewer": false,
         "active_member_count": 2,
         "viewer_role": "admin",
         "membership_status": "active",
         "system_notice": { "...": "MessageItemPayload (member_removed)" },
         "effective_activity_at": "2026-12-29T12:10:00Z",
         "affected_user_ids": ["<removed-user-id>"]
       }
     }
     ```
   - **To the removed member (final event ever delivered for this group unless re-added)**:
     - Same `action: "member_removed"`, `group_name` = frozen snapshot, `read_only_for_viewer: true`, `active_member_count: null`, `viewer_role: null`, `membership_status: "removed"`, `system_notice` = their own `member_removed` notice.
     - Zero subsequent `message_created`, `message_edited`, `message_deleted`, `group_updated`, or `group_members_added` events are ever delivered to them while departed (`post_departure_live_updates == 0`).

2. **Voluntary Departure (`POST .../leave`)**:
   - **To the leaving member (all active tabs/devices)**:
     - Single `group_updated` with `action: "member_left"`, `group_name` = frozen snapshot, `read_only_for_viewer: true`, `active_member_count: null`, `viewer_role: null`, `membership_status: "left"`, `system_notice` = their own `member_left` notice, `affected_user_ids: ["<leaver-id>"]`.
     - Strictly excludes any automatic `Admin` promotion event or notice.
   - **To each remaining active member**:
     - First: `group_updated` with `action: "member_left"`, `read_only_for_viewer: false`, `active_member_count: N`, `viewer_role` = viewer's current role, `membership_status: "active"`, `system_notice` = `member_left` notice, `affected_user_ids: ["<leaver-id>"]`.
     - Second (ONLY if automatic Admin succession occurred): `group_updated` with `action: "role_promoted"`, `read_only_for_viewer: false`, `active_member_count: N`, `viewer_role` = `"admin"` for the promoted successor (and unchanged for others), `membership_status: "active"`, `system_notice` = automatic `member_promoted` notice (`"{Successor} became Admin"`), `affected_user_ids: ["<successor-id>"]`.

3. **Manual Promote or Demote (`PATCH .../members/{target_id}/role`)**:
   - **To each active member only** (0 events to departed members):
     - `group_updated` with `action: "role_promoted"` or `"role_demoted"`, `read_only_for_viewer: false`, `active_member_count: N`, `viewer_role` = viewer's current role after mutation, `membership_status: "active"`, `system_notice` = `member_promoted` or `member_demoted` notice, `affected_user_ids: ["<target-id>"]`.

---

### 2.2. `group_sidebar_removed` *(new `v: 1` event, user-scoped)*

Published strictly to `current_user_id` via `publish_to_user` upon `POST /api/v1/conversations/{id}/remove-from-sidebar` (zero events to any other user).

```json
{
  "v": 1,
  "type": "group_sidebar_removed",
  "event_id": "<uuid>",
  "occurred_at": "2026-12-29T12:20:00Z",
  "payload": {
    "conversation_id": "<uuid>"
  }
}
```

---

### 2.3. `group_members_added` *(extended re-addition convergence)*

When an `Admin` re-adds a former member via `POST /api/v1/conversations/{id}/members`:
- Broadcast to all current active members (including the re-added user) using the existing `group_members_added` payload, where `conversation` carries `membership_status: "active"`, `viewer_role: "member"`, `can_modify_messages: true`, `title: <current live group_name>`, `active_member_count: N`, and authoritative `unread_count`.
- On the re-added user's client, transitioning a cached conversation from departed (`"left" | "removed"`) or absent to `"active"` upserts the sidebar row and invalidates `["messages", conversation_id]` and `["message-search", conversation_id]` so the feed refreshes strictly with the server's non-discarded intervals plus the new re-addition notice (guaranteeing zero absence-gap or discarded-history artifacts).

---

## 3. Client Cache Reconciliation (`frontend/src/features/realtime/event-handlers.ts`)

1. **`group_updated` when `read_only_for_viewer == true`** (`member_removed` / `member_left` for the departing/removed user):
   - Append `system_notice` to `["messages", conversation_id]` (deduplicated by `id`).
   - Update all cached `["conversations", *]` and `["conversations", "detail", conversation_id]` entries: set `membership_status = payload.membership_status`, `can_modify_messages = false`, `active_member_count = null`, `viewer_role = null`, `title = payload.group_name`, `effective_activity_at = payload.effective_activity_at`, `last_message_preview = payload.system_notice.body`, `last_message_kind = "system_notice"`, **preserving `unread_count` untouched**.
   - Discard unsent draft & reply target via `useDraftStore.getState().clearDraft(conversation_id)` and `clearReplyTarget(conversation_id)`.
   - Remove `["group-detail", conversation_id]` cache and signal open `GroupDetailsDrawer` to close immediately.
2. **`group_updated` when `read_only_for_viewer == false`** (`member_removed` / `member_left` / `role_promoted` / `role_demoted` for remaining active members):
   - Append `system_notice` to `["messages", conversation_id]` (deduplicated by `id`).
   - Update `["conversations", *]` and `["conversations", "detail", conversation_id]` (`active_member_count`, `viewer_role`, `effective_activity_at`, `last_message_preview`, `last_message_kind = "system_notice"`, re-sorting by `effective_activity_at DESC, id ASC`, without modifying `unread_count`).
   - Invalidate `["group-detail", conversation_id]` so open `GroupDetailsDrawer` refreshes member list, roles, and Admin controls immediately without reload.
3. **`group_sidebar_removed`**:
   - Mirror `dm_hidden`: remove `conversation_id` from `["conversations", *]`, `["conversations", "detail", conversation_id]`, `["messages", conversation_id]`, and `["message-search", conversation_id]`; invalidate `["combinedSearch"]`; clear draft & reply target; notify `useRealtimeControlStore` so if `conversation_id` is currently open, `AppShell` navigates cleanly to `/` (`replace: true, state: null`) without displaying `"That conversation is not available."`.
4. **Post-departure isolation on `message_created`, `message_edited`, `message_deleted`**:
   - Backend queries active members only (`status = 'active'`), guaranteeing `0` post-departure events are published to departed users.
   - On `message_created` with `quoted_message`, backend evaluates `is_message_row_visible_to_viewer` against each active viewer's `visibility_intervals`, suppressing `body_snippet` (`is_visible_to_viewer: false`) if the quoted original lies in an absence gap or discarded interval.
