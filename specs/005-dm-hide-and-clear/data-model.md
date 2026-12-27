# Data Model: Direct Message Hide and Clear

**Feature**: `005-dm-hide-and-clear` | **Date**: 2026-12-27 | **Spec**: [spec.md](spec.md)

This document defines the additive PostgreSQL schema changes (Alembic migration `0007_dm_hide_and_clear.py`), derived SQL projections, atomic state transitions, and frontend state models required for `US-12` and `US-13`. All existing `001`–`004` tables and invariants remain intact.

---

## 1. Database Schema Changes (Alembic Migration `0007_dm_hide_and_clear`)

**Revision ID**: `0007_dm_hide_and_clear`  
**Down Revision**: `0006_read_state_temporal_check`

### 1.1 Extended Table: `conversation_members`

Represents **Direct Message Participant State** (`spec.md` §`Key Entities`), uniquely scoped to one `(conversation_id, user_id)` pair.

| Column | Type | Nullable | Default | Constraints / Notes |
| --- | --- | --- | --- | --- |
| `conversation_id` | `UUID` | `NOT NULL` | — | Existing PK, FK `conversations.id ON DELETE CASCADE` |
| `user_id` | `UUID` | `NOT NULL` | — | Existing PK, FK `users.id ON DELETE CASCADE` |
| `joined_at` | `TIMESTAMPTZ` | `NOT NULL` | `now()` | Existing |
| `opened_at` | `TIMESTAMPTZ` | `NULL` | `NULL` | Existing (`>= joined_at`) |
| `last_read_seq` | `BIGINT` | `NULL` | `NULL` | Existing (`>= 0`) |
| `last_read_at` | `TIMESTAMPTZ` | `NULL` | `NULL` | Existing (`>= joined_at`, requires `last_read_seq IS NOT NULL`) |
| **`is_hidden`** *(new)* | `BOOLEAN` | `NOT NULL` | `FALSE` | `TRUE` excludes DM from this user's sidebar and existing-conversations search |
| **`cleared_at`** *(new)* | `TIMESTAMPTZ` | `NULL` | `NULL` | Monotonic server UTC clear cutoff (`INV-2`); never moves backward, never reverts to `NULL` |
| **`cleared_before_seq`** *(new)* | `BIGINT` | `NULL` | `NULL` | Deterministic `seq` tie-breaker captured under conversation lock at Clear (`>= 0`) |

**New Check Constraints** (added `NOT VALID` then `VALIDATE CONSTRAINT`, matching `0004` zero-downtime migration convention):
- `ck_conversation_members_cleared_before_seq_nonneg`: `CHECK (cleared_before_seq IS NULL OR cleared_before_seq >= 0)`
- `ck_conversation_members_cleared_pair`: `CHECK ((cleared_at IS NULL AND cleared_before_seq IS NULL) OR (cleared_at IS NOT NULL AND cleared_before_seq IS NOT NULL))`

**New Index** (created via `CREATE INDEX CONCURRENTLY IF NOT EXISTS` inside `autocommit_block()`):
- `idx_conversation_members_user_visible`: `ON conversation_members (user_id, conversation_id) WHERE is_hidden = FALSE` — accelerates visible sidebar listing (`list_visible_dms`) and combined search deduplication (`search_combined`) on Neon Free Tier.

### 1.2 Unchanged Tables

- `conversations`: Unchanged. `last_message_at` and `created_at` remain shared across both participants; Clear does NOT alter `conversations.last_message_at` so the other participant's sidebar and the clearing user's existing sort position/activity timestamp remain invariant (`INV-1`, `FR-007`).
- `messages`: Unchanged. Clear never deletes rows from `messages`, preserving 100% of the other participant's history (`INV-1`). Existing `idx_messages_conversation_created_seq (conversation_id, created_at DESC, seq DESC)` directly serves the `(m.created_at, m.seq) > (cm.cleared_at, cm.cleared_before_seq)` cutoff predicate.
- `users`, `device_sessions`, `password_reset_tokens`: Unchanged.

---

## 2. Authoritative Visibility & Projection Rules

### 2.1 Per-User Message Visibility Predicate (`INV-2`, `FR-008`, `FR-009`)

For participant `u` with membership row `cm` on `conversation_id`, a message `m` is visible to `u` if and only if:

```sql
cm.cleared_at IS NULL
OR (m.created_at, m.seq) > (cm.cleared_at, COALESCE(cm.cleared_before_seq, 0))
```

This single predicate governs:
1. `MessagingRepository.list_messages_page` (`GET /api/v1/conversations/{id}/messages` initial load and `before` keyset pagination).
2. `ConversationsRepository.list_visible_dms` (`latest` preview LATERAL join and `unread` count/first-unread LATERAL join).
3. `ConversationsRepository.get_conversation_for_member` (`latest` and `unread` LATERAL joins).
4. `ConversationsRepository.get_participant_summaries_for_message` (`unread` LATERAL join for `message_created` WebSocket push).
5. `ConversationsRepository.mark_conversation_read` (`unread` count/first-unread calculation).
6. `ConversationsRepository.search_combined` (`latest` and `unread` LATERAL joins on matching visible conversations).
7. Sprint 5 in-conversation search (`US-34`, `007-message-actions-and-search`) via the shared `ParticipantVisibility` / `apply_message_visibility_cutoff` seam (`R-08`).

### 2.2 Sidebar Visibility & Combined Search Deduplication (`INV-3`, `FR-013`, `FR-015`)

- **Visible in sidebar (`list_visible_dms`)**:
  `c.type = 'dm' AND cm.is_hidden = FALSE AND (cm.opened_at IS NOT NULL OR c.last_message_at IS NOT NULL)` (plus `COALESCE(unread.unread_count, 0) > 0` when `filter = 'unread'`).
- **Combined search (`search_combined`)**:
  - `conversations` section: requires `cm.is_hidden = FALSE AND (cm.opened_at IS NOT NULL OR c.last_message_at IS NOT NULL)`. Hidden DMs are excluded.
  - `users` (`People`) section: excludes `u` only if a DM exists with `cm.is_hidden = FALSE AND (cm.opened_at IS NOT NULL OR c.last_message_at IS NOT NULL)`. Therefore, a partner whose DM is hidden (`cm.is_hidden = TRUE`) appears in `People` (and not in `Conversations`), preserving strict deduplication (`004` `INV-5`) and search-based reappearance (`FR-015`).

---

## 3. Atomic State Transitions

### 3.1 State Machine (`Direct Message Participant State`)

```text
[Visible, Un-cleared] (is_hidden=false, cleared_at=NULL)
   │
   ├── Hide ──────────────────────────► [Hidden, Un-cleared] (is_hidden=true, cleared_at=NULL)
   │                                       │  (last_read_seq & unread_count UNCHANGED)
   │                                       ├── Reopen (search / direct link) ──► [Visible, Un-cleared] (+ dm_unhidden)
   │                                       └── Partner sends message ──────────► [Visible, Un-cleared] (+ message_created, unread = k + 1)
   │
   └── Clear (confirmed) ─────────────► [Visible, Cleared] (is_hidden=false, cleared_at=t1, cleared_before_seq=s1)
                                           │  (last_read_seq >= s1, unread_count=0, preview=NULL, sort pos unchanged)
                                           ├── Clear again (idempotent) ───────► [Visible, Cleared] (cleared_at=max(t1,t2), cleared_before_seq=max(s1,s2))
                                           ├── New message (A or B, seq > s1) ─► Visible as 1st message on A; full thread on B
                                           └── Hide ───────────────────────────► [Hidden, Cleared] (is_hidden=true, cleared_at=t1, cleared_before_seq=s1)
                                                                                    ├── Reopen (search / direct link) ──► [Visible, Cleared] (empty feed, cutoff preserved)
                                                                                    └── Partner sends message (seq > s1) ► [Visible, Cleared] (reappears at top with fresh message)
```

### 3.2 Hide Mutation (`ConversationsRepository.hide_conversation`)

1. Lock member row: `SELECT is_hidden FROM conversation_members WHERE conversation_id = :cid AND user_id = :uid FOR UPDATE`. If missing → `None` (`404 conversation_unavailable`).
2. Compute `changed = not bool(row.is_hidden)`. If `changed`, execute `UPDATE conversation_members SET is_hidden = TRUE WHERE conversation_id = :cid AND user_id = :uid`.
3. Commit. No other columns or rows are modified.
4. Post-commit: if `changed` is `True`, `RealtimeBroker.publish_to_user(current_user_id, dm_hidden)` (matching `ReadStateResult.advanced` and `OpenDmResult.unhidden` to avoid redundant WS events on idempotent retries).

### 3.3 Clear Mutation (`ConversationsRepository.clear_conversation`)

1. Lock conversation row first (matching `create_message_and_touch_conversation` lock order to prevent deadlocks):
   `SELECT id FROM conversations WHERE id = :cid AND type = 'dm' FOR UPDATE`. If missing → `None` (`404 conversation_unavailable`).
2. Lock member row:
   `SELECT joined_at, last_read_seq, last_read_at, cleared_at, cleared_before_seq FROM conversation_members WHERE conversation_id = :cid AND user_id = :uid FOR UPDATE`. If missing → `None` (`404 conversation_unavailable`).
3. Read current conversation ceiling:
   `SELECT COALESCE(MAX(seq), 0) AS max_seq, MAX(created_at) AS max_created_at FROM messages WHERE conversation_id = :cid`.
4. Compute monotonic cutoff:
   - `effective_cleared_at = max(v for v in (prev_cleared_at, now_utc, max_created_at) if v is not None)`
   - `effective_cleared_seq = max(prev_cleared_before_seq or 0, max_seq)`
5. Update `conversation_members` for `(cid, uid)`:
   - `cleared_at = :effective_cleared_at`
   - `cleared_before_seq = :effective_cleared_seq`
   - If `max_seq > 0`:
     - `last_read_seq = GREATEST(COALESCE(last_read_seq, 0), :max_seq)`
     - `last_read_at = CASE WHEN COALESCE(last_read_seq, 0) < :max_seq THEN GREATEST(:now_utc, joined_at) ELSE last_read_at END`
6. Commit. `is_hidden`, `conversations.last_message_at`, `messages`, and the other participant's row are untouched.
7. Post-commit: `RealtimeBroker.publish_to_user(current_user_id, dm_cleared)`.

### 3.4 Un-hide on Reopen (`ConversationsRepository.get_or_create_dm`)

- Before upserting caller's `conversation_members` row on an existing DM, check (or return via `RETURNING` / pre-select under lock) whether `is_hidden` was `TRUE`.
- On conflict for caller:
  - `opened_at = COALESCE(opened_at, GREATEST(EXCLUDED.opened_at, joined_at))`
  - `is_hidden = FALSE`
- Never modifies `cleared_at`, `cleared_before_seq`, `last_read_seq`, or `last_read_at`.
- Returns `(conversation_id, created, unhidden)`. If `unhidden` is `True`, service publishes `dm_unhidden` to `current_user_id`.

### 3.5 Automatic Un-hide & Cutoff-Safe Timestamp on Incoming Message (`MessagingRepository.create_message_and_touch_conversation`)

- Under the existing `conversations` `FOR UPDATE` lock:
  1. Compute `max_cleared_at` across `conversation_members` for `:cid` (`SELECT MAX(cleared_at) FROM conversation_members WHERE conversation_id = :cid`) and clamp `effective_created_at = max(v for v in (created_at, datetime.now(UTC), max_cleared_at) if v is not None)` before inserting `MessageModel`. This guarantees any message committed after a concurrent `clear_conversation` satisfies `(m.created_at, m.seq) > (cm.cleared_at, cm.cleared_before_seq)`.
  2. Insert `MessageModel` with `created_at = effective_created_at` and update `conversations.last_message_at`.
  3. Execute `UPDATE conversation_members SET is_hidden = FALSE WHERE conversation_id = :cid AND is_hidden = TRUE`.
- Post-commit: existing `message_created` broadcast delivers the updated `ConversationSummary` to each participant's active sessions.

---

## 4. Domain Entities & Frontend State Models

### 4.1 Backend Domain Entities (`conversations/domain/entities.py`)

- `ConversationSummary`: add optional `is_hidden: bool = False`.
- `OpenDmResult`: add `unhidden: bool = False`.
- `ParticipantVisibility(conversation_id: UUID, cleared_at: datetime | None, cleared_before_seq: int | None)`.
- `HideConversationResult(conversation_id: UUID, is_hidden: bool, changed: bool)`.
- `ClearConversationResult(conversation_id: UUID, cleared_at: datetime, cleared_before_seq: int, last_read_seq: int | None, unread_count: int)`.

### 4.2 Frontend State Models

- `ConversationSummaryResponse` (`features/conversations/types.ts`): add optional `is_hidden?: boolean`.
- `HideConversationResponse` & `ClearConversationResponse` (`features/conversations/types.ts`).
- `useRealtimeControlStore` (`features/realtime/control-store.ts`, lightweight Zustand store aligned with `useDraftStore` and `useAuthStore`):
  - `clearGenerationById: Record<string, number>` — incremented via `bumpClearGeneration(conversationId)` on local Clear success and `dm_cleared` WS event; read by `AppShell` into `<MessageFeed key={`${activeConversation.id}:${clearGeneration}`} />` so visit-scoped unread divider and `"Jump to latest"` state reset immediately (`FR-006`, `INV-4`) with zero `<Outlet />` prop drilling while `RealtimeProvider` stays mounted above `<Outlet />` (keeping WS alive on `/settings`).
  - `hiddenHandler: ((conversationId: string) => void) | null` + `registerHiddenHandler` / `notifyConversationHidden` — `AppShell` registers its clean active-view closure handler on mount (and unregisters on unmount) so `dm_hidden` in `event-handlers.ts` immediately closes the active view cleanly without `"That conversation is not available."` and resets mobile focus/refs.
- `AppShell` local UI state:
  - `clearDialogConversation: ConversationSummary | null` — controls `ClearConversationDialog` visibility and target DM.
  - `isMenuOpen: boolean` (or active overlay tracking) — prevents `AppShell`'s global `Escape` listener from deselecting the active conversation while a menu or confirmation dialog is open (`INV-8`).
- `useDraftStore` (`features/messaging/draft-store.ts`): existing `clearDraft(conversationId)` invoked on Hide success, Clear confirm success, `dm_hidden`, and `dm_cleared` (`FR-022`, `INV-5`).
