# Data Model: Message Actions and Search

**Feature**: `007-message-actions-and-search` | **Date**: 2026-12-28 | **Spec**: [spec.md](spec.md)

This document defines the PostgreSQL schema evolution (Alembic migration `0009_message_actions_and_search.py`), authoritative SQL predicates, message lifecycle state machine, atomic transactions, and frontend state extensions for `007-message-actions-and-search`.

---

## 1. Database Schema Changes (Alembic `0009_message_actions_and_search.py`)

**Revision chain**: `down_revision = "0008_blocking_and_privacy"` → `revision = "0009_message_actions_and_search"`.

### 1.1. `messages` Table Extensions

Existing table `messages` (created in `0003`, extended in `0008` with `visible_only_to_user_id`) adds three nullable columns:

| Column | Type | Nullable | Default | Constraints / Notes |
| --- | --- | --- | --- | --- |
| `edited_at` | `TIMESTAMPTZ` | `YES` | `NULL` | Set to authoritative `server_now_utc` when an edit changes trimmed text. Cleared to `NULL` on terminal deletion. Never alters `created_at`. |
| `deleted_at` | `TIMESTAMPTZ` | `YES` | `NULL` | Non-null marks terminal deleted state (`INV-2`). When set, `body` is atomically overwritten to `''` and `edited_at` to `NULL`. |
| `quoted_message_id` | `UUID` | `YES` | `NULL` | `FOREIGN KEY (quoted_message_id) REFERENCES messages(id) ON DELETE SET NULL`. References an earlier visible non-deleted message in the same conversation. |

#### Check Constraints (Updated / Added on `messages`)

- **Drop** legacy constraints `ck_messages_body_len` and `ck_messages_body_not_blank` (which required non-empty `body` unconditionally).
- **Add** `ck_messages_body_active_or_deleted`:
  ```sql
  (deleted_at IS NOT NULL AND body = '')
  OR (deleted_at IS NULL AND char_length(body) BETWEEN 1 AND 2000 AND btrim(body) <> '')
  ```
- **Add** `ck_messages_edited_after_created`:
  ```sql
  edited_at IS NULL OR edited_at >= created_at
  ```
- **Add** `ck_messages_deleted_after_created`:
  ```sql
  deleted_at IS NULL OR deleted_at >= created_at
  ```
- **Add** `ck_messages_no_self_quote`:
  ```sql
  quoted_message_id IS NULL OR quoted_message_id <> id
  ```

#### Indexes (Added on `messages`)

- `idx_messages_quoted_message_id`:
  ```sql
  CREATE INDEX idx_messages_quoted_message_id
  ON messages (quoted_message_id)
  WHERE quoted_message_id IS NOT NULL;
  ```
  *Purpose*: O(log n + k) lookup of all replies quoting a message when that original message is edited or deleted (`affected_reply_ids`).

*Downgrade safety*: `downgrade()` drops `idx_messages_quoted_message_id`, drops the four new check constraints, updates any deleted rows via `UPDATE messages SET body = 'This message was deleted' WHERE body = ''` so rows remain non-blank without data loss, drops `quoted_message_id`, `deleted_at`, and `edited_at`, and restores `ck_messages_body_len` and `ck_messages_body_not_blank`.

---

## 2. Authoritative Visibility, Search, and Preview Predicates

### 2.1. Shared Viewer Visibility Predicate (`apply_message_visibility_cutoff`)

Reused unchanged from `005`/`006` (`backend/app/modules/messaging/infrastructure/repository.py`):

```sql
(m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = :viewer_id)
AND (
    :cleared_at IS NULL
    OR (m.created_at, m.seq) > (:cleared_at, COALESCE(:cleared_before_seq, 0))
)
```

*Cross-sprint handoff (`A-004`)*: In Sprint 6 (`008`) and Sprint 7 (`009`), group membership interval predicates attach to this exact helper so feed pagination, quoted-original visibility checks, and in-conversation search remain 100% synchronized.

### 2.2. In-Conversation Search Predicate (`INV-5`, `FR-019`–`FR-021`)

For viewer `v`, open conversation `c`, and trimmed non-empty query `q` (`1 <= code_point_count(q) <= 200`):

```sql
SELECT m.id, m.seq, m.created_at
FROM messages m
WHERE m.conversation_id = :conversation_id
  AND m.deleted_at IS NULL
  AND (m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = :viewer_id)
  AND (
      :cleared_at IS NULL
      OR (m.created_at, m.seq) > (:cleared_at, COALESCE(:cleared_before_seq, 0))
  )
  AND LOWER(m.body) LIKE LOWER(:escaped_pattern) ESCAPE '\'
ORDER BY m.created_at DESC, m.seq DESC
```

- `:escaped_pattern` = `'%' + escape_like_literal(q) + '%'` where `\` → `\\`, `%` → `\%`, `_` → `\_`.
- Ordering `DESC` returns newest match first (`index 0` = `"1 of N"`).
- `total_matches` is the exact count of matching rows (`COUNT(*)` or full list length when `<= MAX_SEARCH_MATCHES = 500`); returned `matches` array is capped at `500` items with `truncated: bool`.
- Guaranteed invariants: `deleted_matches == 0`, `cleared_matches == 0`, `other_conversation_matches == 0`, `blocked_isolated_leak == 0`.

### 2.3. Quoted Message Projection Predicate (`INV-7`, `FR-014`–`FR-017`)

For each message `m` with `m.quoted_message_id IS NOT NULL`, `LEFT JOIN messages qm ON qm.id = m.quoted_message_id` and `LEFT JOIN users qu ON qu.id = qm.sender_id`:

- `is_deleted` = `qm.deleted_at IS NOT NULL`
- `is_visible_to_viewer` =
  ```text
  (qm.visible_only_to_user_id IS NULL OR qm.visible_only_to_user_id == viewer_id)
  AND (
      visibility.cleared_at IS NULL
      OR (qm.created_at, qm.seq) > (visibility.cleared_at, COALESCE(visibility.cleared_before_seq, 0))
  )
  ```
- `body_snippet`:
  - `format_message_preview(qm.body)` when `not is_deleted and is_visible_to_viewer`
  - `None` otherwise (zero deleted or cleared text exposed).
- `sender_display_name` = live `qu.display_name` (frontend renders `"You"` when `qm.sender_id === currentUserId`).

### 2.4. Sidebar Latest-Message Preview & `can_modify_messages` Projection (`FR-006`, `FR-012`, `FR-013`)

In `ConversationsRepository` (`list_visible_dms`, `get_conversation_for_member`, `search_combined`):
- The `latest` LATERAL subquery selects `m.body, m.sender_id, (m.deleted_at IS NOT NULL) AS is_deleted`.
- `last_message_preview`:
  - `None` if no visible message exists (empty or cleared DM)
  - `"This message was deleted"` if `latest.is_deleted` is `True`
  - `format_message_preview(latest.body)` otherwise.
- `last_message_is_deleted`: `bool(latest.is_deleted)` (default `False`).
- `can_modify_messages`: `NOT is_blocked_between(viewer, partner)` for DMs (and `NOT is_read_only` for groups in Sprint 7 `009`), computed via:
  ```sql
  NOT EXISTS (
      SELECT 1 FROM user_blocks ub
      WHERE (ub.blocker_user_id = :user_id AND ub.blocked_user_id = u.id)
         OR (ub.blocker_user_id = u.id AND ub.blocked_user_id = :user_id)
  )
  ```
  *Discreetness*: `can_modify_messages` is a neutral capability flag (identical for departed read-only groups and blocked DMs) that never discloses a block state (`INV-4`, `006` `INV-2`).

---

## 3. Message Lifecycle State Machine & Atomic Transactions

### 3.1. State Transitions

```text
                [POST /messages (optional quoted_message_id)]
                                     │
                                     ▼
                          ┌────────────────────┐
                          │   ACTIVE (clean)   │
                          │ edited_at = NULL   │
                          │ deleted_at = NULL  │
                          └─────────┬──────────┘
                   ┌────────────────┴────────────────┐
    [PATCH edit:   │                                 │ [DELETE:
     changed body, │                                 │  author, !blocked,
     author,       │                                 │  !read_only,
     !blocked,     │                                 │  now <= created + 15m]
     !read_only,   │                                 │
     now<=c+15m]   ▼                                 │
        ┌────────────────────┐                       │
        │  ACTIVE (edited)   │◄───┐ [subsequent      │
        │ edited_at != NULL  │────┘  valid edit      │
        │ deleted_at = NULL  │       while now<=c+15m]
        └─────────┬──────────┘                       │
                  │ [DELETE while now <= created+15m]│
                  ▼                                  ▼
               ┌────────────────────────────────────────┐
               │           DELETED (terminal)           │
               │ deleted_at != NULL, body = '',         │
               │ edited_at = NULL                       │
               │ (edit/delete/quote -> REJECTED)        │
               └────────────────────────────────────────┘
```

*No-op transitions*:
- `PATCH edit` with `validate_message_body(raw_body) == message.body` (passing auth, block, read-only, non-deleted, and 15-min window checks) stays in the exact current state (`ACTIVE (clean)` stays `edited_at = NULL`; `ACTIVE (edited)` keeps its existing `edited_at`) with zero DB write and zero WS event.

### 3.2. Atomic `edit_message` Transaction

1. Verify authenticated participation via `get_participant_visibility` (`404 conversation_unavailable`) and check `not visibility.is_read_only` (`403 message_modification_forbidden`) before acquiring the message row lock (aligned with `research.md` R-03).
2. Lock target message row (`SELECT ... FROM messages WHERE id = :mid AND conversation_id = :cid FOR UPDATE`) and verify viewer visibility (`404 message_not_found`), authorship (`sender_id == current_user_id` → `403`), `!is_blocked_between` (`403`), `deleted_at IS NULL` (`409`), and `server_now_utc <= created_at + 15 minutes` (`409`) in that deterministic order (`R-03`).
3. Validate `normalized_body = validate_message_body(raw_body)`.
4. If `normalized_body == message.body`: return `EditMessageOutcome(record=..., changed=False, affected_reply_ids=(), viewer_previews={})`.
5. Otherwise `UPDATE messages SET body = :body, edited_at = :now WHERE id = :mid`.
6. Query `affected_reply_ids` (`SELECT id FROM messages WHERE quoted_message_id = :mid`).
7. Determine per-viewer whether `message.id` is currently that viewer's latest visible message (comparing against `MAX(created_at, seq)` visible to each participant).
8. Commit transaction; publish `message_edited` post-commit to each authorized viewer who can see `message`.

### 3.3. Atomic `delete_message` Transaction

1. Verify authenticated participation via `get_participant_visibility` (`404 conversation_unavailable`) and check `not visibility.is_read_only` (`403 message_modification_forbidden`) before acquiring the message row lock (aligned with `research.md` R-03).
2. Lock target message row (`SELECT ... FROM messages WHERE id = :mid AND conversation_id = :cid FOR UPDATE`) and verify viewer visibility (`404 message_not_found`), authorship (`sender_id == current_user_id` → `403`), `!is_blocked_between` (`403`), `deleted_at IS NULL` (`409`), and `server_now_utc <= created_at + 15 minutes` (`409`) in that deterministic order (`R-03`).
3. `UPDATE messages SET body = '', edited_at = NULL, deleted_at = :now WHERE id = :mid`.
4. Query `affected_reply_ids` (`SELECT id FROM messages WHERE quoted_message_id = :mid`).
5. Determine per-viewer whether `message.id` is currently that viewer's latest visible message.
6. Commit transaction; publish `message_deleted` post-commit to each authorized viewer who can see `message`.

### 3.4. Atomic `send_message` with `quoted_message_id`

Extends existing `create_message_and_touch_conversation` (under `SELECT ... FROM conversations WHERE id = :cid FOR UPDATE`):
- If `quoted_message_id is not None`: query `messages` where `id = :qid AND conversation_id = :cid AND deleted_at IS NULL` + sender visibility predicate (`visible_only_to_user_id` + sender's `cleared_at`). If not found, raise `InvalidQuotedMessageError` (`400`).
- Persist `MessageModel(..., quoted_message_id=quoted_message_id)` and include the resolved `QuotedMessageRecord` in `SendMessageOutcome`.

---

## 4. Backend & Frontend Domain Entities

### 4.1. Backend Entities (`app/modules/messaging/domain/entities.py` & `conversations/domain/entities.py`)

- `QuotedMessageRecord`: `id: UUID`, `seq: int`, `sender_id: UUID`, `sender_display_name: str`, `body_snippet: str | None`, `is_deleted: bool`, `is_visible_to_viewer: bool`.
- `MessageRecord` *(extended)*: adds `edited_at: datetime | None = None`, `deleted_at: datetime | None = None`, `quoted_message: QuotedMessageRecord | None = None`; computed property `is_deleted -> bool` (`deleted_at is not None`).
- `EditMessageOutcome`: `record: MessageRecord`, `changed: bool`, `affected_reply_ids: tuple[UUID, ...]`, `isolated_to_sender: bool`, `latest_for_viewer_ids: frozenset[UUID]`.
- `DeleteMessageOutcome`: `message_id: UUID`, `seq: int`, `conversation_id: UUID`, `deleted_at: datetime`, `affected_reply_ids: tuple[UUID, ...]`, `isolated_to_sender: bool`, `latest_for_viewer_ids: frozenset[UUID]`.
- `MessageSearchMatch`: `id: UUID`, `seq: int`, `created_at: datetime`.
- `MessageSearchResult`: `query: str`, `total_matches: int`, `matches: list[MessageSearchMatch]`, `truncated: bool`.
- `ParticipantVisibility` *(extended)*: adds `is_read_only: bool = False` (handoff seam for Sprint 7 `009`).
- `ConversationSummary` *(extended)*: adds `last_message_is_deleted: bool = False`, `can_modify_messages: bool = True`.

### 4.2. Frontend Client State (`frontend/src/features/messaging/`)

- `ReplyTargetSnapshot` (in-memory in `useDraftStore`): `{ messageId: string; seq: number; senderId: string; senderDisplayName: string; bodySnippet: string }`.
  - Stored in `replyTargets: Record<string, ReplyTargetSnapshot>` alongside `drafts`.
  - Lifecycle: preserved on conversation switch & mobile Back; cleared on send, manual dismiss (`clearReplyTarget`), Clear/Hide/Block (`clearDraft` clears both text draft and reply target, or dedicated call), page reload, and sign-out (`clearAllDrafts`).
- `ConversationSearchState` (component state inside `AppShell` / `ConversationPanel`, reset automatically on `conversationId` change or mobile Back): `{ isOpen: boolean; rawQuery: string; debouncedQuery: string; activeIndex: number }`.
- `HighlightedMessageState` (ephemeral in `MessageFeed`): `{ messageId: string; token: number } | null` cleared after `2000ms`.
