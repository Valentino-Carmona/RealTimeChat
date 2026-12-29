# Data Model: Groups Creation and Membership

**Feature**: `008-groups-creation-and-membership`  
**Date**: 2026-12-29  
**Spec**: [spec.md](spec.md) · **Research**: [research.md](research.md)

---

## 1. Database Schema Changes (Alembic Migration `0011_groups_creation_and_membership.py`)

**Revision ID**: `0011_groups_creation_membership`  
**Down Revision**: `0010_qa_integrity_search` (verified current head on disk)

### 1.1. `conversations` Table Extensions

Extends the existing `conversations` table to store both `'dm'` and `'group'` conversations in a single unified table.

| Column | Type | Nullable | Default | Constraints / Notes |
| --- | --- | --- | --- | --- |
| `type` *(existing, relaxed)* | `VARCHAR(16)` | `NOT NULL` | `'dm'` | `CHECK (type IN ('dm', 'group'))` (replaces `ck_conversations_type_dm`) |
| `dm_user_low_id` *(existing, relaxed)* | `UUID` | `NULL` | `NULL` | FK `users.id ON DELETE CASCADE`; `NOT NULL` for `'dm'`, `NULL` for `'group'` |
| `dm_user_high_id` *(existing, relaxed)* | `UUID` | `NULL` | `NULL` | FK `users.id ON DELETE CASCADE`; `NOT NULL` for `'dm'`, `NULL` for `'group'` |
| `group_name` *(new)* | `VARCHAR(100)` | `NULL` | `NULL` | `NOT NULL` trimmed `1..100` chars for `'group'`, `NULL` for `'dm'` |
| `group_description` *(new)* | `VARCHAR(500)` | `NULL` | `NULL` | Optional trimmed `1..500` chars for `'group'` (`NULL` when unset/cleared), `NULL` for `'dm'` |

**Constraints & Indexes**:
- Preserve `uq_conversations_dm_pair UNIQUE (dm_user_low_id, dm_user_high_id)` untouched (PostgreSQL treats `NULL`s as distinct, keeping `ON CONFLICT (dm_user_low_id, dm_user_high_id)` in `get_or_create_dm` 100% backward-compatible).
- Replace `ck_conversations_type_dm` and `ck_conversations_dm_pair_ordered` with:
  - `ck_conversations_type_valid`: `type IN ('dm', 'group')`
  - `ck_conversations_dm_fields`: `(type <> 'dm') OR (dm_user_low_id IS NOT NULL AND dm_user_high_id IS NOT NULL AND dm_user_low_id < dm_user_high_id AND group_name IS NULL AND group_description IS NULL)`
  - `ck_conversations_group_fields`: `(type <> 'group') OR (dm_user_low_id IS NULL AND dm_user_high_id IS NULL AND group_name IS NOT NULL AND char_length(group_name) BETWEEN 1 AND 100 AND btrim(group_name) <> '' AND (group_description IS NULL OR (char_length(group_description) BETWEEN 1 AND 500 AND btrim(group_description) <> '')))`
- New index (reusing `pg_trgm` from `0005`):
  - `idx_conversations_group_name_lower_trgm`: `GIN (lower(group_name) gin_trgm_ops) WHERE type = 'group'` (accelerates combined sidebar search `GET /api/v1/search` matching on group names).

---

### 1.2. `conversation_members` Table Extensions

Extends the existing `conversation_members` table (composite PK `(conversation_id, user_id)` — guarantees at most 1 membership row per `(conversation_id, user_id)` pair, satisfying `INV-3`).

| Column | Type | Nullable | Default | Constraints / Notes |
| --- | --- | --- | --- | --- |
| `role` *(new)* | `VARCHAR(16)` | `NOT NULL` | `'member'` | `CHECK (role IN ('admin', 'member'))`; `'admin'` -> `"Admin"`, `'member'` -> `"Regular Member"` |
| `status` *(new)* | `VARCHAR(16)` | `NOT NULL` | `'active'` | `CHECK (status IN ('active', 'left', 'removed'))`; only `'active'` created in `008` (`'left'`/`'removed'` ready for `009`) |
| `left_at` *(new)* | `TIMESTAMPTZ` | `NULL` | `NULL` | Always `NULL` when `status = 'active'` (prepared for Sprint 7 `009`) |
| `joined_after_seq` *(new)* | `BIGINT` | `NULL` | `NULL` | Authoritative post-join `seq` floor for members added after group creation (`NULL` for DMs and initial group creators/members) |

**Constraints & Indexes**:
- `ck_conversation_members_role_valid`: `role IN ('admin', 'member')`
- `ck_conversation_members_status_valid`: `status IN ('active', 'left', 'removed')`
- `ck_conversation_members_left_at_status`: `(status = 'active' AND left_at IS NULL) OR (status IN ('left', 'removed') AND left_at IS NOT NULL AND left_at >= joined_at)`
- `ck_conversation_members_joined_after_seq_nonneg`: `joined_after_seq IS NULL OR joined_after_seq >= 0`
- New partial index:
  - `idx_conversation_members_active_conv`: `(conversation_id, user_id) WHERE status = 'active'` (fast active member count, member list, and active-only WS fanout).

---

### 1.3. `messages` Table Extensions (Chronological Group System Notices)

Extends `messages` to store both user text messages and centered chronological group system notices in a single monotonic `seq` timeline.

| Column | Type | Nullable | Default | Constraints / Notes |
| --- | --- | --- | --- | --- |
| `kind` *(new)* | `VARCHAR(24)` | `NOT NULL` | `'user_message'` | `CHECK (kind IN ('user_message', 'system_notice'))` |
| `system_notice_type` *(new)* | `VARCHAR(32)` | `NULL` | `NULL` | `'group_created'`, `'group_renamed'`, `'member_added'` (`008`); also permits `'member_left'`, `'member_removed'`, `'member_promoted'`, `'member_demoted'` (`009`) |
| `system_target_user_id` *(new)* | `UUID` | `NULL` | `NULL` | FK `users.id ON DELETE RESTRICT`; populated for `member_added` (one notice per added member) |
| `system_new_group_name` *(new)* | `VARCHAR(100)` | `NULL` | `NULL` | Populated for `group_renamed` |

**Constraints**:
- `ck_messages_kind_valid`: `kind IN ('user_message', 'system_notice')`
- `ck_messages_kind_fields`:
  - `(kind = 'user_message' AND system_notice_type IS NULL AND system_target_user_id IS NULL AND system_new_group_name IS NULL)`
  - `OR (kind = 'system_notice' AND system_notice_type IN ('group_created', 'group_renamed', 'member_added', 'member_left', 'member_removed', 'member_promoted', 'member_demoted') AND edited_at IS NULL AND deleted_at IS NULL AND quoted_message_id IS NULL AND visible_only_to_user_id IS NULL)`
- `ck_messages_system_notice_target`: `(system_notice_type <> 'member_added') OR (system_target_user_id IS NOT NULL)`
- `ck_messages_system_notice_rename`: `(system_notice_type <> 'group_renamed') OR (system_new_group_name IS NOT NULL AND char_length(system_new_group_name) BETWEEN 1 AND 100)`
- Existing `ck_messages_body_active_or_deleted` remains valid because `body` on system notices stores the non-empty fallback text (e.g., `"Elena created the group"`).
- Existing `idx_messages_body_lower_trgm` continues to serve in-conversation search (which additionally filters `kind = 'user_message'`).

---

## 2. Authoritative Visibility, Unread, Preview & Search Predicates

### 2.1. Unified Message Visibility Predicate (`apply_message_visibility_cutoff`)

For any viewer `u` and conversation `C` with `ParticipantVisibility(conversation_id, cleared_at, cleared_before_seq, joined_at, joined_after_seq, is_read_only)`:

```sql
(m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = :viewer_id)
AND (
    :cleared_at IS NULL
    OR (m.created_at, m.seq) > (:cleared_at, COALESCE(:cleared_before_seq, 0))
)
AND (
    :joined_after_seq IS NULL
    OR (m.seq > :joined_after_seq AND m.created_at >= :joined_at)
)
```

Applied identically to:
1. `list_messages_page` (initial feed and older-page pagination)
2. `search_messages` (`US-34` in-conversation search, plus `m.kind = 'user_message' AND m.deleted_at IS NULL`)
3. `quoted_message` visibility projection (`is_visible_to_viewer = false` whenever the quoted original fails the predicate -> `body_snippet = None`, jump disabled)
4. Sidebar `latest` lateral join (`list_conversations`, `get_conversation_for_member`, `search_combined`)
5. Sidebar `unread` lateral join (plus `m.kind = 'user_message' AND m.sender_id <> :viewer_id AND m.seq > COALESCE(cm.last_read_seq, 0)`)

### 2.2. Live Dynamic System Notice Formatting (`US-04` Continuity)

When projecting a row where `m.kind = 'system_notice'` (`JOIN users actor ON actor.id = m.sender_id`, `LEFT JOIN users target ON target.id = m.system_target_user_id`):
- `group_created` -> `f"{actor.display_name} created the group"`
- `group_renamed` -> `f"{actor.display_name} renamed the group to {m.system_new_group_name}"`
- `member_added` -> `f"{actor.display_name} added {target.display_name}"` (fallback to `m.body` if `target` is null)

### 2.3. Unified Sidebar Visibility & Quick Filters

A conversation `c` appears in `u`'s sidebar (`list_conversations`) iff:
- `cm.user_id = :user_id AND cm.is_hidden = FALSE`
- AND:
  - `(c.type = 'dm' AND (cm.opened_at IS NOT NULL OR c.last_message_at IS NOT NULL OR cm.last_isolated_message_at IS NOT NULL))`
  - `OR (c.type = 'group' AND cm.status = 'active')`
- Quick filter clauses:
  - `all`: both DMs and groups
  - `dm`: `c.type = 'dm'`
  - `groups`: `c.type = 'group'`
  - `unread`: `COALESCE(unread.unread_count, 0) > 0`
- Ordering: `ORDER BY effective_activity_at DESC, c.id ASC` (unchanged deterministic tie-breaker).
- `can_modify_messages`:
  - For `c.type = 'dm'`: `NOT EXISTS (bidirectional user_blocks between u and partner)` (unchanged from `007`).
  - For `c.type = 'group'`: `cm.status = 'active'` (blocks NEVER restrict shared groups per `INV-7`).

### 2.4. Deterministic Group Member List Ordering (`A-003`)

```sql
SELECT
    cm.user_id AS id,
    u.display_name,
    u.username,
    cm.role,
    cm.joined_at
FROM conversation_members cm
JOIN users u ON u.id = cm.user_id
WHERE cm.conversation_id = :conversation_id
  AND cm.status = 'active'
ORDER BY
    CASE WHEN cm.role = 'admin' THEN 0 ELSE 1 END ASC,
    lower(u.display_name) ASC,
    u.username_normalized ASC,
    u.id ASC
```

---

## 3. State Transitions & Atomic Transactions

### 3.1. Group Membership Lifecycle State Machine

```text
  [Not a Member]
        │
        ├─ create_group (creator) ──────────► [Active · Admin] (joined_after_seq = NULL)
        ├─ create_group (selected) ─────────► [Active · Regular Member] (joined_after_seq = NULL)
        └─ add_group_members (by Admin) ────► [Active · Regular Member] (joined_after_seq = current_max_seq)
                                                      │
                                                      ▼  (Sprint 7 — 009-groups-governance-and-departures)
                                              [Left / Removed] (left_at = now_utc, is_read_only = True)
```

### 3.2. Atomic `create_group` Transaction

1. Validate `name` (`1..100` single-line) and optional `description` (`0..500` multi-line; empty -> `None`).
2. Deduplicate `member_ids`; reject if `creator_id` is in `member_ids` or if `len(target_ids) < 1` or `len(target_ids) > 99`.
3. Query `users` for `target_ids`: if any ID does not exist -> reject `400 group_invalid_members` (`"One or more selected users could not be found."`).
4. Call `blocking_queries.has_any_blocker_among(blocked_id=creator_id, candidate_blocker_ids=target_ids)`: if `True` -> reject `403 group_member_not_allowed` (`"Some selected users cannot be added to this group."`).
5. Insert `conversations` row (`type='group'`, `group_name`, `group_description`, `created_by_user_id=creator_id`, `created_at=now_utc`, `last_message_at=now_utc`).
6. Insert `conversation_members` rows in deterministic `user_id` order: creator with `role='admin'`, all `target_ids` with `role='member'`, all `status='active'`, `joined_at=now_utc`, `joined_after_seq=NULL`.
7. Insert 1 `messages` row (`kind='system_notice'`, `system_notice_type='group_created'`, `sender_id=creator_id`, `body=f"{creator_display_name} created the group"`, `created_at=now_utc`).
8. Commit, then broadcast `group_created` to all initial active members.

### 3.3. Atomic `update_group` Transaction

1. Validate `name` and optional `description` (`422` on invalid, zero mutations).
2. Lock `conversations` row (`WHERE id = :id AND type = 'group' FOR UPDATE`). If missing -> `404 conversation_unavailable`.
3. Fetch caller's `conversation_members` row (`status = 'active'`). If missing -> `404 conversation_unavailable`. If `role != 'admin'` -> `403 group_admin_required`.
4. Compare `trimmed_name != current_name` and `normalized_desc != current_desc`:
   - Neither changed -> commit no-op, emit 0 notices, emit 0 WS events.
   - Description changed only -> update `group_description` only (do NOT touch `last_message_at`), commit, broadcast `group_updated` (`action='description_updated'`, `system_notice=null`) to all active members.
   - Name changed (with or without description change) -> compute `effective_now = max(now_utc, current_last_message_at or created_at)`, update `group_name`, `group_description`, and `last_message_at = effective_now`, insert 1 `messages` row (`kind='system_notice'`, `system_notice_type='group_renamed'`, `sender_id=actor_id`, `system_new_group_name=trimmed_name`, `created_at=effective_now`), commit, broadcast `group_updated` (`action='renamed'`, `system_notice=...`) to all active members.

### 3.4. Atomic `add_group_members` Transaction

1. Deduplicate `user_ids`; reject if empty (`422`) or contains `actor_id` (`409 group_member_already_exists`).
2. Lock `conversations` row (`WHERE id = :id AND type = 'group' FOR UPDATE`) — serializes concurrent additions against the 100-member cap. If missing -> `404 conversation_unavailable`.
3. Load all active members of `conversation_id` (`status = 'active'`). If `actor_id` not in active members -> `404 conversation_unavailable`. If caller's `role != 'admin'` -> `403 group_admin_required`.
4. Check duplicates: if `target_ids & active_member_ids` is non-empty -> `409 group_member_already_exists` (`"One or more selected users are already members of this group."`).
5. Check capacity: if `len(active_member_ids) + len(target_ids) > 100` -> `409 group_member_limit_reached` (`"This group has reached its 100-member limit."`).
6. Verify all `target_ids` exist in `users` (`400 group_invalid_members` if any missing).
7. Call `blocking_queries.has_any_blocker_among(blocked_id=actor_id, candidate_blocker_ids=target_ids)`: if `True` -> `403 group_member_not_allowed` (`"Some selected users cannot be added to this group."`).
8. Read `current_max_seq = COALESCE(MAX(seq), 0)` from `messages` for `conversation_id` and compute `effective_now = max(now_utc, current_last_message_at or created_at)`.
9. Insert `conversation_members` rows for each target (sorted deterministically by `lower(display_name), username_normalized, id`) with `role='member'`, `status='active'`, `joined_at=effective_now`, `joined_after_seq=current_max_seq`.
10. Insert **one** `messages` row per added member (`kind='system_notice'`, `system_notice_type='member_added'`, `sender_id=actor_id`, `system_target_user_id=target.id`, `body=f"{actor_display_name} added {target.display_name}"`, `created_at=effective_now`).
11. Update `conversations.last_message_at = effective_now`.
12. Commit, then broadcast `group_members_added` to every current active member (both existing and newly added).

---

## 4. Backend & Frontend Domain Models

### 4.1. Backend Domain Entities (`conversations/domain/entities.py` & `messaging/domain/entities.py`)

- `GroupRole = Literal["admin", "member"]`
- `MembershipStatus = Literal["active", "left", "removed"]`
- `GroupMemberEntry`: `id: UUID`, `display_name: str`, `username: str`, `role: GroupRole`, `joined_at: datetime`
- `GroupDetail`: `id: UUID`, `name: str`, `description: str | None`, `created_at: datetime`, `active_member_count: int`, `max_members: int = 100`, `viewer_role: GroupRole`, `members: list[GroupMemberEntry]`
- `ConversationSummary` *(extended)*: `partner: DirectoryUserEntry | None` (non-null for DMs, `None` for groups), additive `group_description: str | None = None`, `active_member_count: int | None = None`, `viewer_role: GroupRole | None = None`, `last_message_sender_display_name: str | None = None`, `last_message_kind: Literal["user_message", "system_notice"] | None = None`
- `ParticipantVisibility` *(extended)*: additive `joined_at: datetime | None = None`, `joined_after_seq: int | None = None`, `is_read_only: bool = False`
- `MessageRecord` *(extended)*: additive `kind: Literal["user_message", "system_notice"] = "user_message"`, `system_notice_type: str | None = None`, `system_target_user_id: UUID | None = None`, `system_new_group_name: str | None = None`

### 4.2. Frontend Client Models & Query Keys

- **TanStack Query keys**:
  - Existing: `["conversations", filter]`, `["conversations", "detail", id]`, `["messages", id]`, `["message-search", id, query]`, `["directorySearch", query]`, `["combinedSearch", query]`
  - New: `GROUP_DETAIL_QUERY_KEY = ["group-detail"] as const` -> `["group-detail", conversationId]`
- **Zero new `localStorage` keys**: All group modals, drawer state, and selections live purely in React state; message drafts continue in `useDraftStore` (in-memory Zustand).
