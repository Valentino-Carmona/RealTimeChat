# Data Model: Groups Governance and Departures

**Feature**: `009-groups-governance-and-departures`  
**Date**: 2026-12-29  
**Spec**: [spec.md](spec.md) · **Research**: [research.md](research.md)

---

## 1. Database Schema Changes (Alembic Migration `0012_groups_governance_and_departures.py`)

**Revision ID**: `0012_groups_governance_departures`  
**Down Revision**: `0011_groups_creation_membership` (verified current head on disk)

### 1.1. `conversation_members` Table Extensions

Extends `conversation_members` (composite PK `(conversation_id, user_id)`) with deterministic join ordering, frozen departed-group metadata, and departed sidebar-removal tracking.

| Column | Type | Nullable | Default | Constraints / Notes |
| --- | --- | --- | --- | --- |
| `joined_order_seq` *(new)* | `BIGINT` | `NOT NULL` | `nextval('conversation_members_joined_order_seq')` | Monotonic sequence (`conversation_members_joined_order_seq`) set on insert and bumped via `nextval(...)` on re-addition; provides deterministic tie-breaking for automatic Admin succession (`INV-4`) |
| `departed_group_name_snapshot` *(new)* | `VARCHAR(100)` | `NULL` | `NULL` | Frozen group name persisted when `status` transitions to `'left'` or `'removed'`; cleared to `NULL` on re-addition (`status = 'active'`) |
| `departed_last_activity_at` *(new)* | `TIMESTAMPTZ` | `NULL` | `NULL` | Frozen sidebar activity timestamp persisted at departure/removal so post-departure group activity never reorders the departed member's sidebar; cleared to `NULL` on re-addition |
| `sidebar_removed_at` *(new)* | `TIMESTAMPTZ` | `NULL` | `NULL` | Set to server UTC `now()` when a departed member removes the group from their sidebar (permanently discarding prior visibility intervals); cleared to `NULL` on re-addition |

**New / Updated Constraints**:
- Drop `ck_conversation_members_last_read_after_join` (`last_read_at IS NULL OR last_read_at >= joined_at`): a departed group member who kept the group in their sidebar and is later re-added legitimately retains their pre-departure `last_read_at` (`last_read_at < joined_at`) alongside their preserved `last_read_seq` (`US-21` S2, `R-02`). (Restore it on downgrade after clamping/nulling any incompatible rows.)
- `ck_conversation_members_joined_order_seq_pos`: `joined_order_seq > 0`
- `ck_conversation_members_departed_snapshot_status`: `(status = 'active' AND departed_group_name_snapshot IS NULL AND departed_last_activity_at IS NULL AND sidebar_removed_at IS NULL) OR (status IN ('left', 'removed'))`
- `ck_conversation_members_sidebar_removed_after_left`: `sidebar_removed_at IS NULL OR (left_at IS NOT NULL AND sidebar_removed_at >= left_at)`
- `ck_conversation_members_departed_activity_after_join`: `departed_last_activity_at IS NULL OR departed_last_activity_at >= joined_at`
- **Migration backfill**: Create `SEQUENCE conversation_members_joined_order_seq START 1`, populate `joined_order_seq` for existing rows ordered by `(joined_at ASC, conversation_id ASC, user_id ASC)`, then set `NOT NULL` and `server_default`.

---

### 1.2. New Table: `group_membership_intervals`

Stores each contiguous active membership visibility window for a user in a group conversation (`spec.md` §`Key Entities` -> **Membership Visibility Interval**).

| Column | Type | Nullable | Default | Constraints / Notes |
| --- | --- | --- | --- | --- |
| `id` | `BIGINT` | `NOT NULL` | `GENERATED ALWAYS AS IDENTITY` | Primary key |
| `conversation_id` | `UUID` | `NOT NULL` | — | Part of composite FK `(conversation_id, user_id) -> conversation_members(conversation_id, user_id) ON DELETE CASCADE` |
| `user_id` | `UUID` | `NOT NULL` | — | Part of composite FK `(conversation_id, user_id) -> conversation_members(conversation_id, user_id) ON DELETE CASCADE` |
| `start_seq` | `BIGINT` | `NOT NULL` | `0` | Exclusive lower `seq` floor (`m.seq > start_seq`); `0` for initial creation members, `current_max_seq` before inserting `member_added` notice for later additions/re-additions |
| `start_at` | `TIMESTAMPTZ` | `NOT NULL` | — | Authoritative UTC `joined_at` of this membership segment (`m.created_at >= start_at`) |
| `end_seq` | `BIGINT` | `NULL` | `NULL` | Inclusive upper `seq` ceiling (`m.seq <= end_seq`); `NULL` while active; set to the `seq` of the member's own `member_left` or `member_removed` system notice upon departure |
| `end_at` | `TIMESTAMPTZ` | `NULL` | `NULL` | Authoritative UTC departure timestamp; `NULL` while active; `NOT NULL` when closed |
| `is_discarded` | `BOOLEAN` | `NOT NULL` | `FALSE` | Set permanently to `TRUE` for all intervals of `(conversation_id, user_id)` when a departed member removes the group from their sidebar |

**Constraints & Indexes**:
- `fk_gmi_conversation_member`: `FOREIGN KEY (conversation_id, user_id) REFERENCES conversation_members (conversation_id, user_id) ON DELETE CASCADE`
- `ck_gmi_start_seq_nonneg`: `start_seq >= 0`
- `ck_gmi_end_pair`: `(end_seq IS NULL AND end_at IS NULL) OR (end_seq IS NOT NULL AND end_at IS NOT NULL AND end_seq >= start_seq AND end_at >= start_at)`
- `uq_gmi_one_open_interval`: `UNIQUE (conversation_id, user_id) WHERE end_seq IS NULL AND is_discarded = FALSE` (guarantees at most one active open interval per member)
- `idx_gmi_conv_user_visible`: `INDEX (conversation_id, user_id, start_seq) WHERE is_discarded = FALSE` (fast `EXISTS` visibility checks in feed, search, quotes, sidebar preview, and unread queries)
- **Migration backfill**: For every existing `conversation_members` row joined to `conversations WHERE type = 'group'`, insert `(conversation_id, user_id, COALESCE(joined_after_seq, 0), joined_at, NULL, NULL, FALSE)`.

---

### 1.3. `messages` Constraint Update

`0011` already permits `'member_left'`, `'member_removed'`, `'member_promoted'`, and `'member_demoted'` in `ck_messages_kind_fields`. Migration `0012` tightens `ck_messages_system_notice_target`:

- Replace `ck_messages_system_notice_target` with:
  - `(system_notice_type NOT IN ('member_added', 'member_removed', 'member_demoted')) OR (system_target_user_id IS NOT NULL)`
- `member_left` always has `system_target_user_id IS NULL`.
- `member_promoted` has `system_target_user_id IS NOT NULL` for manual promotion (`sender_id = actor_admin`, `system_target_user_id = promoted_user`) and `system_target_user_id IS NULL` for automatic Admin succession (`sender_id = promoted_successor`).

---

## 2. Authoritative Visibility, Unread, Preview & Search Predicates

### 2.1. Unified Multi-Interval Message Visibility Predicate (`apply_message_visibility_cutoff`)

For any viewer `u` and conversation `C` with `ParticipantVisibility`:
- **When `C.type == 'dm'`**: Unchanged from `005`–`008` (`visible_only_to_user_id` + `(created_at, seq) > (cleared_at, cleared_before_seq)`).
- **When `C.type == 'group'`**:
  ```sql
  EXISTS (
      SELECT 1
      FROM group_membership_intervals gmi
      WHERE gmi.conversation_id = m.conversation_id
        AND gmi.user_id = :viewer_id
        AND gmi.is_discarded = FALSE
        AND m.seq > gmi.start_seq
        AND m.created_at >= gmi.start_at
        AND (gmi.end_seq IS NULL OR m.seq <= gmi.end_seq)
  )
  ```
- **In-memory Python equivalent** (`is_message_row_visible_to_viewer`, used for WS `message_created` quoted-preview projection):
  - When `visibility_intervals` is present (groups): returns `True` iff there exists `(start_seq, start_at, end_seq)` in `visibility_intervals` such that `message_seq > start_seq and message_created_at >= start_at and (end_seq is None or message_seq <= end_seq)`.

Applied identically across:
1. `MessagingRepository.list_messages_page` (initial feed and older-history pagination — stale cursors can never cross into absence gaps or discarded intervals)
2. `MessagingRepository.search_messages` (`US-34` in-conversation search, plus `m.kind = 'user_message' AND m.deleted_at IS NULL`)
3. `MessagingRepository.create_message_and_touch_conversation`: validate `quoted_message_id` via `is_message_row_visible_to_viewer` (allowing re-added members to quote visible kept pre-departure messages while rejecting absence-gap/discarded quotes), and restrict automatic `is_hidden = FALSE` un-hide strictly to DMs (`partner_id is not None`) so active group messages never flip `is_hidden` back to `FALSE` on sidebar-removed departed group members
4. `MessagingRepository._resolve_latest_for_viewers` (used by `edit_message` and `delete_message` WS broadcasts): migrate from single-interval `joined_after_seq` to `group_membership_intervals` so re-added active members receive live edit/delete updates on visible kept pre-departure messages within 15 minutes
5. `quoted_message` visibility projection (both SQL on `list_messages_page` and Python on WS `message_created` backed by `ConversationsRepository.get_participant_visibilities` — quotes targeting absence-gap or discarded messages return `is_visible_to_viewer = False`, `body_snippet = None`)
6. Sidebar `latest` lateral join (`list_conversations`, `get_conversation_for_member`, `search_combined`)
7. Sidebar `unread` lateral join (`list_conversations`, `get_conversation_for_member`, `get_participant_summaries_for_message`, `search_combined`) & `mark_conversation_read` (`m.kind = 'user_message' AND m.sender_id <> :viewer_id AND m.seq > COALESCE(cm.last_read_seq, 0)` bounded by non-discarded intervals)

### 2.2. Live Dynamic System Notice Formatting (`US-04` Continuity)

Extending `format_system_notice_text` (`JOIN users actor ON actor.id = m.sender_id`, `LEFT JOIN users target ON target.id = m.system_target_user_id`):
- `group_created` -> `f"{actor.display_name} created the group"`
- `group_renamed` -> `f"{actor.display_name} renamed the group to {m.system_new_group_name}"`
- `member_added` -> `f"{actor.display_name} added {target.display_name}"`
- `member_removed` -> `f"{actor.display_name} removed {target.display_name}"`
- `member_left` -> `f"{actor.display_name} left"`
- `member_promoted`:
  - `target_display_name is not None` -> `f"{actor.display_name} promoted {target.display_name} to Admin"`
  - `target_display_name is None` -> `f"{actor.display_name} became Admin"`
- `member_demoted`:
  - `target_user_id == actor_user_id` -> `f"{actor.display_name} stepped down as Admin"`
  - `target_user_id != actor_user_id` -> `f"{actor.display_name} removed {target.display_name} as Admin"`

### 2.3. Unified Sidebar, Detail & Search Projection for Active vs. Departed Groups

- **Visible in sidebar (`list_conversations`) & combined search (`search_combined`)**:
  - `c.type = 'group' AND cm.is_hidden = FALSE AND (cm.status = 'active' OR (cm.status IN ('left', 'removed') AND cm.sidebar_removed_at IS NULL))`
- **Accessible via `get_conversation_for_member` & `get_participant_visibility`**:
  - `cm.status = 'active' OR (cm.status IN ('left', 'removed') AND cm.sidebar_removed_at IS NULL)`
  - Once `sidebar_removed_at IS NOT NULL`, all conversation/message/search endpoints return `404 conversation_unavailable` (`existence_leakage == 0`).
- **Resolved group fields per viewer**:
  - `title`: `CASE WHEN cm.status = 'active' THEN c.group_name ELSE COALESCE(cm.departed_group_name_snapshot, c.group_name) END` (also used as the search target in `GET /api/v1/search` so post-departure renames never match for departed members)
  - `group_description`: `CASE WHEN cm.status = 'active' THEN c.group_description ELSE NULL END` (so post-departure description edits never leak to departed members)
  - `last_message_at`: `CASE WHEN cm.status = 'active' THEN c.last_message_at ELSE cm.departed_last_activity_at END`
  - `effective_activity_at`: `COALESCE(resolved_last_message_at, c.created_at)`
  - `active_member_count`: live active count when `cm.status = 'active'`, `NULL` when departed
  - `viewer_role`: `cm.role` when `cm.status = 'active'`, `NULL` when departed
  - `membership_status`: `cm.status` for groups, `NULL` for DMs
  - `can_modify_messages`: `cm.status = 'active'` for groups (`FALSE` when departed)
  - `is_read_only` (on `ParticipantVisibility`): `cm.status != 'active'`

### 2.4. Deterministic Automatic Admin Succession Query (`INV-4`)

When the sole active `Admin` leaves voluntarily while other active members remain:
```sql
SELECT cm.user_id, u.display_name
FROM conversation_members cm
JOIN users u ON u.id = cm.user_id
WHERE cm.conversation_id = :conversation_id
  AND cm.status = 'active'
ORDER BY cm.joined_at ASC, cm.joined_order_seq ASC, cm.user_id ASC
LIMIT 1
```

---

## 3. State Transitions & Atomic Transactions

### 3.1. Group Membership & Visibility State Machine

```text
  [Not a Member]
        │
        ├─ create_group / add_group_members
        ▼
  [Active (Admin | Regular Member)]
   • open interval (start_seq, start_at, end_seq=NULL, is_discarded=FALSE)
   • live updates enabled, can_modify_messages=TRUE
        │
        ├─ promote / demote (Admin only, |ActiveAdmins| >= 1 preserved)
        │   └─► stays [Active], role updated, notice recorded
        │
        ├─ remove_group_member (by Admin) ──► [Removed · In Sidebar]
        └─ leave_group (voluntary) ─────────► [Left · In Sidebar]
            • interval closed: end_seq = departure_notice_seq, end_at = effective_now
            • departed_group_name_snapshot = current group_name
            • departed_last_activity_at = effective_now
            • last_read_seq preserved; can_modify_messages=FALSE; 0 post-departure updates
                  │
                  ├─ add_group_members (re-added while kept in sidebar)
                  │   └─► [Active · Regular Member]
                  │       • prior non-discarded intervals preserved; new open interval added
                  │       • last_read_seq preserved; joined_order_seq bumped; snapshots cleared
                  │
                  └─ remove_departed_group_from_sidebar (user confirmed)
                      ▼
                [Left/Removed · Sidebar Removed]
                 • sidebar_removed_at = now_utc, is_hidden = TRUE
                 • ALL prior intervals marked is_discarded = TRUE permanently
                 • 404 conversation_unavailable until re-added
                      │
                      └─ add_group_members (re-added after sidebar removal)
                          └─► [Active · Regular Member]
                              • prior intervals remain is_discarded = TRUE forever
                              • single fresh open interval (start_seq=current_max_seq, start_at=effective_now)
                              • last_read_seq reset to NULL; joined_order_seq bumped; snapshots cleared
```

### 3.2. Atomic `remove_group_member` Transaction (`US-18`)

1. Reject if `target_user_id == actor_id` (`400 group_self_remove_not_allowed`).
2. Lock `conversations` row (`WHERE id = :cid AND type = 'group' FOR UPDATE`). If missing -> `404 conversation_unavailable`.
3. Load active members (`status = 'active'`). If `actor_id` not active -> `404 conversation_unavailable`. If `actor_role != 'admin'` -> `403 group_admin_required`.
4. If `target_user_id` not in active members -> `409 group_member_not_active`.
5. Compute `effective_now = max(now_utc, current_last_message_at or created_at)`.
6. Insert `member_removed` notice (`sender_id = actor_id`, `system_target_user_id = target_user_id`, `created_at = effective_now`) returning `(notice_id, notice_seq)`.
7. Close target's open `group_membership_intervals` row (`SET end_seq = notice_seq, end_at = effective_now WHERE conversation_id = :cid AND user_id = :target_id AND end_seq IS NULL AND is_discarded = FALSE`).
8. Update target's `conversation_members` row (`status = 'removed'`, `role = 'member'`, `left_at = effective_now`, `departed_group_name_snapshot = group_name`, `departed_last_activity_at = effective_now`). Leave `last_read_seq` untouched.
9. Update `conversations.last_message_at = effective_now`.
10. Commit. (Note: `actor_id` remains an active `Admin`, so `|ActiveMembers| >= 1 => |ActiveAdmins| >= 1` is guaranteed even when dropping from 2 to 1 member.)

### 3.3. Atomic `update_group_member_role` Transaction (`US-19`)

1. Lock `conversations` row (`WHERE id = :cid AND type = 'group' FOR UPDATE`). If missing -> `404 conversation_unavailable`.
2. Load active members (`status = 'active'`). If `actor_id` not active -> `404 conversation_unavailable`. If `actor_role != 'admin'` -> `403 group_admin_required`.
3. If `target_user_id` not in active members -> `409 group_member_not_active`.
4. If `current_target_role == requested_role`: commit no-op (`changed = False`, `system_notice = None`, 0 WS events).
5. If `requested_role == 'member'` and `target_user_id == actor_id`: count active Admins (`active_admin_count`). If `active_admin_count <= 1` -> reject `409 group_last_admin_cannot_demote`.
6. Compute `effective_now = max(now_utc, current_last_message_at or created_at)`.
7. Update target's `conversation_members.role = requested_role`.
8. Insert `member_promoted` (`requested_role == 'admin'`) or `member_demoted` (`requested_role == 'member'`) system notice (`sender_id = actor_id`, `system_target_user_id = target_user_id`, `created_at = effective_now`) returning `(notice_id, notice_seq)`.
9. Update `conversations.last_message_at = effective_now`.
10. Commit.

### 3.4. Atomic `leave_group` Transaction (`US-20`)

1. Lock `conversations` row (`WHERE id = :cid AND type = 'group' FOR UPDATE`). If missing -> `404 conversation_unavailable`.
2. Load caller's `conversation_members` row. If missing or `sidebar_removed_at IS NOT NULL` -> `404 conversation_unavailable`. If `status != 'active'` -> `409 group_member_not_active`.
3. Compute `effective_now = max(now_utc, current_last_message_at or created_at)`.
4. Insert `member_left` notice (`sender_id = caller_id`, `system_target_user_id = NULL`, `created_at = effective_now`) returning `(left_notice_id, left_notice_seq)`.
5. Close caller's open `group_membership_intervals` row (`SET end_seq = left_notice_seq, end_at = effective_now`).
6. Update caller's `conversation_members` row (`status = 'left'`, `role = 'member'`, `left_at = effective_now`, `departed_group_name_snapshot = group_name`, `departed_last_activity_at = effective_now`). Leave `last_read_seq` untouched.
7. Check remaining active members:
   - If `caller_was_admin`: count remaining active Admins.
   - If `remaining_active_admins == 0`: select longest-standing remaining active member via §2.4 (`ORDER BY joined_at ASC, joined_order_seq ASC, user_id ASC LIMIT 1`).
   - If a successor exists: update successor `role = 'admin'`, insert `member_promoted` notice (`sender_id = successor_id`, `system_target_user_id = NULL`, `body = f"{successor.display_name} became Admin"`, `created_at = effective_now`) returning `(promo_notice_id, promo_notice_seq)` (guaranteed `promo_notice_seq > left_notice_seq`, so strictly outside caller's closed interval).
8. Update `conversations.last_message_at = effective_now`.
9. Commit.

### 3.5. Atomic `remove_departed_group_from_sidebar` Transaction (`US-21`)

1. Lock `conversations` row (`WHERE id = :cid AND type = 'group' FOR UPDATE`). If missing -> `404 conversation_unavailable`.
2. Load caller's `conversation_members` row. If missing or `sidebar_removed_at IS NOT NULL` -> `404 conversation_unavailable`.
3. If `status == 'active'` -> reject `409 group_must_leave_before_removing`.
4. Update caller's `conversation_members` row (`sidebar_removed_at = GREATEST(now_utc, left_at)`, `is_hidden = TRUE`).
5. Permanently discard all prior intervals: `UPDATE group_membership_intervals SET is_discarded = TRUE WHERE conversation_id = :cid AND user_id = :caller_id AND is_discarded = FALSE`.
6. Commit.

### 3.6. Updated `add_group_members` Transaction (Re-Addition Continuity — `US-21` S2/S3)

Extends `008`'s `add_group_members`:
1. For each target user, check if a prior `conversation_members` row exists and whether `sidebar_removed_at IS NOT NULL`.
2. Upsert `conversation_members` with `role = 'member'`, `status = 'active'`, `left_at = NULL`, `joined_at = effective_now`, `opened_at = NULL` (preserving `ck_conversation_members_opened_after_join`), `joined_after_seq = current_max_seq`, `joined_order_seq = nextval('conversation_members_joined_order_seq')`, `departed_group_name_snapshot = NULL`, `departed_last_activity_at = NULL`, `sidebar_removed_at = NULL`, `is_hidden = FALSE`, and conditionally reset `last_read_seq = NULL, last_read_at = NULL` **only** when `sidebar_removed_at IS NOT NULL` (preserving `last_read_seq`/`last_read_at` when kept in sidebar, enabled by dropping `ck_conversation_members_last_read_after_join` in migration `0012`).
3. Insert a new open `group_membership_intervals` row `(conversation_id, target.id, start_seq=current_max_seq, start_at=effective_now, end_seq=NULL, end_at=NULL, is_discarded=FALSE)` for each added/re-added user. (Also insert initial open intervals in `create_group` with `start_seq=0, start_at=now_utc`.)

---

## 4. Backend & Frontend Domain Models

### 4.1. Backend Domain Entities (`conversations/domain/entities.py`)

- `VisibilityInterval`: `start_seq: int`, `start_at: datetime`, `end_seq: int | None`
- `ParticipantVisibility` *(extended)*: additive `visibility_intervals: tuple[VisibilityInterval, ...] | None = None` (`None` for DMs; non-empty or empty tuple of non-discarded intervals for groups)
- `ConversationSummary` *(extended)*: additive `membership_status: MembershipStatus | None = None` (`"active" | "left" | "removed"` for groups, `None` for DMs)
- `RemoveGroupMemberResult`: `group: GroupDetail`, `removed_user_id: UUID`, `effective_activity_at: datetime`, `remaining_active_member_ids: list[UUID]`, `removed_user_summary: ConversationSummary`, `system_notice_id: UUID`, `system_notice_seq: int`, `system_notice_body: str`, `system_notice_created_at: datetime`, `actor_display_name: str`
- `UpdateGroupMemberRoleResult`: `group: GroupDetail`, `member: GroupMemberEntry`, `changed: bool`, `effective_activity_at: datetime`, `active_member_ids: list[UUID]`, `system_notice_id: UUID | None`, `system_notice_seq: int | None`, `system_notice_type: Literal["member_promoted", "member_demoted"] | None`, `system_notice_body: str | None`, `system_notice_created_at: datetime | None`, `actor_display_name: str`
- `LeaveGroupResult`: `departed_summary: ConversationSummary`, `left_notice_id: UUID`, `left_notice_seq: int`, `left_notice_body: str`, `left_notice_created_at: datetime`, `effective_activity_at: datetime`, `remaining_active_member_ids: list[UUID]`, `remaining_active_member_count: int`, `promoted_user_id: UUID | None`, `promoted_display_name: str | None`, `promoted_notice_id: UUID | None`, `promoted_notice_seq: int | None`, `promoted_notice_body: str | None`, `promoted_notice_created_at: datetime | None`, `leaver_display_name: str`
- `RemoveDepartedGroupResult`: `conversation_id: UUID`, `removed: bool`

### 4.2. Frontend Client Models

- Additive `membership_status?: "active" | "left" | "removed" | null` on `ConversationSummaryResponse` / `RealtimeConversationSummary`, mapped to `membershipStatus?: "active" | "left" | "removed" | null` on `shell/conversation-data.tsx`'s `ConversationSummary`.
- Zero new `localStorage` keys. All confirmation dialog states and member action menus remain in React state.
