# Data Model: Blocking and Privacy

**Feature**: `006-blocking-and-privacy` | **Date**: 2026-12-27 | **Spec**: [spec.md](spec.md)

This document defines the additive PostgreSQL schema changes (Alembic migration `0008_blocking_and_privacy.py`), unified message-visibility and sidebar-activity predicates, atomic state transitions, and frontend state models for `US-06`, `US-08`, and `US-09`. All existing `001`–`005` tables and invariants remain intact.

---

## 1. Database Schema Changes (Alembic Migration `0008_blocking_and_privacy`)

**Revision ID**: `0008_blocking_and_privacy`  
**Down Revision**: `0007_dm_hide_and_clear` *(planned in `specs/005-dm-hide-and-clear/data-model.md`, landing ahead of `006` implementation)*

### 1.1 New Table: `user_blocks`

Represents **User Block Relationship** (`spec.md` §`Key Entities`), directionally scoped to an ordered pair `(blocker_user_id, blocked_user_id)`.

| Column | Type | Nullable | Default | Constraints / Notes |
| --- | --- | --- | --- | --- |
| `blocker_user_id` | `UUID` | `NOT NULL` | — | PK (part 1), FK `users.id ON DELETE CASCADE` |
| `blocked_user_id` | `UUID` | `NOT NULL` | — | PK (part 2), FK `users.id ON DELETE CASCADE` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` | `now()` | Authoritative server UTC block timestamp |

**Constraints**:
- Primary Key `pk_user_blocks`: `(blocker_user_id, blocked_user_id)` — enforces idempotent uniqueness per ordered pair (`INV-6`) while keeping `(A, B)` and `(B, A)` independent for mutual blocking (`INV-4`).
- `ck_user_blocks_no_self_block`: `CHECK (blocker_user_id <> blocked_user_id)` — enforces zero self-blocking at the database layer (`INV-1`, `FR-002`).

**Indexes**:
- `idx_user_blocks_blocker_created`: `ON user_blocks (blocker_user_id, created_at DESC, blocked_user_id ASC)` — serves `GET /api/v1/blocks` in deterministic most-recently-blocked-first order (`A-002`).
- `idx_user_blocks_blocked_user_id`: `ON user_blocks (blocked_user_id, blocker_user_id)` — serves reverse-direction lookups for `is_blocked_between(A, B)` and future `010` presence filtering.

---

### 1.2 Extended Table: `messages`

Extends **Direct Message Message Visibility** (`spec.md` §`Key Entities`) to isolate blocked-period send attempts strictly to the sender's own view (`INV-3`, `FR-007`, `FR-015`).

| Column | Type | Nullable | Default | Constraints / Notes |
| --- | --- | --- | --- | --- |
| *(existing `003` columns)* | — | — | — | `id`, `seq`, `conversation_id`, `sender_id`, `body`, `created_at` |
| **`visible_only_to_user_id`** *(new)* | `UUID` | `NULL` | `NULL` | FK `users.id ON DELETE CASCADE`. `NULL` = normal shared message; `= sender_id` = isolated blocked-period send visible strictly to `sender_id` forever (and fixed at `"Sent"` when `010` receipts arrive) |

**New Check Constraint** (added `NOT VALID` then `VALIDATE CONSTRAINT`):
- `ck_messages_visible_only_to_sender`: `CHECK (visible_only_to_user_id IS NULL OR visible_only_to_user_id = sender_id)`.

---

### 1.3 Extended Table: `conversation_members`

Tracks per-viewer isolated activity timestamp so blocked-period sends update the blocked user's own sidebar without altering `conversations.last_message_at` or leaking activity to the blocker (`INV-2`, `INV-3`, `FR-007`).

| Column | Type | Nullable | Default | Constraints / Notes |
| --- | --- | --- | --- | --- |
| *(existing `003`–`005` columns)* | — | — | — | `conversation_id`, `user_id`, `joined_at`, `opened_at`, `last_read_seq`, `last_read_at`, `is_hidden`, `cleared_at`, `cleared_before_seq` |
| **`last_isolated_message_at`** *(new)* | `TIMESTAMPTZ` | `NULL` | `NULL` | Latest UTC timestamp of an isolated blocked-period message sent by this `user_id` in this DM; never set for the blocker |

**New Check Constraint** (added `NOT VALID` then `VALIDATE CONSTRAINT`):
- `ck_conversation_members_isolated_after_join`: `CHECK (last_isolated_message_at IS NULL OR last_isolated_message_at >= joined_at)`.

### 1.4 Unchanged Tables

- `users`, `device_sessions`, `password_reset_tokens`, `conversations`: Unchanged. `conversations.last_message_at` remains the shared non-isolated message timestamp.

---

## 2. Authoritative Visibility & Projection Rules

### 2.1 Unified Per-User Message Visibility Predicate (`005` + `006`)

For viewer `u` with membership row `cm` on `conversation_id`, a message `m` is visible to `u` if and only if:

```sql
(m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = :user_id)
AND (
    cm.cleared_at IS NULL
    OR (m.created_at, m.seq) > (cm.cleared_at, COALESCE(cm.cleared_before_seq, 0))
)
```

This single predicate governs:
1. `MessagingRepository.list_messages_page` (initial load and `before` cursor pagination).
2. `ConversationsRepository.list_visible_dms` (`latest` preview and `unread` count/first-unread LATERAL joins).
3. `ConversationsRepository.get_conversation_for_member` (`latest` and `unread` LATERAL joins).
4. `ConversationsRepository.get_participant_summaries_for_message` (`unread` LATERAL join).
5. `ConversationsRepository.mark_conversation_read` (`max_seq` and `unread` queries).
6. `ConversationsRepository.clear_conversation` (`max_seq` and `max_created_at` queries).
7. `ConversationsRepository.search_combined` (`latest` and `unread` LATERAL joins).
8. Sprint 5 in-conversation search (`007-message-actions-and-search`) via the shared visibility helper.

### 2.2 Viewer-Scoped Sidebar Visibility & Activity Timestamp (`INV-3`, `INV-5`)

For viewer `u` with membership row `cm`:
- **Viewer last message timestamp**:
  ```sql
  NULLIF(
      GREATEST(
          COALESCE(c.last_message_at, '-infinity'::timestamptz),
          COALESCE(cm.last_isolated_message_at, '-infinity'::timestamptz)
      ),
      '-infinity'::timestamptz
  ) AS viewer_last_message_at
  ```
- **Viewer effective activity timestamp**:
  `COALESCE(viewer_last_message_at, c.created_at)`
- **Sidebar visibility predicate**:
  `c.type = 'dm' AND cm.is_hidden = FALSE AND (cm.opened_at IS NOT NULL OR c.last_message_at IS NOT NULL OR cm.last_isolated_message_at IS NOT NULL)`
- **Additional repository alignment rules (`ConversationsRepository`)**:
  - `list_visible_dms`: both `cursor_clause` and `ORDER BY` MUST use viewer-scoped `effective_activity_at` (`COALESCE(viewer_last_message_at, c.created_at)`) rather than raw `COALESCE(c.last_message_at, c.created_at)`.
  - `search_combined`: `users_stmt`'s `NOT EXISTS (...)` subquery MUST include `OR cm.last_isolated_message_at IS NOT NULL` (matching `conv_stmt` and `list_visible_dms`) so a DM with isolated sends never duplicates across `Conversations` and `People`.
  - `get_participant_summaries_for_message`: MUST select `cm.last_isolated_message_at`, compute `viewer_last_message_at` and `effective_activity_at` from `GREATEST(c.last_message_at, cm.last_isolated_message_at)`, and include `is_blocked_by_me` so an isolated `message_created` WS event carries accurate timestamps for the sender.
- **Viewer-only block indicator (`is_blocked_by_me`)**:
  ```sql
  EXISTS (
      SELECT 1
      FROM user_blocks ub
      WHERE ub.blocker_user_id = :user_id
        AND ub.blocked_user_id = u.id
  ) AS is_blocked_by_me
  ```
  - Strictly directional (`blocker_user_id = :user_id`). Never exposes whether `u.id` blocks `:user_id` (`INV-2`).

### 2.3 Blocked Users List Projection (`US-08`, `FR-018`–`FR-020`)

```sql
SELECT
    u.id AS id,
    u.display_name AS display_name,
    u.username AS username,
    ub.created_at AS blocked_at
FROM user_blocks ub
JOIN users u ON u.id = ub.blocked_user_id
WHERE ub.blocker_user_id = :user_id
ORDER BY ub.created_at DESC, ub.blocked_user_id ASC
```

Live `JOIN users` ensures `US-04` display-name updates appear immediately alongside unchanged original-casing `@username` (`INV-6`).

---

## 3. Atomic State Transitions

### 3.1 Directional Block State Machine (`(A, B)` independent of `(B, A)`)

```text
[Unblocked: blocks(A,B)=false]
   │
   ├── PUT /api/v1/blocks/B (A != B, B exists)
   │      ├── INSERT INTO user_blocks (A, B, now_utc) ON CONFLICT DO NOTHING RETURNING created_at
   │      ├── Zero changes to conversations, conversation_members (is_hidden, last_read_seq, cleared_at), or messages
   │      └── If inserted (changed=true): publish user_blocked strictly to A (0 events to B)
   │      ▼
   │   [Blocked: blocks(A,B)=true]
   │      ├── PUT /api/v1/blocks/B (repeat) ──► Idempotent 200 OK (changed=false, 0 WS events)
   │      ├── A sends DM to B ────────────────► Rejected 403 conversation_blocked
   │      ├── B sends DM to A (if !blocks(B,A)) ► Persisted with visible_only_to_user_id=B, cm_B.last_isolated_message_at updated,
   │      │                                       c.last_message_at untouched, cm_A.is_hidden untouched, WS message_created strictly to B
   │      ├── A hides/clears DM(A,B) ─────────► Works normally (005); block remains active
   │      └── DELETE /api/v1/blocks/B
   │             ├── DELETE FROM user_blocks WHERE blocker_user_id=A AND blocked_user_id=B
   │             ├── Pre-block history & B's isolated messages untouched (never retroactively delivered to A)
   │             └── If deleted (changed=true): publish user_unblocked strictly to A (0 events to B)
   │             ▼
   └──◄── [Unblocked: blocks(A,B)=false]
          └── DELETE /api/v1/blocks/B (repeat) ──► Idempotent 200 OK (changed=false, 0 WS events)
```

### 3.2 Send Message Under Active Block (`MessagingService.send_message`)

Under the existing `conversations` `FOR UPDATE` row lock in `create_message_and_touch_conversation`:
1. Resolve `partner_id` for the DM and query `BlockingRepository.get_block_state_between(sender_id, partner_id)`.
2. If `viewer_blocks_partner` (`blocks(sender, partner) == True`): rollback/raise `ConversationBlockedError` (`403 conversation_blocked`).
3. If `partner_blocks_viewer` (`blocks(partner, sender) == True`):
   - Compute `effective_created_at` clamped against `sender`'s `cleared_at` (never reading `partner`'s `cleared_at`).
   - Insert `MessageModel(..., visible_only_to_user_id=sender_id)`.
   - Update strictly `sender`'s `conversation_members` row: `is_hidden = FALSE`, `last_isolated_message_at = GREATEST(COALESCE(last_isolated_message_at, effective_created_at), effective_created_at)`.
   - Leave `conversations.last_message_at` and `partner`'s `conversation_members` row untouched.
   - Commit and publish `message_created` strictly to `sender_id` (0 events to `partner_id`).
4. Otherwise (normal send):
   - Existing `005` flow (`visible_only_to_user_id=None`, update `conversations.last_message_at`, un-hide hidden members, commit, publish `message_created` to both participants).

---

## 4. Domain Entities & Frontend State Models

### 4.1 Backend Domain Entities

- `blocking/domain/entities.py`:
  - `BlockedUserEntry(id: UUID, display_name: str, username: str, blocked_at: datetime)`
  - `BlockActionResult(blocked_user: BlockedUserEntry, changed: bool)`
  - `UnblockActionResult(unblocked_user_id: UUID, changed: bool)`
  - `BlockPairState(viewer_blocks_partner: bool, partner_blocks_viewer: bool)` with property `is_blocked_between -> bool` (`viewer_blocks_partner or partner_blocks_viewer`)
- `conversations/domain/entities.py`:
  - `ConversationSummary`: add optional `is_blocked_by_me: bool = False`.
- `messaging/domain/entities.py`:
  - `SendMessageOutcome(record: MessageRecord, isolated_to_sender: bool = False)` (internal repository return from `MessagingRepository.create_message_and_touch_conversation`, consumed by `MessagingService.send_message`; `MessagingService.send_message` continues returning `MessageRecord` and the API returns `MessageItemResponse` identically to preserve discretion).

### 4.2 Frontend State Models

- `features/blocking/types.ts`:
  - `BlockedUserEntry`, `BlockedUsersListResponse`, `BlockUserResponse`, `UnblockUserResponse`.
- `features/conversations/types.ts`, `features/conversations/api.ts` & `features/shell/conversation-data.tsx`:
  - Add optional `is_blocked_by_me?: boolean` (`ConversationSummaryResponse`), add optional `partnerId?: string` and `isBlockedByMe?: boolean` (`ConversationSummary`), and map `partnerId: dto.partner.id` and `isBlockedByMe: dto.is_blocked_by_me ?? false` in `toConversationSummary()`.
- `AppShell` local UI state:
  - `isProfilePopoverOpen: boolean` — controls `PartnerProfilePopover` visibility, deriving partner display name, `@username`, `partnerId`, and `isBlockedByMe` live from `activeConversation` (avoiding stale snapshots on live updates).
  - `blockDialogTarget: { userId: string; displayName: string; conversationId: string } | null` — controls `BlockUserDialog` visibility.
  - `isOverlayOpen` — includes `isProfilePopoverOpen` and `blockDialogTarget !== null` alongside `005`'s menu and clear dialog so `Escape` closes only the active overlay (`INV-10`).
- TanStack Query caches:
  - `["blocks"]`: `BlockedUsersListResponse` — updated on `useBlockUser`, `useUnblockUser`, `user_blocked`, and `user_unblocked`, and refetched on Account Settings mount/focus so `US-04` display-name updates reflect immediately (`FR-020`).
  - `["conversations", ...]` & `["conversations", "detail", id]`: updated strictly on `is_blocked_by_me` when blocking/unblocking (previews, timestamps, unread counts, and hidden status untouched).
