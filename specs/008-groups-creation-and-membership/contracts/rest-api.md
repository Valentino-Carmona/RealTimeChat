# REST API Contract: Groups Creation and Membership

**Feature**: `008-groups-creation-and-membership`  
**Date**: 2026-12-29  
**Base Path**: `/api/v1`  
**Auth**: Bearer Access JWT (`Authorization: Bearer <token>`) validated against active `device_sessions` via `get_current_user`.  
**Headers**: `Cache-Control: no-store` and `Pragma: no-cache` already apply to all `/api/v1/conversations*` and `/api/v1/search*` routes.  
**Error Envelope**: Standard `{ "error": { "code": string, "message": string, "field_errors"?: Record<string, string[]> } }`.

---

## 1. New Endpoints

### 1.1. `POST /api/v1/conversations/groups` — Create a New Group (`US-15`, `US-07`)

Creates a new multi-person group conversation with the signed-in user as `Admin` and 1 to 99 other distinct registered users as `Regular Member`, recording the initial `group_created` centered system notice.

- **Rate Limit**: `GROUP_CREATE_USER_RULE` (`10` requests / `60` seconds per `user_id`; key `group_create:user:{user_id}`)
- **Request Body** (`extra="forbid"`):
  ```json
  {
    "name": "Study Group",
    "description": "Algorithms and data structures",
    "member_ids": ["<uuid-1>", "<uuid-2>"]
  }
  ```
  - `name`: required string; trimmed `1..100` Unicode code points, strictly single-line plain text (no line breaks, control, or invisible characters; preserves consecutive internal spaces).
  - `description`: optional string or `null`; trimmed `0..500` Unicode code points, multi-line plain text allowed (rejects non-printing control/invisible characters; empty/whitespace-only normalizes to `null`).
  - `member_ids`: required array of UUID strings; deduplicated; creator cannot be included; must resolve to `1..99` distinct other users (`2..100` total participants including creator).
- **Success Response** — `201 Created`:
  ```json
  {
    "conversation": {
      "id": "<group-uuid>",
      "type": "group",
      "title": "Study Group",
      "partner": null,
      "created_at": "2026-12-29T10:00:00Z",
      "last_message_at": "2026-12-29T10:00:00Z",
      "effective_activity_at": "2026-12-29T10:00:00Z",
      "last_message_preview": "Elena created the group",
      "last_message_sender_id": "<creator-uuid>",
      "last_message_sender_display_name": "Elena",
      "last_message_kind": "system_notice",
      "unread_count": 0,
      "first_unread_seq": null,
      "last_read_seq": null,
      "is_hidden": false,
      "is_blocked_by_me": false,
      "last_message_is_deleted": false,
      "can_modify_messages": true,
      "group_description": "Algorithms and data structures",
      "active_member_count": 3,
      "viewer_role": "admin"
    },
    "group": {
      "id": "<group-uuid>",
      "name": "Study Group",
      "description": "Algorithms and data structures",
      "created_at": "2026-12-29T10:00:00Z",
      "active_member_count": 3,
      "max_members": 100,
      "viewer_role": "admin",
      "members": [
        {
          "id": "<creator-uuid>",
          "display_name": "Elena",
          "username": "elena",
          "role": "admin",
          "joined_at": "2026-12-29T10:00:00Z"
        }
      ]
    },
    "system_notice": {
      "id": "<notice-uuid>",
      "seq": 42,
      "conversation_id": "<group-uuid>",
      "kind": "system_notice",
      "system_notice_type": "group_created",
      "sender_id": "<creator-uuid>",
      "sender_display_name": "Elena",
      "body": "Elena created the group",
      "created_at": "2026-12-29T10:00:00Z",
      "edited_at": null,
      "is_deleted": false,
      "deleted_at": null,
      "quoted_message": null
    }
  }
  ```
- **Error Responses**:
  - `401 session_invalid`: missing, expired, or revoked session.
  - `422 validation_error`: invalid `name` (`field_errors.name`), invalid `description` (`field_errors.description`), or invalid participant count `< 2` / `> 100` / self-selection (`field_errors.member_ids`, e.g., `"A group requires between 2 and 100 participants."`).
  - `400 group_invalid_members`: one or more `member_ids` are malformed or do not correspond to existing registered users (`"One or more selected users could not be found."`).
  - `403 group_member_not_allowed`: at least one selected user has blocked the creator (`blocks(t, creator) == true`). Atomic rejection (0 groups created). Discreet neutral message: `"Some selected users cannot be added to this group."` (never reveals which user blocked the creator).
  - `429 rate_limited`: includes `Retry-After` header.

---

### 1.2. `GET /api/v1/conversations/{conversation_id}/group` — Inspect Group Details & Member List (`US-22`)

Returns authoritative group metadata and the deterministically sorted active member list (Admins first, then Regular Members, alphabetically by `lower(display_name), username_normalized, id`).

- **Success Response** — `200 OK`:
  ```json
  {
    "id": "<group-uuid>",
    "name": "Study Group",
    "description": "Algorithms and data structures",
    "created_at": "2026-12-29T10:00:00Z",
    "active_member_count": 3,
    "max_members": 100,
    "viewer_role": "admin",
    "members": [
      {
        "id": "<creator-uuid>",
        "display_name": "Elena",
        "username": "elena",
        "role": "admin",
        "joined_at": "2026-12-29T10:00:00Z"
      },
      {
        "id": "<member-uuid>",
        "display_name": "Lucia",
        "username": "lucia",
        "role": "member",
        "joined_at": "2026-12-29T10:00:00Z"
      }
    ]
  }
  ```
- **Error Responses**:
  - `401 session_invalid`: missing, expired, or revoked session.
  - `404 conversation_unavailable` (`"That conversation is not available."`): malformed ID, non-existent ID, DM conversation ID, or caller is not an authorized member (`existence_leakage == 0`).

---

### 1.3. `PATCH /api/v1/conversations/{conversation_id}/group` — Edit Group Name and Description (`US-16`)

Admin-only mutation updating the group's name and/or optional description.

- **Rate Limit**: `GROUP_UPDATE_USER_RULE` (`20` requests / `60` seconds per `user_id`; key `group_update:user:{user_id}`)
- **Request Body** (`extra="forbid"`):
  ```json
  {
    "name": "Algorithms Study",
    "description": "Weekly problem-solving sessions"
  }
  ```
  - `name`: required string; validated by `INV-2` (`1..100` trimmed single-line plain text).
  - `description`: optional string or `null`; validated by `INV-2` (`0..500` trimmed multi-line plain text). Omitting `"description"` from the JSON payload preserves the existing description (checked via `model_fields_set`), whereas passing `"description": null` or `""` (or whitespace-only) clears it to `null`.
- **Behavior**:
  - Trimmed `name` changed -> updates `group_name` (and `group_description`), emits 1 `group_renamed` system notice, updates `last_message_at`, broadcasts `group_updated` (`action: "renamed"`).
  - Trimmed `name` unchanged & `description` changed -> updates `group_description` only, emits NO system notice, leaves `last_message_at` and sidebar ordering unchanged, broadcasts `group_updated` (`action: "description_updated"`, `system_notice: null`).
  - Neither changed -> no-op `200 OK`, 0 notices, 0 WS events.
- **Success Response** — `200 OK`:
  ```json
  {
    "group": { "...GroupDetailResponse..." },
    "renamed": true,
    "description_changed": true,
    "system_notice": { "...MessageItemResponse or null..." }
  }
  ```
- **Error Responses**:
  - `401 session_invalid`
  - `404 conversation_unavailable`: non-member, non-existent, or DM ID.
  - `403 group_admin_required` (`"Only group Admins can perform this action."`): caller is an active `Regular Member` (or departed/read-only member).
  - `422 validation_error`: invalid name or description; previous values stay completely intact.
  - `429 rate_limited`: includes `Retry-After` header.

---

### 1.4. `POST /api/v1/conversations/{conversation_id}/members` — Add Members to a Group (`US-17`, `US-07`)

Admin-only atomic addition of 1 or more registered users as `Regular Member` with WhatsApp-style post-join visibility boundary (`joined_after_seq`) and one `member_added` system notice per added member.

- **Rate Limit**: `GROUP_MEMBERS_ADD_USER_RULE` (`20` requests / `60` seconds per `user_id`; key `group_members_add:user:{user_id}`)
- **Request Body** (`extra="forbid"`):
  ```json
  {
    "user_ids": ["<user-uuid-1>", "<user-uuid-2>"]
  }
  ```
  - `user_ids`: non-empty array (`1..99` distinct UUID strings).
- **Success Response** — `200 OK`:
  ```json
  {
    "group": { "...updated GroupDetailResponse..." },
    "added_members": [
      {
        "id": "<user-uuid-1>",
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
    ]
  }
  ```
- **Error Responses**:
  - `401 session_invalid`
  - `404 conversation_unavailable`: non-member, non-existent, or DM ID.
  - `403 group_admin_required` (`"Only group Admins can perform this action."`): caller is `Regular Member`.
  - `400 group_invalid_members`: malformed or non-existent user ID.
  - `409 group_member_already_exists` (`"One or more selected users are already members of this group."`): any target is already an active member (including concurrent duplicate addition).
  - `409 group_member_limit_reached` (`"This group has reached its 100-member limit."`): `active_member_count + len(target_ids) > 100` (enforced atomically under `conversations` row lock).
  - `403 group_member_not_allowed` (`"Some selected users cannot be added to this group."`): atomic rejection when any target has blocked the acting Admin (`blocks(t, actor) == true`). Zero members added, zero notices created.
  - `422 validation_error`: empty `user_ids` list.
  - `429 rate_limited`: includes `Retry-After` header.

---

## 2. Backward-Compatible Extensions to Existing Endpoints

| Endpoint | Delta for `008-groups-creation-and-membership` | Backward Compatibility |
| --- | --- | --- |
| `GET /api/v1/conversations` | Returns both DMs and active groups in unified `effective_activity_at DESC, id ASC` order. `filter=groups` returns active groups; `filter=all` and `filter=unread` include groups. `partner` is `null` for `type="group"` (always non-null for `type="dm"`). Additive optional fields on `ConversationSummaryResponse`: `group_description`, `active_member_count`, `viewer_role`, `last_message_sender_display_name`, `last_message_kind`. `unread_count` counts `kind='user_message'` only. | 100% additive; all DM responses keep identical fields and non-null `partner`. |
| `GET /api/v1/conversations/{id}` | Supports both DMs and active groups (`404 conversation_unavailable` for non-members). | 100% additive. |
| `GET /api/v1/search` | `conversations` section matches DM partner `display_name`/`username` AND active group `group_name` (when query does not start with `@`). `users` section unchanged. | 100% additive. |
| `POST /api/v1/conversations/{id}/read` | Works identically for groups; `unread_count` / `first_unread_seq` count `kind='user_message'` only and respect `joined_after_seq`. | 100% backward-compatible. |
| `POST /api/v1/conversations/{id}/hide` & `/clear` | Remain strictly DM-only (`404 conversation_unavailable` on group IDs in `008`; departed group removal arrives in `009`). | 100% backward-compatible. |
| `GET /api/v1/conversations/{id}/messages` | Returns both `kind="user_message"` and `kind="system_notice"` entries in chronological `(created_at, seq)` order, filtered by `joined_after_seq` (`INV-5`). Additive fields on `MessageItemResponse`: `kind: "user_message" | "system_notice"` (default `"user_message"`), `system_notice_type: str | null`. Quoted previews referencing pre-join originals have `is_visible_to_viewer: false` and `body_snippet: null`. | 100% additive; all DM messages have `kind="user_message"`. |
| `POST /api/v1/conversations/{id}/messages` | Works inside active groups regardless of any active `user_blocks` between members (`INV-7`). Rejects quoting a `system_notice` or pre-join message with `400 invalid_quoted_message`. | 100% backward-compatible. |
| `PATCH / DELETE /api/v1/conversations/{id}/messages/{mid}` | Works inside active groups regardless of any active `user_blocks` (`INV-7`). Rejects `kind="system_notice"` with `403 message_modification_forbidden` and pre-join messages with `404 message_not_found`. | 100% backward-compatible. |
| `GET /api/v1/conversations/{id}/messages/search` | Filters `kind = 'user_message'`, `deleted_at IS NULL`, and `joined_after_seq` (`INV-5`, `INV-8`): 0 pre-join matches, 0 system-notice matches. | 100% backward-compatible. |

---

## 3. Rate Limiting Summary (New Rules)

| Endpoint | Rule Constant | Limit | Window | Key |
| --- | --- | --- | --- | --- |
| `POST /api/v1/conversations/groups` | `GROUP_CREATE_USER_RULE` | `10` | `60s` | `group_create:user:{user_id}` |
| `PATCH /api/v1/conversations/{id}/group` | `GROUP_UPDATE_USER_RULE` | `20` | `60s` | `group_update:user:{user_id}` |
| `POST /api/v1/conversations/{id}/members` | `GROUP_MEMBERS_ADD_USER_RULE` | `20` | `60s` | `group_members_add:user:{user_id}` |
