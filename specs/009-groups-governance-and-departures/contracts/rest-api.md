# REST API Contract: Groups Governance and Departures

**Feature**: `009-groups-governance-and-departures`  
**Date**: 2026-12-29  
**Spec**: [spec.md](spec.md) · **Data Model**: [../data-model.md](../data-model.md)

All endpoints require an active, non-revoked authenticated session (`Authorization: Bearer <access_jwt>` -> `401` if missing/invalid/revoked) and emit `Cache-Control: no-store` (already active for `/api/v1/conversations*`). Error responses follow the standard `AppError` envelope `{ "error": { "code": "...", "message": "...", "field_errors"?: {...} } }`.

---

## 1. New Endpoints

### 1.1. Remove Member from Group (`US-18`, `FR-002`–`FR-005`)

- **Method & Path**: `DELETE /api/v1/conversations/{conversation_id}/members/{member_user_id}`
- **Authorization**: Active `Admin` of the group (`status = 'active' AND role = 'admin'`).
- **Rate Limit**: `GROUP_MEMBER_REMOVE_USER_RULE` (`20` requests / `60s` per `user_id`) -> `429 rate_limited` + `Retry-After`.
- **Response (`200 OK`)**:
  ```json
  {
    "group": {
      "id": "<uuid>",
      "name": "Engineering",
      "description": null,
      "created_at": "2026-12-29T12:00:00Z",
      "active_member_count": 2,
      "max_members": 100,
      "viewer_role": "admin",
      "members": [
        {
          "id": "<uuid>",
          "display_name": "Elena",
          "username": "elena",
          "role": "admin",
          "joined_at": "2026-12-29T12:00:00Z"
        }
      ]
    },
    "removed_user_id": "<uuid>",
    "system_notice": {
      "id": "<uuid>",
      "seq": 42,
      "conversation_id": "<uuid>",
      "kind": "system_notice",
      "system_notice_type": "member_removed",
      "sender_id": "<actor-uuid>",
      "sender_display_name": "Elena",
      "body": "Elena removed Marco",
      "created_at": "2026-12-29T12:10:00Z",
      "edited_at": null,
      "is_deleted": false,
      "deleted_at": null,
      "quoted_message": null
    }
  }
  ```
- **Error Responses**:
  - `400 group_self_remove_not_allowed`: `"Use Leave group to exit this group."` (caller targeted themselves)
  - `403 group_admin_required`: `"Only group Admins can perform this action."` (caller is an active `Regular Member`)
  - `404 conversation_unavailable`: `"That conversation is not available."` (non-existent, DM, non-member, or caller is departed/sidebar-removed)
  - `409 group_member_not_active`: `"That user is no longer an active member of this group."` (target already left/removed concurrently or never a member)
  - `429 rate_limited`: `"Too many requests. Please try again later."`

---

### 1.2. Promote or Demote Group Member (`US-19`, `FR-006`–`FR-009`)

- **Method & Path**: `PATCH /api/v1/conversations/{conversation_id}/members/{member_user_id}/role`
- **Authorization**: Active `Admin` of the group (`status = 'active' AND role = 'admin'`).
- **Rate Limit**: `GROUP_MEMBER_ROLE_USER_RULE` (`20` requests / `60s` per `user_id`) -> `429 rate_limited` + `Retry-After`.
- **Request Body** (`extra="forbid"`):
  ```json
  {
    "role": "admin"
  }
  ```
  `role` MUST be `"admin"` or `"member"` (`422 validation_error` otherwise).
- **Response (`200 OK`)**:
  ```json
  {
    "group": { "...": "GroupDetailResponse (updated viewer_role and sorted members)" },
    "member": {
      "id": "<uuid>",
      "display_name": "Lucia",
      "username": "lucia",
      "role": "admin",
      "joined_at": "2026-12-29T12:00:00Z"
    },
    "changed": true,
    "system_notice": {
      "id": "<uuid>",
      "seq": 43,
      "conversation_id": "<uuid>",
      "kind": "system_notice",
      "system_notice_type": "member_promoted",
      "sender_id": "<actor-uuid>",
      "sender_display_name": "Elena",
      "body": "Elena promoted Lucia to Admin",
      "created_at": "2026-12-29T12:12:00Z",
      "edited_at": null,
      "is_deleted": false,
      "deleted_at": null,
      "quoted_message": null
    }
  }
  ```
  *Note*: When the target already holds the requested role, returns `200 OK` with `"changed": false` and `"system_notice": null` (idempotent no-op, zero duplicate notices). For demoting another Admin, `system_notice_type` is `"member_demoted"` (`"{Actor} removed {Target} as Admin"`); for self-demotion when `>= 2` active Admins exist, `system_notice_type` is `"member_demoted"` (`"{Actor} stepped down as Admin"`).
- **Error Responses**:
  - `403 group_admin_required`: `"Only group Admins can perform this action."`
  - `404 conversation_unavailable`: `"That conversation is not available."`
  - `409 group_last_admin_cannot_demote`: `"A group must have at least one Admin. Promote another member or leave the group instead."` (sole remaining active Admin attempting self-demotion to `"member"`)
  - `409 group_member_not_active`: `"That user is no longer an active member of this group."`
  - `422 validation_error`: invalid `role` value
  - `429 rate_limited`: `"Too many requests. Please try again later."`

---

### 1.3. Leave Group Voluntarily (`US-20`, `FR-010`–`FR-015`)

- **Method & Path**: `POST /api/v1/conversations/{conversation_id}/leave`
- **Authorization**: Any active member of the group (`status = 'active'`).
- **Rate Limit**: `GROUP_LEAVE_USER_RULE` (`15` requests / `60s` per `user_id`) -> `429 rate_limited` + `Retry-After`.
- **Request Body**: None.
- **Response (`200 OK`)**:
  ```json
  {
    "conversation": {
      "id": "<uuid>",
      "type": "group",
      "title": "Engineering",
      "partner": null,
      "created_at": "2026-12-29T12:00:00Z",
      "last_message_at": "2026-12-29T12:15:00Z",
      "effective_activity_at": "2026-12-29T12:15:00Z",
      "last_message_preview": "Diego left",
      "last_message_sender_id": "<caller-uuid>",
      "last_message_sender_display_name": "Diego",
      "last_message_kind": "system_notice",
      "unread_count": 0,
      "first_unread_seq": null,
      "last_read_seq": 40,
      "is_hidden": false,
      "is_blocked_by_me": false,
      "last_message_is_deleted": false,
      "can_modify_messages": false,
      "group_description": null,
      "active_member_count": null,
      "viewer_role": null,
      "membership_status": "left"
    },
    "system_notice": {
      "id": "<uuid>",
      "seq": 44,
      "conversation_id": "<uuid>",
      "kind": "system_notice",
      "system_notice_type": "member_left",
      "sender_id": "<caller-uuid>",
      "sender_display_name": "Diego",
      "body": "Diego left",
      "created_at": "2026-12-29T12:15:00Z",
      "edited_at": null,
      "is_deleted": false,
      "deleted_at": null,
      "quoted_message": null
    }
  }
  ```
  *Privacy Note*: Even when automatic `Admin` succession occurs in the same transaction, the response to the leaving user includes **only** their own `member_left` notice and never exposes the successor's promotion notice or post-departure group metadata.
- **Error Responses**:
  - `404 conversation_unavailable`: `"That conversation is not available."` (non-existent, DM, non-member, or already sidebar-removed)
  - `409 group_member_not_active`: `"You are no longer an active member of this group."` (already departed in another tab/session)
  - `429 rate_limited`: `"Too many requests. Please try again later."`

---

### 1.4. Remove Departed Group from Sidebar (`US-21`, `FR-017`)

- **Method & Path**: `POST /api/v1/conversations/{conversation_id}/remove-from-sidebar`
- **Authorization**: Departed (`status IN ('left', 'removed')`) group member whose `sidebar_removed_at IS NULL`.
- **Rate Limit**: `GROUP_SIDEBAR_REMOVE_USER_RULE` (`20` requests / `60s` per `user_id`) -> `429 rate_limited` + `Retry-After`.
- **Request Body**: None.
- **Response (`200 OK`)**:
  ```json
  {
    "conversation_id": "<uuid>",
    "removed": true
  }
  ```
- **Error Responses**:
  - `404 conversation_unavailable`: `"That conversation is not available."` (non-existent, DM, non-member, or already removed from sidebar)
  - `409 group_must_leave_before_removing`: `"Leave the group before removing it from your sidebar."` (caller is still an active member)
  - `429 rate_limited`: `"Too many requests. Please try again later."`

---

## 2. Backward-Compatible Deltas on Existing Endpoints

| Endpoint | Delta for `009` | Compatibility |
| --- | --- | --- |
| `GET /api/v1/conversations` | Includes departed groups where `sidebar_removed_at IS NULL` alongside active groups (`All`, `Groups`, and `Unread` when pre-departure `unread_count > 0`). Adds additive `membership_status: "active" \| "left" \| "removed" \| null` (`null` for DMs) on `ConversationSummaryResponse`. For departed groups: `title` = frozen `departed_group_name_snapshot`, `group_description = null`, `effective_activity_at` = frozen `departed_last_activity_at`, `active_member_count = null`, `viewer_role = null`, `can_modify_messages = false`, preview & unread bounded by non-discarded intervals. | Strictly additive; DM items 100% unchanged. |
| `GET /api/v1/conversations/{id}` | Accessible to non-removed departed group members (`sidebar_removed_at IS NULL`) with frozen snapshot fields and `membership_status: "left" \| "removed"`. Returns `404 conversation_unavailable` once removed from sidebar. | Strictly additive. |
| `GET /api/v1/conversations/{id}/group` | Remains strictly active-member-only (`404 conversation_unavailable` for departed members, matching disabled Group Details drawer in `FR-016`). | Unchanged. |
| `POST /api/v1/conversations/{id}/members` | Re-adding a departed/removed user restores `status = 'active'`, `role = 'member'`, clears departed snapshots, bumps `joined_order_seq`, opens a new `group_membership_intervals` row, and preserves `last_read_seq` iff `sidebar_removed_at IS NULL` (resets if `sidebar_removed_at IS NOT NULL`). | Request/response schemas unchanged. |
| `GET /api/v1/conversations/{id}/messages` | Accessible to non-removed departed members; strictly filters messages and quoted-message visibility by non-discarded `group_membership_intervals` (including user's own departure/removal notice; excluding absence gaps, post-departure events, and discarded intervals). | Response schema unchanged. |
| `POST /api/v1/conversations/{id}/messages`, `PATCH .../messages/{mid}`, `DELETE .../messages/{mid}` | Rejects departed members (`visibility.is_read_only == True`) with `403 message_modification_forbidden` (`"This message cannot be modified."`), even within 15 minutes of own prior messages. | Unchanged error contract (`007` seam). |
| `GET /api/v1/conversations/{id}/messages/search` | Accessible to non-removed departed members; strictly bounded by non-discarded `group_membership_intervals` (0 matches from post-departure, absence gaps, or discarded intervals). | Response schema unchanged. |
| `POST /api/v1/conversations/{id}/read` | Accessible to non-removed departed members so opening a departed group with pre-departure unread messages clears their unread badge (clamped strictly to visible `max_seq` within non-discarded intervals). | Request/response schemas unchanged. |
| `GET /api/v1/search` | Includes non-removed departed groups in `conversations`, matching against the frozen `departed_group_name_snapshot` (never post-departure renames); excludes sidebar-removed departed groups. | Strictly additive (`membership_status`). |

---

## 3. Rate Limiting Summary (New Rules)

| Endpoint | Rule Constant | Limit | Key |
| --- | --- | --- | --- |
| `DELETE /api/v1/conversations/{id}/members/{uid}` | `GROUP_MEMBER_REMOVE_USER_RULE` | `20 / 60s` | `group_member_remove:user:{user_id}` |
| `PATCH /api/v1/conversations/{id}/members/{uid}/role` | `GROUP_MEMBER_ROLE_USER_RULE` | `20 / 60s` | `group_member_role:user:{user_id}` |
| `POST /api/v1/conversations/{id}/leave` | `GROUP_LEAVE_USER_RULE` | `15 / 60s` | `group_leave:user:{user_id}` |
| `POST /api/v1/conversations/{id}/remove-from-sidebar` | `GROUP_SIDEBAR_REMOVE_USER_RULE` | `20 / 60s` | `group_sidebar_remove:user:{user_id}` |
