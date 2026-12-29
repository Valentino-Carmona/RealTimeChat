# WebSocket Protocol Contract: Groups Creation and Membership

**Feature**: `008-groups-creation-and-membership`  
**Date**: 2026-12-29  
**Endpoint**: `WS /api/v1/ws?ticket=<single-use-ticket>` (protocol version `v: 1`, unchanged from `004`)

All group real-time events follow the standard `v: 1` envelope (`{ v: 1, type, event_id, occurred_at, payload }`) and are published strictly via `RealtimeBroker.publish_to_user(viewer_id, ...)` to **current active members** (`conversation_members.status = 'active'`) only (`FR-019`, `INV-9`). Former members in Sprint 7 (`009`) are automatically excluded.

---

## 1. Additive Changes to Existing Payloads

### 1.1. `ConversationSnapshotPayload` (used in `message_created`, `dm_unhidden`, `group_created`, `group_members_added`)

- `partner`: now `PartnerPayload | None` (always populated for `type = "dm"`, `null` for `type = "group"` — already typed as `DirectoryUserEntry | null` in `frontend/src/features/realtime/types.ts`).
- Additive optional fields (default `None` for DMs):
  - `group_description: str | None = None`
  - `active_member_count: int | None = None`
  - `viewer_role: Literal["admin", "member"] | None = None`
  - `last_message_sender_display_name: str | None = None`
  - `last_message_kind: Literal["user_message", "system_notice"] | None = None`

### 1.2. `MessageItemPayload` (used in `message_created`, `group_created`, `group_updated`, `group_members_added`)

- Additive fields (backward-compatible defaults):
  - `kind: Literal["user_message", "system_notice"] = "user_message"`
  - `system_notice_type: str | None = None`

### 1.3. `message_created` in Groups

- Delivered to every current active member of the group (`status = 'active'`), regardless of any `user_blocks` between group members (`INV-7`).
- Per-viewer `quoted_message` visibility checks BOTH `cleared_at` (DMs) and `joined_after_seq`/`joined_at` (groups) so newly added members receive `is_visible_to_viewer: false` and `body_snippet: null` whenever a post-join reply quotes a pre-join original (`INV-5`).

---

## 2. Group Real-Time Events (`v: 1`)

### 2.1. `group_created`

- **Trigger**: `POST /api/v1/conversations/groups` commits.
- **Recipients**: Every initial active member (creator + all selected initial members).
- **Payload**:
  ```json
  {
    "conversation": { "...per-viewer ConversationSnapshotPayload (type='group', viewer_role='admin'|'member')..." },
    "system_notice": { "...MessageItemPayload (kind='system_notice', system_notice_type='group_created')..." }
  }
  ```
- **Client Cache Reconciliation**:
  1. Upsert `conversation` into all matching cached `["conversations", filter]` lists (`all` and `groups`; NOT `dm`; NOT `unread` since `unread_count == 0`), sorting by `(effective_activity_at DESC, id ASC)`.
  2. Seed `["messages", conversation.id]` if already initialized (deduplicated by `id`).

---

### 2.2. `group_updated` *(activated from `004` seam)*

- **Trigger**: `PATCH /api/v1/conversations/{id}/group` commits a rename and/or description update.
- **Recipients**: Every current active member (`status = 'active'`).
- **Payload**:
  ```json
  {
    "conversation_id": "<group-uuid>",
    "action": "renamed",
    "group_name": "Algorithms Study",
    "group_description": "Weekly problem-solving sessions",
    "read_only_for_viewer": false,
    "system_notice": {
      "id": "<notice-uuid>",
      "seq": 55,
      "conversation_id": "<group-uuid>",
      "kind": "system_notice",
      "system_notice_type": "group_renamed",
      "sender_id": "<admin-uuid>",
      "sender_display_name": "Elena",
      "body": "Elena renamed the group to Algorithms Study",
      "created_at": "2026-12-29T10:10:00Z",
      "edited_at": null,
      "is_deleted": false,
      "deleted_at": null,
      "quoted_message": null
    },
    "effective_activity_at": "2026-12-29T10:10:00Z",
    "affected_user_ids": ["<admin-uuid>"]
  }
  ```
  - `action`: `"renamed"` (name changed, with or without description change) or `"description_updated"` (description changed only; `system_notice` is `null` and `effective_activity_at` is unchanged). Sprint 7 actions (`"member_removed"`, `"role_promoted"`, `"role_demoted"`, `"member_left"`) remain valid on the `GroupAction` literal union.
  - **Backward compatibility with `004` seam tests**: On the backend (`events.py`), `GroupUpdatedPayload.group_description: str | None = None` defaults to `None` and `system_notice: MessageItemPayload | SystemNoticePayload | None = None` accepts both the full `MessageItemPayload` emitted by `008` and the legacy `004` `SystemNoticePayload` (`{ id, seq, text, created_at }`). On the frontend (`realtime/types.ts` and `event-handlers.ts`), `group_description?: string | null` is optional and `system_notice: RealtimeMessagePayload | GroupSystemNotice | null` supports both shapes so all existing `004` seam tests (`test_realtime_events.py`, `test_realtime_ws.py`, `realtime-event-handlers.test.ts`) pass untouched.
- **Client Cache Reconciliation**:
  1. Update `title` (`group_name`) and `group_description` in all cached `["conversations", ...]` entries and `["conversations", "detail", conversation_id]`.
  2. Update `name` and `description` in cached `["group-detail", conversation_id]` so any open `GroupDetailsDrawer` reflects the change live without reload (`FR-018`).
  3. If `system_notice !== null` (`action === "renamed"`):
     - Update `last_message_preview = system_notice.body`, `last_message_kind = "system_notice"`, `last_message_is_deleted = false`, `last_message_at = system_notice.created_at`, `effective_activity_at = payload.effective_activity_at`, and re-sort sidebar lists to move the group to the top. Do NOT increment `unread_count` (`INV-8`).
     - Append `system_notice` to `["messages", conversation_id]` (deduplicated by `id`).
  4. If `system_notice === null` (`action === "description_updated"`):
     - Do NOT alter `effective_activity_at`, `last_message_preview`, or sidebar ordering (`FR-008`, Clarification Q5).
  5. Invalidate `["combinedSearch"]` if `action === "renamed"` so sidebar search immediately matches the new group name (`FR-007`).

---

### 2.3. `group_members_added`

- **Trigger**: `POST /api/v1/conversations/{id}/members` commits.
- **Recipients**: Every current active member (`status = 'active'`), including both existing members and newly added members.
- **Payload**:
  ```json
  {
    "conversation": { "...per-viewer ConversationSnapshotPayload..." },
    "active_member_count": 4,
    "added_members": [
      {
        "id": "<new-member-uuid>",
        "display_name": "Lucia",
        "username": "lucia",
        "role": "member",
        "joined_at": "2026-12-29T10:05:00Z"
      }
    ],
    "system_notices": [
      {
        "id": "<notice-uuid>",
        "seq": 51,
        "conversation_id": "<group-uuid>",
        "kind": "system_notice",
        "system_notice_type": "member_added",
        "sender_id": "<admin-uuid>",
        "sender_display_name": "Elena",
        "body": "Elena added Lucia",
        "created_at": "2026-12-29T10:05:00Z",
        "edited_at": null,
        "is_deleted": false,
        "deleted_at": null,
        "quoted_message": null
      }
    ],
    "effective_activity_at": "2026-12-29T10:05:00Z"
  }
  ```
- **Client Cache Reconciliation**:
  1. Upsert `conversation` into matching `["conversations", filter]` caches (`all` and `groups`, plus `unread` only if `conversation.unread_count > 0`) and `["conversations", "detail", conversation.id]`, re-sorting by `(effective_activity_at DESC, id ASC)`. This automatically adds the group live to every newly added member's unified sidebar without reload (`FR-013`).
  2. Append each notice in `system_notices` (in chronological order, deduplicated by `id`) to `["messages", conversation.id]` if loaded. System notices do NOT increment `unread_count` (`INV-8`).
  3. If `["group-detail", conversation.id]` is cached (e.g., `GroupDetailsDrawer` is open): merge `added_members` (deduplicated by `id`), re-sort deterministically (Admins first, then Regular Members, alphabetically by `display_name.toLowerCase()`, `username.toLowerCase()`, `id`), and set `active_member_count = payload.active_member_count` (`FR-018`).

---

## 3. Reconnect Behavior

On WebSocket reconnect (`use-realtime-sync.ts`), invalidate `["group-detail"]` alongside existing `["conversations"]`, `["messages"]`, and `["blocks"]` queries so any missed group metadata or membership changes converge automatically.
