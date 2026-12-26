# Data Model: Direct Messages and Text Core (`003-direct-messages-and-text-core`)

**Date**: 2026-12-26  
**Feature**: `003-direct-messages-and-text-core`  
**Database**: PostgreSQL 17 (local Docker / CI) & Neon PostgreSQL Free Tier (production, PgBouncer transaction pooling)  
**ORM / Migrations**: SQLAlchemy 2.0 async (`asyncpg`) + Alembic  
**Migration**: `backend/alembic/versions/0003_direct_messages_and_messages.py` (`down_revision = "0002_hardening_idx_and_checks"`)  
**Time standard**: All persisted timestamps are `TIMESTAMPTZ` stored and evaluated authoritatively in UTC.

---

## Entity-Relationship Overview

```mermaid
erDiagram
    USERS ||--o{ CONVERSATIONS : "creates / participates (low, high)"
    USERS ||--o{ CONVERSATION_MEMBERS : joins
    CONVERSATIONS ||--|{ CONVERSATION_MEMBERS : has
    CONVERSATIONS ||--o{ MESSAGES : contains
    USERS ||--o{ MESSAGES : authors

    USERS {
        uuid id PK "existing (0001)"
        varchar_50 display_name "existing (0001)"
        varchar_30 username "existing (0001)"
        varchar_30 username_normalized UK "existing (0001)"
    }

    CONVERSATIONS {
        uuid id PK
        varchar_16 type "dm only in 003"
        uuid dm_user_low_id FK "NOT NULL, < dm_user_high_id"
        uuid dm_user_high_id FK "NOT NULL"
        uuid created_by_user_id FK "NOT NULL"
        timestamptz created_at "NOT NULL UTC"
        timestamptz last_message_at "NULL until 1st msg"
    }

    CONVERSATION_MEMBERS {
        uuid conversation_id PK, FK
        uuid user_id PK, FK
        timestamptz joined_at "NOT NULL UTC"
        timestamptz opened_at "NULL until opened by user"
    }

    MESSAGES {
        uuid id PK
        bigint seq UK "IDENTITY monotonic tie-breaker"
        uuid conversation_id FK "NOT NULL"
        uuid sender_id FK "NOT NULL"
        text body "1..2000 Unicode code points"
        timestamptz created_at "NOT NULL UTC"
    }
```

---

## 1. Existing Entity Reused: `users` (User Directory Entry Projection)

Owned by `accounts` (`001-accounts-and-sessions`, migration `0001_accounts_and_sessions.py`). **Zero schema alterations** in `003`.

- **Read-only projection (`DirectoryUserEntry`)** exposed to authenticated users:
  - `id` (`UUID`): immutable identifier
  - `display_name` (`str`): authoritative display name (1–50 Unicode code points, consecutive internal spaces preserved)
  - `username` (`str`): immutable username (original letter casing preserved; client renders `@username`)
- **Explicitly excluded from projection**: `email`, `email_normalized`, `password_hash`, `created_at`, `updated_at`, `username_normalized`.
- **Search query semantics (`INV-2`, `FR-002`–`FR-007`)**:
  - `q_trimmed = q.strip()`
  - If `q_trimmed.startswith("@")`: `at_mode = True`, `q_match = q_trimmed[1:]` (matches `username_normalized` only)
  - Else: `at_mode = False`, `q_match = q_trimmed` (matches `username_normalized` OR `lower(display_name)`)
  - If `len(q_match) == 0`: return `[]` immediately (no DB table scan)
  - Literal LIKE escaping: `escaped = q_match.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")`, pattern `f"%{escaped}%"` with `ESCAPE '\\'`
  - Always filter `users.id != current_user_id`
  - Deterministic sort: `ORDER BY lower(users.display_name) ASC, users.username_normalized ASC, users.id ASC`
  - Bounded cap: `LIMIT 20` (`MAX_DIRECTORY_RESULTS = 20`)

---

## 2. `conversations` (Direct Message Conversation)

Represents a permanent, unique 1-on-1 direct message conversation between two distinct registered users.

### Fields

| Column | PostgreSQL Type | Nullable | Default | Constraints / Notes |
| --- | --- | --- | --- | --- |
| `id` | `UUID` | NO | `gen_random_uuid()` | Primary key |
| `type` | `VARCHAR(16)` | NO | `'dm'` | `CHECK (type = 'dm')` in `003` (`008` widens to `IN ('dm', 'group')` and relaxes DM pair columns) |
| `dm_user_low_id` | `UUID` | NO | — | FK → `users.id` (`ON DELETE CASCADE`); smaller UUID of `{A, B}` |
| `dm_user_high_id` | `UUID` | NO | — | FK → `users.id` (`ON DELETE CASCADE`); larger UUID of `{A, B}` |
| `created_by_user_id` | `UUID` | NO | — | FK → `users.id` (`ON DELETE CASCADE`); user who first initiated the DM |
| `created_at` | `TIMESTAMPTZ` | NO | `now()` | Server UTC creation timestamp |
| `last_message_at` | `TIMESTAMPTZ` | YES | `NULL` | Server UTC timestamp of newest message; `NULL` until the first message is persisted |

### Relationships

- **Many-to-1** with `users` via `dm_user_low_id`, `dm_user_high_id`, and `created_by_user_id`.
- **1-to-many** (always strictly 2 rows for `'dm'`) with `conversation_members` (`ON DELETE CASCADE`).
- **1-to-many** with `messages` (`ON DELETE CASCADE`).

### Database Constraints & Indexes

- `PRIMARY KEY (id)`
- `UNIQUE CONSTRAINT uq_conversations_dm_pair (dm_user_low_id, dm_user_high_id)` — guarantees strictly 1 DM per unordered pair `{A, B}`, even under concurrent creation (`INV-3`, `FR-010`)
- `CHECK CONSTRAINT ck_conversations_type_dm CHECK (type = 'dm')`
- `CHECK CONSTRAINT ck_conversations_dm_pair_ordered CHECK (dm_user_low_id < dm_user_high_id)` — enforces canonical ordering and strictly forbids self-chat (`A == B`) at the DB layer (`INV-3`, `FR-011`)
- `CHECK CONSTRAINT ck_conversations_last_msg_after_create CHECK (last_message_at IS NULL OR last_message_at >= created_at)`
- `INDEX idx_conversations_dm_user_low_id (dm_user_low_id)` — FK cascade & lookup index
- `INDEX idx_conversations_dm_user_high_id (dm_user_high_id)` — FK cascade & lookup index
- `INDEX idx_conversations_created_by_user_id (created_by_user_id)` — FK cascade index

### State Transitions

```mermaid
stateDiagram-v2
    [*] --> initiated_empty : User A opens DM with B (last_message_at = NULL; visible in A's sidebar)
    initiated_empty --> opened_empty_both : User B opens DM with A via directory (B.opened_at set; visible in both sidebars)
    initiated_empty --> active : First message sent (last_message_at != NULL; visible in both sidebars)
    opened_empty_both --> active : First message sent (last_message_at != NULL)
    active --> active : Subsequent messages update last_message_at = GREATEST(...)
```

### Canonical Pair Calculation & Race-Safe Upsert

```text
low_id, high_id = (a, b) if a < b else (b, a)   # PostgreSQL UUID total ordering matches Python UUID <
```

1. Inside one DB transaction:
   ```sql
   INSERT INTO conversations (type, dm_user_low_id, dm_user_high_id, created_by_user_id, created_at)
   VALUES ('dm', :low_id, :high_id, :caller_id, :now_utc)
   ON CONFLICT (dm_user_low_id, dm_user_high_id) DO NOTHING
   RETURNING id;
   ```
2. If 0 rows returned (existing DM or concurrent winner just committed):
   ```sql
   SELECT id FROM conversations
   WHERE dm_user_low_id = :low_id AND dm_user_high_id = :high_id;
   ```
3. Ensure both `conversation_members` rows exist and mark caller as having opened the DM:
   - Caller row: `INSERT ... (conversation_id, user_id, joined_at, opened_at) VALUES (:cid, :caller_id, :now_utc, :now_utc) ON CONFLICT (conversation_id, user_id) DO UPDATE SET opened_at = COALESCE(conversation_members.opened_at, EXCLUDED.opened_at)`
   - Partner row: `INSERT ... (conversation_id, user_id, joined_at, opened_at) VALUES (:cid, :partner_id, :now_utc, NULL) ON CONFLICT (conversation_id, user_id) DO NOTHING`
4. Commit and return conversation summary hydrated with partner's live `users.display_name` and `users.username`.

---

## 3. `conversation_members` (Membership & Pre-First-Message Visibility)

Tracks participation in a conversation and per-user sidebar visibility for empty (`0`-message) DMs (`FR-008`, `FR-013`, `INV-3`).

### Fields

| Column | PostgreSQL Type | Nullable | Default | Constraints / Notes |
| --- | --- | --- | --- | --- |
| `conversation_id` | `UUID` | NO | — | PK part 1; FK → `conversations.id` (`ON DELETE CASCADE`) |
| `user_id` | `UUID` | NO | — | PK part 2; FK → `users.id` (`ON DELETE CASCADE`) |
| `joined_at` | `TIMESTAMPTZ` | NO | `now()` | Server UTC membership creation timestamp |
| `opened_at` | `TIMESTAMPTZ` | YES | `NULL` | UTC time user explicitly opened the DM via directory; `NULL` for passive partner until first message or explicit open |

### Database Constraints & Indexes

- `PRIMARY KEY (conversation_id, user_id)`
- `INDEX idx_conversation_members_user_id (user_id, conversation_id)` — powers `GET /api/v1/conversations` sidebar query efficiently
- `CHECK CONSTRAINT ck_conversation_members_opened_after_join CHECK (opened_at IS NULL OR opened_at >= joined_at)`

### Sidebar Visibility Query Rule (`FR-008`, `FR-013`, `INV-3`, `A-007`)

A DM conversation `c` appears in signed-in user `u`'s sidebar (`GET /api/v1/conversations`) **iff**:
- A row exists in `conversation_members` for `(c.id, u.id)`, **AND**
- `(cm.opened_at IS NOT NULL OR c.last_message_at IS NOT NULL)`.

Ordering in `003` (`A-007`):
- `ORDER BY lower(partner.display_name) ASC, partner.username_normalized ASC, c.id ASC` (deterministic; `004-realtime-sidebar-and-navigation` upgrades this to live activity ordering using `COALESCE(c.last_message_at, c.created_at) DESC`).

---

## 4. `messages` (Plain-Text Message)

Represents a durable, immutable plain-text message inside a conversation (`003` scope; edit/delete columns arrive in `007`).

### Fields

| Column | PostgreSQL Type | Nullable | Default | Constraints / Notes |
| --- | --- | --- | --- | --- |
| `id` | `UUID` | NO | `gen_random_uuid()` | Primary key |
| `seq` | `BIGINT` | NO | `GENERATED ALWAYS AS IDENTITY` | Unique monotonic tie-breaker for simultaneous UTC timestamps (`INV-5`) |
| `conversation_id` | `UUID` | NO | — | FK → `conversations.id` (`ON DELETE CASCADE`) |
| `sender_id` | `UUID` | NO | — | FK → `users.id` (`ON DELETE CASCADE`) |
| `body` | `TEXT` | NO | — | Plain text only, outer whitespace trimmed, internal spaces and newlines preserved, `1..2000` Unicode code points |
| `created_at` | `TIMESTAMPTZ` | NO | `now()` | Authoritative server UTC send timestamp |

### Relationships

- **Many-to-1** with `conversations` via `conversation_id`.
- **Many-to-1** with `users` via `sender_id`.

### Database Constraints & Indexes

- `PRIMARY KEY (id)`
- `UNIQUE CONSTRAINT uq_messages_seq (seq)`
- `CHECK CONSTRAINT ck_messages_body_len CHECK (char_length(body) BETWEEN 1 AND 2000)` — PostgreSQL `char_length()` counts Unicode characters (code points), matching `INV-4`
- `CHECK CONSTRAINT ck_messages_body_not_blank CHECK (btrim(body) <> '')`
- `INDEX idx_messages_conversation_created_seq (conversation_id, created_at DESC, seq DESC)` — powers newest-page-first and keyset older-page pagination (`FR-021`, `R-04`)
- `INDEX idx_messages_sender_id (sender_id)` — FK cascade hygiene index (matching `0002`)

### Validation Rules (Enforced at Application Boundary before Persistence)

1. **`body` (`INV-4`, `FR-014`–`FR-016`, `FR-019`)**:
   - Trim leading and trailing whitespace only (`raw.strip()` in Python / `raw.trim()` in TypeScript).
   - Preserve all internal spaces, tabs, and newline characters verbatim (multi-line paragraphs allowed).
   - Normalize? **No** — preserve exact Unicode characters (including emojis, ZWJ sequences, formatting symbols like `*`, `_`, `#`, `~`, `` ` ``).
   - Reject if `len(body) == 0` (`422 validation_error`, `field_errors.body = ["Message cannot be empty."]`).
   - Reject if `len(body) > 2000` (`422 validation_error`, `field_errors.body = ["Message cannot exceed 2,000 characters."]`).
   - Never strip or interpret HTML/Markdown tags; frontend renders strictly as React text nodes + safe `http://`/`https://` anchors.
2. **Sender authorization (`INV-1`, `FR-001`, `FR-012`)**:
   - Verified server-side: `(conversation_id, current_user.id)` MUST exist in `conversation_members`; otherwise reject with `404 conversation_unavailable` (`"That conversation is not available."`).
3. **Side effect on send (same DB transaction)**:
   ```sql
   UPDATE conversations
   SET last_message_at = GREATEST(COALESCE(last_message_at, :created_at), :created_at)
   WHERE id = :conversation_id;
   ```

### Keyset Pagination Query & Cursor Calculation (`R-04`)

- Cursor payload: JSON `{"created_at": "<ISO-8601 UTC>", "seq": <int>}`, UTF-8 encoded with URL-safe base64 (padding optional on decode).
- First page (`before` omitted):
  ```sql
  SELECT m.id, m.seq, m.conversation_id, m.sender_id, m.body, m.created_at, u.display_name
  FROM messages m
  JOIN users u ON u.id = m.sender_id
  WHERE m.conversation_id = :cid
  ORDER BY m.created_at DESC, m.seq DESC
  LIMIT :limit_plus_one;
  ```
- Older page (`before` decoded to `cursor_created_at`, `cursor_seq`):
  ```sql
  SELECT m.id, m.seq, m.conversation_id, m.sender_id, m.body, m.created_at, u.display_name
  FROM messages m
  JOIN users u ON u.id = m.sender_id
  WHERE m.conversation_id = :cid
    AND (m.created_at, m.seq) < (:cursor_created_at, :cursor_seq)
  ORDER BY m.created_at DESC, m.seq DESC
  LIMIT :limit_plus_one;
  ```
- `has_more = len(rows) > limit`; slice `page_rows = rows[:limit]`; reverse `page_rows` to chronological ascending `(created_at ASC, seq ASC)` for API response; if `has_more`, set `next_cursor = encode_cursor(page_rows[0].created_at, page_rows[0].seq)` (the oldest message in the returned chronological slice).
- Note: Joining `users.display_name` ensures edits made under `US-04` always propagate automatically (`001` `INV-1`).

---

## 5. Client-Only Entities & Deterministic Calculations

### `DraftStore` (In-Memory Zustand Store — Zero Persistence)

- Path: `frontend/src/features/messaging/draft-store.ts`
- State: `drafts: Record<string, string>` (keyed by `conversationId`).
- Lifecycle: preserved across conversation switches and mobile `←` Back during the active signed-in session; deleted per conversation on successful send; cleared entirely on sign-out (`AuthBootstrap` `onSignedOut` callback) and automatically cleared on full page reload (`FR-014`). Zero `localStorage` / `sessionStorage` writes.

### `DaySeparator` (Deterministic Client Calculation — `FR-023`, `A-002`)

Given authoritative UTC timestamp `isoUtc` and viewer local clock `now`:
1. Convert both to local calendar day tuples `(getFullYear(), getMonth(), getDate())`.
2. Compute whole-day difference between UTC-midnight representations of those local tuples: `dayDiff = Math.round((todayLocalDayUtcMs - msgLocalDayUtcMs) / 86_400_000)`.
3. Label:
   - `dayDiff === 0` → `"Today"`
   - `dayDiff === 1` → `"Yesterday"`
   - Otherwise → `new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric" }).format(date)` (e.g., `"21 December 2026"`).
4. Emit a `DaySeparator` before the first visible message and whenever consecutive messages have different local calendar day keys (`YYYY-MM-DD`).

### `BubbleTimeDisplay` (24-Hour Format — `FR-024`, `A-002`)

- Compact bubble time: `Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(date)` (e.g., `"00:05"`, `"14:05"`).
- Full inspectable date/time: `"{day} {Month} {year}, {HH}:{MM}"` (e.g., `"21 December 2026, 14:05"`).

### `ConversationFeedItem` (Frontend Discriminated Union — `FR-026`)

See [contracts/feed-integration-seam.md](contracts/feed-integration-seam.md) for the exact TypeScript contract covering `user_message` and `system_notice` items.

---

## Forward Compatibility with Downstream Specs (`004`–`012`)

- `004-realtime-sidebar-and-navigation`: adds `last_message_preview` query projection, live activity sort (`COALESCE(last_message_at, created_at) DESC`), unread read-marker column on `conversation_members`, and WebSocket push events reusing `messages.seq` and `conversations.id`.
- `005-dm-hide-and-clear`: adds `hidden_at` and `cleared_before_at` (or `cleared_before_seq`) columns to `conversation_members`.
- `006-blocking-and-privacy`: checks `blocks` table inside `messaging` send path (silently isolating blocked sender's message without updating blocker's copy or `last_message_at`).
- `007-message-actions-and-search`: adds `edited_at`, `deleted_at`, `reply_to_message_id` columns on `messages` (preserving `id`, `seq`, `created_at` untouched).
- `008-groups-creation-and-membership`: widens `ck_conversations_type_dm` to `IN ('dm', 'group')`, makes `dm_user_low_id`/`dm_user_high_id` nullable for groups, adds group metadata columns (`name`, `description`), adds `role`/`left_at` to `conversation_members`, and introduces `system_notice` persistence rows.
- `010-presence-typing-and-receipts`: attaches receipt status to `messages` / `conversation_members` without changing `messages` primary keys or `seq`.
- `012-offline-recovery`: uses `(created_at, seq)` keyset cursor for reconnect catch-up.
