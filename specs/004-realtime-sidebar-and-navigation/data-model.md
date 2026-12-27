# Data Model: Realtime Sidebar and Navigation

**Feature**: `004-realtime-sidebar-and-navigation` | **Date**: 2026-12-26 | **Spec**: [spec.md](spec.md)

This document defines the minimal PostgreSQL schema delta (Alembic migration `0004_realtime_sidebar_and_read_state.py`), derived SQL read projections, in-memory ephemeral broker/ticket structures, and client-side view/navigation state models for Sprint 3. All persisted tables from migrations `0001`–`0003` (`users`, `device_sessions`, `password_reset_tokens`, `conversations`, `conversation_members`, `messages`) remain 100% backward compatible.

---

## 1. PostgreSQL Schema Delta (`0004_realtime_sidebar_and_read_state.py`)

*Revises: `0003_direct_messages_messages`*

### 1.1 `conversation_members` (altered — read marker columns)

Adds the single chronological read cursor per `(conversation_id, user_id)` pair (`INV-6`, `R-04`).

| Column | Type | Nullable | Default | Constraints | Purpose |
| --- | --- | --- | --- | --- | --- |
| `conversation_id` | `UUID` | NO | — | PK, FK → `conversations.id` (`ON DELETE CASCADE`) | *(Existing `0003`)* |
| `user_id` | `UUID` | NO | — | PK, FK → `users.id` (`ON DELETE CASCADE`) | *(Existing `0003`)* |
| `joined_at` | `TIMESTAMPTZ` | NO | `now()` | — | *(Existing `0003`)* |
| `opened_at` | `TIMESTAMPTZ` | YES | `NULL` | `opened_at IS NULL OR opened_at >= joined_at` | *(Existing `0003`)* |
| **`last_read_seq`** | **`BIGINT`** | **YES** | **`NULL`** | **`ck_conversation_members_last_read_seq_nonneg`**: `last_read_seq IS NULL OR last_read_seq >= 0` | Monotonic single chronological read cursor referencing `messages.seq`. `NULL` indicates no messages have been marked read yet. |
| **`last_read_at`** | **`TIMESTAMPTZ`** | **YES** | **`NULL`** | **`ck_conversation_members_last_read_at_requires_seq`**: `last_read_at IS NULL OR last_read_seq IS NOT NULL` | Server-recorded UTC timestamp when `last_read_seq` last advanced (prepared for `010` read receipts). |

**State invariants**:
- `last_read_seq` is **monotonically non-decreasing**: updates execute `GREATEST(COALESCE(last_read_seq, 0), :effective_seq)` where `:effective_seq` is clamped server-side to `<= MAX(messages.seq)` for that conversation.
- `last_read_at` updates to `now_utc` strictly when `COALESCE(last_read_seq, 0) < :effective_seq` (with `effective_seq == 0` treated as a no-op since PostgreSQL `Identity` `seq` starts at `1`).
- Conversations with zero messages (`MAX(seq)` is `NULL`) leave both columns `NULL` (no-op).

### 1.2 New Indexes

| Index Name | Table | Definition | Purpose |
| --- | --- | --- | --- |
| `idx_conversations_effective_activity` | `conversations` | `(COALESCE(last_message_at, created_at) DESC, id ASC)` | Fast keyset pagination and deterministic ordering for the unified sidebar and combined search (`INV-3`, `R-06`). |
| `idx_messages_conversation_seq_sender` | `messages` | `(conversation_id, seq DESC, sender_id)` | Fast index-assisted `unread_count` / `first_unread_seq` aggregation and latest visible message preview lookup (`R-04`, `R-05`). |

*Note*: Existing indexes `idx_messages_conversation_created_seq` and `idx_conversation_members_user_id` from `0003` remain untouched.

---

## 2. Derived SQL Read Projections (Authoritative Server-Side)

### 2.1 `ConversationSummary` (Unified Sidebar Row)

Computed per viewer `user_id` for visible conversations (`type = 'dm'` AND `(cm.opened_at IS NOT NULL OR c.last_message_at IS NOT NULL)` in `004`; extends seamlessly to `type = 'group'` in `008`).

| Field | Type | Calculation / Rule |
| --- | --- | --- |
| `id` | `UUID` | `conversations.id` |
| `type` | `"dm" \| "group"` | `conversations.type` (`"dm"` strictly in `004` production) |
| `title` | `str` | DM partner `users.display_name` (preserves consecutive internal spaces); future group name in `008` |
| `partner` | `DirectoryUserEntry` | `{ id, display_name, username }` (original-casing immutable `username` for `@` matching and UI) |
| `created_at` | `datetime` (UTC) | `conversations.created_at` |
| `last_message_at` | `datetime \| None` (UTC) | `conversations.last_message_at` |
| `effective_activity_at` | `datetime` (UTC) | `COALESCE(c.last_message_at, c.created_at)` — primary DESC sort key (`INV-3`) |
| `last_message_preview` | `str \| None` | Latest message `body` via `LATERAL` (`ORDER BY created_at DESC, seq DESC LIMIT 1`), line breaks collapsed to single spaces, truncated to `200` Unicode code points (`"…"` appended if truncated). `None` if 0 messages (or cleared DM seam in `005`). Viewer-neutral (no `"You: "` prefix stored/sent by server). |
| `last_message_sender_id` | `UUID \| None` | `sender_id` of that latest visible message (`None` if 0 messages) |
| `unread_count` | `int` (`>= 0`) | `COUNT(*)` of `messages m` where `m.conversation_id = c.id AND m.sender_id <> :user_id AND m.seq > COALESCE(cm.last_read_seq, 0)` |
| `first_unread_seq` | `int \| None` | `MIN(m.seq)` over the exact same unread predicate (`None` when `unread_count == 0`). Pinpoints the true first unread message even when `unread_count` exceeds the initial 50-message page. |
| `last_read_seq` | `int \| None` | `cm.last_read_seq` |

**Future-sprint visibility seams** (documented only — NOT active until those specs land):
- `005-dm-hide-and-clear`: add `AND (cm.cleared_at IS NULL OR m.created_at > cm.cleared_at)` to both the preview `LATERAL` and unread aggregate; suppress hidden DMs unless reopened or new activity arrives.
- `008-groups-creation-and-membership`: add `AND m.created_at >= cm.joined_at` for `type = 'group'` visibility boundaries and include group name in `title` and system notices in preview.

**Deterministic sort & keyset cursor**:
- Order: `effective_activity_at DESC, c.id ASC`.
- Cursor format: base64url-encoded JSON `[effective_activity_at_iso_utc, id_uuid]`.
- Keyset predicate for next page: `(effective_activity_at < :cursor_ts) OR (effective_activity_at = :cursor_ts AND c.id > :cursor_id)`.
- Filter predicates (applied in SQL over the viewer's full authorized set before pagination):
  - `all`: all visible conversations
  - `dm`: `c.type = 'dm'`
  - `groups`: `c.type = 'group'` (always empty `[]` in `004` production)
  - `unread`: `unread_count > 0`

### 2.2 `CombinedSearchResult` (`GET /api/v1/search?q=...`)

Input normalized via existing `normalize_directory_query(raw_query)` (`003` `INV-2`):
- Empty / whitespace-only / lone `"@"` → `{ conversations: [], users: [] }` (zero DB queries).
- `\x00` → `422 validation_error`.
- Single leading `"@"` → `username_only = True`; `%`, `_`, `\` escaped literally.

| Section | Cap | Matching Rule | Ordering | Deduplication |
| --- | --- | --- | --- | --- |
| `conversations` | `20` | Visible conversations where DM partner matches `username_normalized LIKE :pat ESCAPE '\'` (or `lower(display_name) LIKE :pat ESCAPE '\'` when not `username_only`). Never matches `messages.body`. | `effective_activity_at DESC, c.id ASC` | One row per conversation |
| `users` | `20` | `users` matching same pattern with `u.id <> :viewer_id` | `lower(display_name) ASC, username_normalized ASC, u.id ASC` | `NOT EXISTS` visible DM between `:viewer_id` and `u.id` (`cm.opened_at IS NOT NULL OR c.last_message_at IS NOT NULL`). Empty 0-message DM opened solely by partner keeps initiator in `users` until first message (`003` `INV-3`). |

### 2.3 Atomic Read-Cursor Advance (`POST /api/v1/conversations/{id}/read`)

```sql
-- Step 1: resolve current conversation max seq (0 if empty).
SELECT COALESCE(MAX(seq), 0) FROM messages WHERE conversation_id = :cid;

-- Step 2: if max_seq > 0, compute effective_seq = max_seq (if omitted) or LEAST(requested_seq, max_seq).
-- If effective_seq == 0 (no messages read yet, since Identity seq starts at 1), treat as a no-op
-- returning current state without updating last_read_at or emitting read_state_updated.
UPDATE conversation_members
SET last_read_seq = GREATEST(COALESCE(last_read_seq, 0), :effective_seq),
    last_read_at = CASE
        WHEN COALESCE(last_read_seq, 0) < :effective_seq THEN :now_utc
        ELSE last_read_at
    END
WHERE conversation_id = :cid
  AND user_id = :uid
RETURNING last_read_seq, last_read_at, (last_read_seq = :effective_seq) AS updated_to_target;
```

Only emit `read_state_updated` when `last_read_seq` strictly increased (determined by comparing previous value before update).

---

## 3. Ephemeral In-Memory Backend Structures (`app/modules/realtime/`)

Zero PostgreSQL tables are added for real-time transport; all structures live in memory within the single Uvicorn worker (`Constitution Principle IV`).

### 3.1 `WsTicketRecord` (`InMemoryWsTicketStore`)

| Field | Type | Rule |
| --- | --- | --- |
| `token_hash` (key) | `str` | SHA-256 hex digest of 256-bit CSPRNG `secrets.token_urlsafe(32)` |
| `user_id` | `UUID` | Authenticated ticket owner |
| `session_id` | `UUID` | Exact `device_sessions.id` that requested the ticket |
| `session_expires_at` | `datetime` (UTC) | Snapshot of `device_sessions.expires_at` |
| `expires_at` | `float` (monotonic) | `now + 30.0` seconds |

- Bounded capacity: `max_entries = 10_000` (FIFO eviction of oldest entries after pruning expired tickets).
- Consumption: atomic `pop(token_hash)` verifying `monotonic_now < expires_at` (single-use guaranteed).

### 3.2 `ClientConnection` (`InMemoryRealtimeBroker`)

| Field | Type | Rule |
| --- | --- | --- |
| `connection_id` | `UUID` | Unique per WebSocket connection |
| `websocket` | `WebSocket` | Starlette/FastAPI active WebSocket |
| `user_id` | `UUID` | Indexed in `_by_user: dict[UUID, set[ClientConnection]]` |
| `session_id` | `UUID` | Indexed in `_by_session: dict[UUID, set[ClientConnection]]` |
| `session_expires_at` | `datetime` (UTC) | Updated in memory on token refresh; checked before every event send (`now_utc >= session_expires_at` → close `4401` and drop) |
| `send_lock` | `asyncio.Lock` | Serializes frames per socket with `5.0s` send timeout |

---

## 4. Client-Side State Models (Frontend — Zero New Storage Keys)

`localStorage` remains strictly `rtc_refresh_token` (`001`).

### 4.1 `SidebarFilterState` (in `AppShell` React state)

- Type: `"all" | "dm" | "groups" | "unread"` (default `"all"`).
- Lifecycle:
  - **Preserved** during combined search typing/clearing, selecting a conversation, desktop switching, and mobile `←` Back.
  - **Reset to `"all"`** on full page reload and on returning from `/settings` via `"Back to app"`.

### 4.2 `VisitReadTracker` (per active conversation visit in `ConversationPanel` / `MessageFeed`)

| Field | Type | Purpose |
| --- | --- | --- |
| `conversationId` | `string` | Resets cleanly whenever active conversation changes |
| `visitFirstUnreadSeq` | `number \| null` | Captured once on open from summary `first_unread_seq`; immutable for the visit so the `"Unread messages"` divider stays pinned directly above the true first unread message even if new messages arrive or the unread badge clears |
| `visitUnreadCountAtOpen` | `number` | Snapshot of `unread_count` at open |
| `hasLoadedFirstUnread` | `boolean` (derived) | `visitFirstUnreadSeq === null \|\| (loadedItems.length > 0 && loadedItems[0].seq <= visitFirstUnreadSeq) \|\| !hasMore` |
| `highestSeenBottomSeq` | `number \| null` | Updated on open (newest loaded `seq`), when sending own message, or when arriving/scrolling near bottom (`<= 120px`); **never** updated while scrolled upward, ensuring newly arrived messages during upward reading remain unread if scrolling up triggers clearing of earlier unread |
| `pendingNewCount` | `number` | Count of incoming messages from other participants arriving while `distanceFromBottom > 120`; drives the indicator on `"Jump to latest"`; reset to `0` on reaching bottom / clicking `"Jump to latest"` |
| `lastRequestedReadSeq` | `number` | Single-flight deduplication guard avoiding duplicate `POST .../read` calls |

### 4.3 `VisitReadTracker` State Transitions

```text
Open conversation (unread == 0):
  visitFirstUnreadSeq = null, divider hidden, read cursor unchanged

Open conversation (unread > 0, fits in initial page):
  visitFirstUnreadSeq = summary.first_unread_seq
  hasLoadedFirstUnread = true
  -> Render "Unread messages" divider above first msg with sender != me && seq >= visitFirstUnreadSeq
  -> Immediately call POST .../read { last_read_seq: newestLoadedSeq } (clears badge across tabs)
  -> Keep divider visible for entire visit

Open conversation (unread > 50, extends above initial page):
  visitFirstUnreadSeq = summary.first_unread_seq
  hasLoadedFirstUnread = false
  -> Open at bottom (newest message); badge stays at full count (e.g., 60); divider hidden
  -> On incoming message at bottom: gentle auto-scroll; do NOT call POST .../read (badge -> 61); highestSeenBottomSeq advances to 61
  -> User scrolls up to load older page containing visitFirstUnreadSeq:
       hasLoadedFirstUnread becomes true -> render "Unread messages" divider
       when firstUnreadMessage element enters viewport -> POST .../read { last_read_seq: highestSeenBottomSeq }
       (clears 1..61 while preserving any msg 62+ that arrived while scrolled up!)

Incoming message while scrolled up (distanceFromBottom > 120):
  -> scrollTop strictly preserved (zero yanking)
  -> pendingNewCount += 1 (indicator shown on "Jump to latest")
  -> Do NOT advance highestSeenBottomSeq; do NOT call POST .../read

Click "Jump to latest" (or scroll manually to <= 120px):
  -> Scroll immediately to bottom; hide button; pendingNewCount = 0
  -> If hasLoadedFirstUnread -> POST .../read { last_read_seq: newestLoadedSeq }

Send own message (from any scroll position):
  -> visitFirstUnreadSeq = null (divider dismissed)
  -> Scroll to bottom; pendingNewCount = 0
  -> POST .../read { last_read_seq: createdMessage.seq } (if needed)

Leave conversation / mobile Back / reload:
  -> Discard VisitReadTracker completely
```

---

## 5. Compatibility Notes

- Migrations `0001`–`0003` are untouched; `0004` adds nullable columns and indexes only, with a clean reversible `downgrade()` dropping both indexes and both columns.
- `users`, `device_sessions`, `password_reset_tokens`, `conversations`, and `messages` table schemas are unchanged.
- `GET /api/v1/users/search` remains intact for `003` backend backward compatibility.
- Existing `003` `ConversationSummaryResponse` fields (`id`, `type`, `partner`, `created_at`, `last_message_at`) are preserved identically; new fields are strictly additive.
