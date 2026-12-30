# Phase 1 Data Model: Presence, Typing Indicators, and Delivery/Read Receipts

**Feature**: `010-presence-typing-and-receipts`  
**Date**: 2026-12-30  
**Spec**: [spec.md](spec.md) · **Research**: [research.md](research.md)

---

## 1. PostgreSQL Schema Changes (Alembic Migration `0015_presence_and_receipts.py`)

- **Revision**: `0015_presence_and_receipts`
- **Down revision**: `0014_member_interval_checks` (verified Alembic head on disk)

### 1.1. `users` Table Extension (`last_seen_at`)

| Column | Type | Nullable | Default | Constraints |
| --- | --- | --- | --- | --- |
| `last_seen_at` | `TIMESTAMPTZ` | `YES` | `NULL` | `ck_users_last_seen_after_created`: `last_seen_at IS NULL OR last_seen_at >= created_at` |

- **Semantics**: Populated authoritatively in server UTC when a user's active WebSocket connection count drops from `>= 1` to `0` (`INV-2`). Never updated on REST polling or heartbeats (Constitution Principle IV). Existing and brand-new users start with `last_seen_at = NULL` until their first disconnect.

### 1.2. `messages` Table Extension (`receipt_status`)

| Column | Type | Nullable | Default | Constraints |
| --- | --- | --- | --- | --- |
| `receipt_status` | `VARCHAR(16)` | `NO` | `'sent'` | `ck_messages_receipt_status_valid`: `receipt_status IN ('sent', 'delivered', 'read')` |

- **Semantics**: Monotonic aggregate receipt status (`'sent' < 'delivered' < 'read'`) for non-deleted `user_message` rows (`INV-6`).
  - For `kind = 'system_notice'` or `deleted_at IS NOT NULL`: API/UI suppresses receipt display (`receipt_status` exposed as `null` in `MessageItemResponse`).
  - For blocked DM isolated messages (`visible_only_to_user_id IS NOT NULL`): permanently stays `'sent'` (`INV-4`).
  - Existing pre-migration `user_message` rows default cleanly to `'sent'` (safe backward-compatible default without fabricating historical timestamps).

### 1.3. New Table: `message_receipts`

| Column | Type | Nullable | Default | Constraints / Keys |
| --- | --- | --- | --- | --- |
| `message_id` | `UUID` | `NO` | — | `PRIMARY KEY (message_id, recipient_user_id)`, `FK -> messages.id ON DELETE CASCADE` |
| `recipient_user_id` | `UUID` | `NO` | — | `PRIMARY KEY (message_id, recipient_user_id)`, `FK -> users.id ON DELETE CASCADE` |
| `delivered_at` | `TIMESTAMPTZ` | `NO` | `now()` | Authoritative server UTC timestamp when the message reached `>= 1` active session of `recipient_user_id` |
| `read_at` | `TIMESTAMPTZ` | `YES` | `NULL` | Authoritative server UTC timestamp when `recipient_user_id` viewed the conversation past `message_id` |

- **Check Constraints**:
  - `ck_message_receipts_read_after_delivered`: `read_at IS NULL OR read_at >= delivered_at`
- **Indexes**:
  - Primary key index `(message_id, recipient_user_id)` covers per-message receipt lookups, group **Message details** joins, and aggregate receipt recalculation.
  - `idx_message_receipts_recipient_msg` on `(recipient_user_id, message_id)` covers reconnection delivery catch-up (`NOT EXISTS` / `LEFT JOIN` for a connecting user).
  - Partial index `idx_messages_conv_pending_receipts` on `messages (conversation_id, seq)` `WHERE kind = 'user_message' AND deleted_at IS NULL AND visible_only_to_user_id IS NULL AND receipt_status <> 'read'` keeps reconnection delivery catch-up, read-cursor receipt updates, and group departure recalculation fast (`O(log n + pending)`) on Neon Free Tier.

### 1.4. Test Truncation Update

- Add `message_receipts` to `TRUNCATE` in `backend/tests/conftest.py` (before `messages`).

---

## 2. Deterministic Eligibility & Aggregate Receipt Calculations

### 2.1. Eligible Active Recipient Set `E(m)` (`INV-6`, `INV-7`, `INV-8`)

For any non-deleted, non-isolated `user_message` `m` (`m.kind = 'user_message' AND m.deleted_at IS NULL AND m.visible_only_to_user_id IS NULL`):

- **Direct Message (`conversations.type = 'dm'`)**:
  - `E(m) = { partner_id }` if `is_blocked_between(m.sender_id, partner_id) == false` (note: blocked-period sends already have `visible_only_to_user_id = m.sender_id`, so they never enter `E(m)`).
  - If `m` was sent before a block existed and was undelivered/unread, `E(m)` still only advances when `partner_id` actually receives/reads it while unblocked (and if `partner_id` already received/read it before the block, monotonicity preserves the recorded state).
- **Group Conversation (`conversations.type = 'group'`)**:
  ```sql
  SELECT cm.user_id
  FROM conversation_members cm
  WHERE cm.conversation_id = :conversation_id
    AND cm.status = 'active'
    AND cm.user_id <> :sender_id
    AND EXISTS (
      SELECT 1
      FROM group_membership_intervals gmi
      WHERE gmi.conversation_id = cm.conversation_id
        AND gmi.user_id = cm.user_id
        AND gmi.is_discarded = FALSE
        AND :message_seq > gmi.start_seq
        AND :message_created_at >= gmi.start_at
        AND (gmi.end_seq IS NULL OR :message_seq <= gmi.end_seq)
    )
  ```
  - Automatically excludes: sender `A`, departed/removed members (`status <> 'active'`), post-send joiners (`m.seq <= gmi.start_seq`), and re-added members for whom `m.seq` fell in an absence gap or discarded interval.

### 2.2. Aggregate `receipt_status` Transition Function (`INV-6`, `INV-7`)

Given current `m.receipt_status` and `E(m)` with `total = |E(m)|`:
1. If `total == 0`: **no transition** (`m.receipt_status` remains unchanged — stays `'sent'` in 1-member groups and never falsely becomes `'read'` when all unread recipients depart).
2. Let `delivered_count = |{ u in E(m) : message_receipts(m.id, u).delivered_at IS NOT NULL }|` and `read_count = |{ u in E(m) : message_receipts(m.id, u).read_at IS NOT NULL }|`.
3. Compute candidate status:
   - If `read_count == total`: candidate = `'read'`
   - Else if `delivered_count == total`: candidate = `'delivered'`
   - Else: candidate = `'sent'`
4. Apply monotonically (`'sent' < 'delivered' < 'read'`):
   - `new_status = max_lattice(m.receipt_status, candidate)`.
   - Persist `UPDATE messages SET receipt_status = :new_status WHERE id = :m_id AND receipt_status <> :new_status` only when `new_status > m.receipt_status`.

### 2.3. Group Message Details Projection (`INV-8`, `A-004`)

For `GET /api/v1/conversations/{conversation_id}/messages/{message_id}/details` (authorized strictly for active group member `current_user_id == m.sender_id` on non-deleted `user_message`):
- Query `E(m)` joined with `users` (live `display_name`, immutable `username`) and `LEFT JOIN message_receipts mr ON mr.message_id = m.id AND mr.recipient_user_id = cm.user_id`.
- Partition into two strictly disjoint sets covering `E(m)`:
  - `read_by`: rows where `mr.read_at IS NOT NULL`, ordered by `(mr.read_at DESC, lower(u.display_name) ASC, u.id ASC)`.
  - `unread_by`: rows where `mr.read_at IS NULL`, ordered by `(lower(u.display_name) ASC, u.id ASC)`.

---

## 3. Ephemeral In-Memory Runtime State Models (`realtime` Module)

### 3.1. `UserPresenceState` (Derived from `InMemoryRealtimeBroker` + `users.last_seen_at`)

| Field | Source | Lifecycle |
| --- | --- | --- |
| `user_id: UUID` | Authenticated user | Permanent |
| `active_session_count: int` | `len(broker._by_user.get(user_id, ()))` | Ephemeral in-memory; increments on WS register, decrements on WS unregister |
| `is_online: bool` | `active_session_count >= 1` | Ephemeral in-memory |
| `last_seen_at: datetime \| None` | `users.last_seen_at` (PostgreSQL UTC) | Persisted only on `1 -> 0` transition |

**State Transitions**:
- `0 -> 1` (first WS connects): `is_online = True` -> broadcast `presence_updated(is_online=True, last_seen_at=None)` to online unblocked DM partners.
- `k -> k+1` (`k >= 1`) or `k -> k-1` (`k >= 2`): remains `is_online = True` -> no broadcast, no DB write.
- `1 -> 0` (last WS disconnects, signs out via `disconnect_sessions`/`disconnect_user`, hits `close_connection`, or is evicted in `_deliver` — triggered centrally by `InMemoryRealtimeBroker.unregister_connection` when `_by_user[user_id]` empties): `is_online = False`, persist `users.last_seen_at = now_utc`, clear all active typing entries for `user_id`, broadcast `presence_updated(is_online=False, last_seen_at=now_utc)` to online unblocked DM partners.

### 3.2. `TypingEntry` (`InMemoryTypingTracker`)

| Field | Type | Notes |
| --- | --- | --- |
| `conversation_id: UUID` | `UUID` | Scoped to one active conversation |
| `user_id: UUID` | `UUID` | Active participant who emitted `typing_start` |
| `display_name: str` | `str` | Live `users.display_name` at signal time |
| `started_at_utc: datetime` | `datetime` | Server UTC timestamp when continuous typing began (preserved across refresh pulses for stable ordering `A-003`) |
| `expires_at_mono: float` | `float` | `time.monotonic() + 5.0` (`TYPING_TTL_SECONDS`) |
| `expiry_task: asyncio.Task[None]` | `asyncio.Task` | Cancels/reschedules on refresh; removes entry & broadcasts `typing_updated` on timeout |

**State Transitions**:
- `typing_start` (authorized active member, unblocked DM): insert or refresh `expires_at_mono` (preserving `started_at_utc`), broadcast `typing_updated` if newly added or `display_name` changed.
- `typing_stop` / `send_message` / `leave_group` / `remove_group_member` / `block_user` / `1 -> 0` WS disconnect / `5.0s` expiry: remove entry, cancel timer, broadcast updated sorted `typers` list to remaining active participants.

---

## 4. Frontend Client State Models

### 4.1. `usePresenceTypingStore` (Zustand, strictly in-memory, cleared on sign-out)

- `presenceByUserId: Record<string, PartnerPresence | null>`: live overrides from `presence_updated` events (seeded from `ConversationSummaryResponse.partner_presence`, reset on WS reconnect invalidation).
- `typingByConversationId: Record<string, readonly TypingUser[]>`: live sorted typers per `conversationId` from `typing_updated` events (excluding `currentUserId`, cleared on `user_blocked`, `group_updated` departure, WS disconnect, and sign-out).

### 4.2. Additive Frontend DTO Fields

- `ConversationSummary` / `ConversationSummaryResponse`: `partnerPresence?: PartnerPresence | null` (`{ isOnline: boolean; lastSeenAt: string | null } | null`, strictly for DMs; `null` for groups and blocked DMs).
- `MessageItemResponse` / `UserMessageFeedItem`: `receiptStatus?: "sent" | "delivered" | "read" | null` (`null` for `system_notice` and deleted messages).
- `MessageDetailsResponse` (TanStack Query key `["message-details", conversationId, messageId]`):
  - `message_id`, `conversation_id`, `receipt_status`, `read_by: MessageReaderEntry[]`, `unread_by: MessageUnreadMemberEntry[]`.
