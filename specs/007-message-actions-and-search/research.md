# Phase 0 Research: Message Actions and Search

**Feature**: `007-message-actions-and-search` | **Date**: 2026-12-28 | **Spec**: [spec.md](spec.md)

Every material technical decision and deferred assumption (`A-001`–`A-006`) is resolved below using verified repository facts from `001`–`006` and `.specify/memory/constitution.md` (v1.1.0). Zero new dependencies and zero external services are introduced.

---

## R-01: Message Lifecycle Storage (`edited_at`, `deleted_at`, `quoted_message_id`) and Terminal Body Erasure

- **Decision**: Extend the existing `messages` table via Alembic migration `0009_message_actions_and_search.py` (`down_revision = "0008_blocking_and_privacy"`) with three nullable columns: `edited_at TIMESTAMPTZ NULL`, `deleted_at TIMESTAMPTZ NULL`, and `quoted_message_id UUID NULL REFERENCES messages(id) ON DELETE SET NULL`. On confirmed deletion (`deleted_at = server_now_utc`), overwrite `body = ''` and set `edited_at = NULL` atomically in PostgreSQL, replacing `ck_messages_body_len` / `ck_messages_body_not_blank` with a single combined check constraint `ck_messages_body_active_or_deleted`: `(deleted_at IS NOT NULL AND body = '') OR (deleted_at IS NULL AND char_length(body) BETWEEN 1 AND 2000 AND btrim(body) <> '')`. Add `ck_messages_edited_after_created`, `ck_messages_deleted_after_created`, `ck_messages_no_self_quote` (`quoted_message_id IS NULL OR quoted_message_id <> id`), and partial index `idx_messages_quoted_message_id ON messages (quoted_message_id) WHERE quoted_message_id IS NOT NULL`. At the domain/API boundary, serialize deleted messages with `is_deleted = True`, `body = "This message was deleted"`, and `edited_at = None`.
- **Rationale**:
  - Satisfies `INV-2`, `FR-009`, `FR-010`, `FR-021`, and `A-001` by physically erasing original deleted text from PostgreSQL so zero original text can ever leak into feeds, quoted previews, sidebar previews, or in-conversation search.
  - Preserves chronological position (`created_at`, `seq`) and existing `idx_messages_conversation_created_seq` / `idx_messages_conversation_seq_sender` without altering `created_at` (`INV-1`).
  - `ON DELETE SET NULL` on the self-referencing FK avoids PostgreSQL cascade-order issues when a conversation or user is deleted in tests or maintenance.
  - Partial index `idx_messages_quoted_message_id` makes finding `affected_reply_ids` during edits and deletions O(log n + k) on Neon Free Tier while occupying zero space for non-reply messages.
- **Alternatives considered**:
  - *Keep original `body` in DB with `is_deleted = TRUE`*: Rejected because original deleted text would remain at rest in the database and risk accidental leakage in raw SQL queries (`ConversationsRepository`, search, or future modules).
  - *Store `"This message was deleted"` literally in `messages.body`*: Rejected because it couples storage to UI copy and risks matching `"deleted"` in search if any query omits `deleted_at IS NULL`.
  - *Separate `message_edits` history table*: Rejected per `A-001` and `Out of Scope` (no edit history stored or displayed).

---

## R-02: Fixed 15-Minute UTC Window, Atomic Locking, and Identical-Text Edit No-Op

- **Decision**: Enforce the 15-minute window strictly on the server inside the `MessagingRepository` transaction under `SELECT ... FOR UPDATE` on the target `MessageModel` row: evaluate `server_now_utc = datetime.now(UTC)` against `deadline = message.created_at + timedelta(minutes=15)`. Permit edit or delete **iff** `server_now_utc <= deadline`. Never modify `created_at` on edit. Before persisting an edit, normalize with existing `validate_message_body(raw_body)` (`1..2000` Unicode code points, outer whitespace trimmed, internal whitespace/newlines preserved). If `normalized_body == message.body` (and `message.deleted_at IS NULL` and all window/auth/block/read-only checks pass), return `changed = False` as a pure no-op: do not update `edited_at`, do not commit a mutation, and do not publish a `message_edited` WebSocket event. On the client, also short-circuit identical trimmed text locally before issuing a `PATCH` request (closing edit mode cleanly without mutating UI state), while still enforcing the exact same no-op rule server-side for direct API callers.
- **Rationale**:
  - Directly enforces `INV-1`, `INV-3`, `FR-003`, `FR-004`, `FR-005`, `FR-011`, and Session 2026-12-28 Clarification #1.
  - Row-level locking on `messages` serializes concurrent edit-vs-delete and edit-vs-edit requests on the same message, preventing a late edit from resurrecting a deleted message (`INV-2`).
  - Evaluating `server_now_utc <= deadline` even on identical-text API calls ensures late edit attempts after 15 minutes are always rejected with `409 edit_window_expired` (`FR-004`).
- **Alternatives considered**:
  - *Client-only 15-minute timer*: Rejected by Constitution Principle III and `INV-1`; client clocks drift and open edit boxes / confirmation dialogs can outlive minute 15.
  - *Resetting the 15-minute window from `edited_at`*: Explicitly prohibited by `INV-1` and `SC-001`.

---

## R-03: Authorship, Read-Only Group Contract Seam, and Discreet Blocked-DM Lock

- **Decision**: Evaluate authorization and locks in a deterministic order inside `MessagingService` / `MessagingRepository` for both `PATCH` (edit) and `DELETE` (delete):
  1. Authenticated active session (`get_current_user` → `401`) and conversation participation (`get_participant_visibility` → `404 conversation_unavailable`, zero existence leakage per `INV-6`).
  2. Read-only conversation check via `ParticipantVisibility.is_read_only` (default `False` for DMs; clean contract field ready for Sprint 7 `009` departed groups) → `403 message_modification_forbidden` (`"This message cannot be modified."`).
  3. Target message lookup strictly scoped to `(id = message_id, conversation_id = conversation_id)` and visible to `current_user_id` (`visible_only_to_user_id IS NULL OR visible_only_to_user_id = current_user_id`, plus clear cutoff) → `404 message_not_found`.
  4. Authorship check (`message.sender_id == current_user_id`) → `403 message_modification_forbidden` (`"This message cannot be modified."`).
  5. Blocked-DM check for `conversation.type == "dm"` via existing `BlockingQueryPort.get_block_state_between(viewer_id=current_user_id, partner_id=partner_id)`: if `viewer_blocks_partner or partner_blocks_viewer`, reject with `403 message_modification_forbidden` (`"This message cannot be modified."`). Never return `conversation_blocked` or mention blocking to the blocked user (`INV-4`).
  6. Terminal deleted check (`message.deleted_at IS NOT NULL`) → `409 message_already_deleted` (`"This message was already deleted."`).
  7. Fixed 15-minute UTC window check (`server_now_utc > message.created_at + 15 min`) → `409 message_window_expired` (`"The 15-minute window to edit or delete this message has passed."`).
  8. For edits only: validate body (`422 validation_error`).
  - **UI menu gating for blocked DMs**: When `isBlockedByMe == true` (blocker), `ConversationPanel` already renders `BlockedComposerNotice` and passes `isConversationBlocked = true` to `MessageFeed`, which hides Edit/Delete/Reply on all bubbles. For the blocked user (who must never receive an `is_blocked_by_partner` flag per `006` `INV-2`), if the blocked user is inside the 15-minute window and opens Edit or Delete, wait — let's check `spec.md` `INV-4` and `FR-006`/`FR-012` carefully!
  - `spec.md` `FR-006` & `FR-012` state: *"For the blocked user in a blocked DM, Edit/Delete MUST be hidden/disabled in the UI and any direct server-side attempt MUST be rejected with a neutral generic error (e.g., `"This message cannot be modified"`) that never reveals a block exists."*
  - To satisfy BOTH `006` `INV-2` (zero `is_blocked_by_partner` flag or block disclosure) AND `007` `FR-006`/`FR-012` (Edit/Delete hidden/disabled in the UI for the blocked user without leaking *why*), expose a neutral, purpose-specific boolean `can_modify_messages: bool` on `ConversationSummaryResponse` (and `MessageItemResponse` or `ConversationSummary` — `can_modify_messages` on `ConversationSummaryResponse` is `False` whenever `is_read_only` OR `is_blocked_between(viewer, partner)` is true, and `True` otherwise). It carries zero block semantics (it is the exact same neutral capability flag used for departed read-only groups in Sprint 7 `009`), never triggers a block notice, never emits a WS event to the blocked user when blocked, and if a stale tab still submits `PATCH`/`DELETE`, the server rejects it with `403 message_modification_forbidden` (`"This message cannot be modified."`).
- **Rationale**:
  - Satisfies `INV-4`, `FR-006`, `FR-012`, `A-004`, `SC-001`, and `006` `INV-2` simultaneously without leaking block status.
  - Reuses `BlockingQueryPort` from `006` (`contracts/blocking-domain-port.md`) with zero circular imports (`messaging -> conversations -> blocking -> realtime -> accounts`).
  - Evaluates blocked-DM lock before window expiry so blocked-DM messages within 15 minutes are always refused neutrally; for messages >15 minutes old, the UI already hides Edit/Delete based on `created_at + 15 min`.
- **Alternatives considered**:
  - *Expose `is_blocked_by_partner` to the client*: Explicitly forbidden by `006` `INV-2` and Constitution Principle III.
  - *Leave Edit/Delete enabled in the UI for the blocked user and only reject on submit*: Contradicts `FR-006`/`FR-012` ("Edit/Delete MUST be hidden/disabled in the UI"). Using the neutral capability flag `can_modify_messages` (shared with read-only groups) satisfies both discreetness and UI hiding cleanly.

---

## R-04: Quoted Reply Integrity, Visibility-Safe Projection, and Cross-Page Jump Loading

- **Decision**:
  - **Creation (`POST /api/v1/conversations/{id}/messages`)**: Accept optional `quoted_message_id: UUID | None = None` in `SendMessageRequest` (keeping `extra="forbid"`). When `quoted_message_id` is provided, validate inside the `send_message` transaction under the `conversations` row lock that the target message exists in the same `conversation_id`, satisfies `deleted_at IS NULL`, satisfies `visible_only_to_user_id IS NULL OR visible_only_to_user_id = sender_id`, and satisfies the sender's clear cutoff (`cleared_at IS NULL OR (created_at, seq) > (cleared_at, cleared_before_seq)`). Reject any invalid, deleted, cross-conversation, or invisible target with `400 invalid_quoted_message` (`"The quoted message is no longer available."`).
  - **Discreet blocked-DM quoted replies**: Per Session 2026-12-28 Clarification #2 and `INV-7`, if `partner_blocks_viewer == True`, the blocked user's quoted reply succeeds and persists with `visible_only_to_user_id = sender_id` and `quoted_message_id` pointing to any message visible to the blocked user; it is never delivered to the blocker during or after the block. The blocker has no composer and gets `403 conversation_blocked`.
  - **Read projection (`QuotedMessageResponse`)**: On `GET .../messages` and `POST .../messages`, `LEFT JOIN messages qm ON qm.id = m.quoted_message_id` and `LEFT JOIN users qu ON qu.id = qm.sender_id`. Project `quoted_message: QuotedMessageResponse | None`:
    - `id: UUID`, `seq: int`, `sender_id: UUID`, `sender_display_name: str` (live `qu.display_name`, reflecting `US-04` renames immediately; frontend displays `"You"` when `sender_id === currentUserId`, per Clarification #4).
    - `is_deleted: bool` (`qm.deleted_at IS NOT NULL`).
    - `is_visible_to_viewer: bool` (true iff `qm` satisfies viewer's `visible_only_to_user_id` AND clear cutoff AND future group membership intervals).
    - `body_snippet: str | None` (`format_message_preview(qm.body)` ONLY when `not is_deleted and is_visible_to_viewer`; `None` otherwise so zero deleted or cleared text ever leaks).
  - **Per-conversation reply draft persistence**: Extend `useDraftStore` (`frontend/src/features/messaging/draft-store.ts`) with in-memory `replyTargets: Record<string, ReplyTargetSnapshot>` (storing `{ messageId, seq, senderId, senderDisplayName, bodySnippet }`) alongside `drafts`. Preserved across conversation switches and mobile Back navigation; cleared on send, manual dismiss (`×`), Clear/Hide/Block (`005`/`006`), page reload, or sign-out (`clearAllDrafts()`). Dismissing the reply preview calls `clearReplyTarget(conversationId)` only, leaving `drafts[conversationId]` intact (`FR-018`, Clarification #5).
  - **Cross-page jump-and-highlight**: When a viewer clicks/taps a quoted preview:
    - If `is_deleted` is false and `is_visible_to_viewer` is false (e.g., cleared DM or pre-join group), do NOT fetch hidden pages; display a brief, accessible `role="status"` notice (`"Original message is no longer in your visible history."`) and skip jump (`FR-016`).
    - If `is_visible_to_viewer` is true: if the target bubble `[data-testid="message-bubble-<id>"]` is already in the loaded items, scroll it smoothly (`behavior: prefersReducedMotion() ? "auto" : "smooth"`, `block: "center"`) and apply a 2,000ms highlight ring (`data-highlighted="true"`). If not yet loaded and `hasMore` is true, iteratively invoke `fetchNextPage()` (aborting cleanly if the user switches conversations or cancels) until `items[0].seq <= target.seq` or `!hasMore`, then scroll and highlight.
- **Rationale**:
  - Satisfies `US-33` S1–S4, `FR-014`–`FR-018`, `INV-7`, and Clarifications #2, #4, #5 with zero hidden-history leakage and zero gap-pagination complexity.
  - Using live `JOIN users` for `sender_display_name` guarantees `US-04` display-name updates appear automatically without denormalized sync bugs.
- **Alternatives considered**:
  - *Snapshot quoted text & sender name as JSONB on the reply row*: Rejected because edits (`FR-017`), deletions (`FR-017`), and display-name updates (`US-04`) would require fanning out DB updates across arbitrary historical rows instead of a clean single-row join.
  - *Add a separate `around_seq` gap-pagination mode to `MessageFeed`*: Rejected because contiguous newest-first `InfiniteData` pages via `fetchNextPage()` integrate seamlessly with existing `MessageFeed` scroll anchoring, `>50`-unread tracking, and WS `message_created` appending.

---

## R-05: Live Synchronization (`message_edited`, `message_deleted`) and Sidebar `"You: "` Preview Suppression

- **Decision**:
  - Activate the existing `004` WebSocket seam events `message_edited` and `message_deleted` in `backend/app/modules/realtime/domain/events.py` and `frontend/src/features/realtime/event-handlers.ts`:
    - Add `quoted_message: QuotedMessagePayload | None = None` to `MessageItemPayload` (for `message_created`).
    - Add `last_message_is_deleted: bool = False` to `ConversationSummary`, `ConversationSummaryResponse`, `ConversationSnapshotPayload`, and `ConversationSummary` (frontend shell).
    - In `ConversationsRepository` (`list_visible_dms`, `get_conversation_for_member`, `search_combined`), the `latest` LATERAL subquery also selects `m.deleted_at IS NOT NULL AS last_message_is_deleted` and maps `last_message_preview` to `"This message was deleted"` when `last_message_is_deleted` is true, or `format_message_preview(m.body)` otherwise.
    - In `ShellSidebar.tsx`, compute `isOwnLatestDm` as `conversation.type === "dm" && Boolean(rawPreview) && !conversation.lastMessageIsDeleted && conversation.lastMessageSenderId === user.id`. Thus deleted latest messages render strictly `"This message was deleted"` (no `"You: "` prefix) for both author and recipient, while own edited or normal messages retain `"You: <text>"` (`FR-013`, Clarification #3).
    - On `edit_message` (when `changed == True`): query `affected_reply_ids` via `idx_messages_quoted_message_id` and compute per-viewer `updated_preview` (non-null ONLY for viewers for whom this message is their latest visible message, i.e., no newer visible message exists and the message is after their `cleared_at`). Publish `message_edited` strictly to authorized viewers who can see the message (respecting `visible_only_to_user_id` and `cleared_at`).
    - On `delete_message`: query `affected_reply_ids` and compute per-viewer `updated_preview` (`"This message was deleted"` ONLY for viewers for whom this message is their latest visible message). Publish `message_deleted` strictly to authorized viewers who can see the message.
    - On the frontend (`applyRealtimeServerEvent`): wire `case "message_edited"` and `case "message_deleted"` to update: (a) the target message in TanStack Query `["messages", conversationId]` cache (`body`, `edited_at`, or `is_deleted = true`, `body = "This message was deleted"`, `edited_at = null`), (b) every loaded reply in `["messages", conversationId]` whose `quoted_message?.id === targetId` (updating `body_snippet` on edit or setting `is_deleted = true, body_snippet = null` on delete), (c) any active in-memory `replyTargets[conversationId]` in `useDraftStore` referencing `targetId` (updating snippet on edit, or clearing the reply target with a polite status notice if the quoted target was deleted while drafting!), and (d) cached conversation lists/details (`CONVERSATIONS_QUERY_KEY`) when `updated_preview !== null` (also setting `last_message_is_deleted = true` on `message_deleted` and `last_message_is_deleted = false` on `message_edited`).
- **Rationale**:
  - Reuses the exact `004` `v: 1` WebSocket protocol (`MessageEditedPayload`, `MessageDeletedPayload`) without breaking any existing `004`–`006` tests.
  - Solves the subtle per-viewer sidebar preview edge case: if User A cleared their DM after message `m1`, User A does NOT receive a sidebar preview update when User B edits/deletes `m1`; and if `m1` is NOT the latest visible message, `updated_preview` is `null` so the sidebar preview stays on the actual latest message.
  - Preserves `006` `INV-3`: if a blocked user somehow had an isolated message (blocked-DM edit/delete is refused anyway per `INV-4`), `visible_only_to_user_id` scoping guarantees zero leakage.
- **Alternatives considered**:
  - *Set `last_message_sender_id = None` for deleted latest messages instead of adding `last_message_is_deleted`*: Rejected because losing `last_message_sender_id` could break callers expecting sender attribution metadata; an explicit additive boolean `last_message_is_deleted: bool = False` is clearer and 100% backward-compatible.
  - *Invalidate the entire `["messages", id]` query on every edit/delete*: Rejected because full refetch causes scroll jitter and unnecessary Neon queries; surgical TanStack Query cache updates give instantaneous live updates (`SC-002`).

---

## R-06: Visibility-Bounded In-Conversation Search (`GET .../messages/search`), Stepping Order, and Pure-JSX Highlighting

- **Decision**:
  - **Endpoint**: Add `GET /api/v1/conversations/{conversation_id}/messages/search?q=<query>` in `messaging_router`.
  - **Query normalization & literal escaping**: Trim `q` (`trimmed = q.strip()`). If `len(trimmed) == 0`, return `200 OK` with `{ query: "", total_matches: 0, matches: [], truncated: false }` (and the frontend never fires requests for empty/whitespace-only input, per `FR-019`). Cap `trimmed` at `200` code points (reject `> 200` with `422`). Escape SQL `LIKE` metacharacters (`\`, `%`, `_`) using `ESCAPE '\'` (reusing the exact escaping discipline from `003` directory search) so `%`, `_`, `\`, `*`, `.`, `+`, `?`, `[`, `(`, `^`, `$` match strictly as literal substrings via `LOWER(m.body) LIKE LOWER(:pattern) ESCAPE '\'`.
  - **Visibility filtering**: Reuse `apply_message_visibility_cutoff(stmt, visibility, viewer_id=current_user_id)` AND add `MessageModel.deleted_at.is_(None)`. This guarantees in one single SQL predicate: (a) scoped strictly to `conversation_id`, (b) zero deleted messages or `"This message was deleted"` placeholders, (c) zero cleared DM messages (`005` `INV-2`), (d) zero blocked-send isolated messages hidden from the blocker (`006` `INV-3`), and (e) ready for Sprint 6/7 group membership visibility intervals (`apply_message_visibility_cutoff` seam).
  - **Deterministic ordering & stepping default (`A-003`)**: Return matches ordered chronologically ascending `(m.created_at ASC, m.seq ASC)` (capped at `MAX_SEARCH_MATCHES = 500` returned IDs with exact `total_matches` count). In the UI (`ConversationSearchBar`), default the initial active match to the **most recent match** (index `total - 1`, or display `"1 of N"` counting from newest-to-oldest? Wait — let's make the counter and stepping crystal clear and intuitive for both users and E2E tests!).
    - Specifically: Order the match list **newest-first** (`matches[0]` = most recent matching message, `matches[N-1]` = oldest matching message), so on search completion the viewer lands immediately on match **`1 of N`** (the most recent match, which is usually already in the loaded page with zero extra fetches!).
    - Clicking **Previous** (`↑` / `"Previous match"`) steps to an older match (`index + 1`, wrapping or clamping? Clamping at `N` / `1` with wrapping enabled—or cyclic wrapping `1 -> 2 -> ... -> N -> 1`? Let's check `US-34` S1: *"total match count is shown (e.g., '1 of 3'), clicking next or previous steps through each match, scrolling it into view and highlighting the matching text in context."* Let's use **cyclic wrap-around** when `total_matches > 1` and disable both Next and Previous when `total_matches <= 1` (or `0`): Next (`↓` / `"Next match"`) advances from `1 of 3` → `2 of 3` → `3 of 3` → `1 of 3` (moving chronologically backward toward older matches, or forward? Wait: let's avoid any directional confusion: label the controls clearly with `aria-label="Next match"` and `aria-label="Previous match"`, where `Next` advances `currentIndex = (currentIndex + 1) % total` (`1 of 3` → `2 of 3` → `3 of 3`) and `Previous` steps `currentIndex = (currentIndex - 1 + total) % total` (`2 of 3` → `1 of 3`), starting at `1 of N` = most recent match! That way, clicking `"Next match"` ALWAYS increments `"1 of 3"` → `"2 of 3"` → `"3 of 3"` and clicking `"Previous match"` ALWAYS decrements `"2 of 3"` → `"1 of 3"`!).
  - **Pure-JSX highlighting**: Extend `linkifyPlainText(text, highlightQuery?)` (or wrap text segments in `highlightTextMatches(text, query)`) using pure case-insensitive literal substring splitting (`text.toLowerCase().indexOf(queryLower)`), rendering matched spans as `<mark className="rounded-xs bg-search-highlight text-search-highlight-foreground px-0.5">` with `data-search-match="true"` (and a stronger active-match ring on the active bubble `data-search-active="true"`). Zero `RegExp` injection risk, zero `dangerouslySetInnerHTML`, preserves literal formatting symbols and clickable `http://`/`https://` links.
  - **Highlight animation duration (`A-003`)**: Brief jump-to-original highlight lasts `2000ms` (2 seconds), using a calm high-contrast border/ring transition that respects `prefers-reduced-motion: reduce` (instant color highlight without pulse/bounce).
  - **Live search invalidation**: If a message is edited, deleted, or newly created while in-conversation search is open with a non-empty query, invalidate the active `["message-search", conversationId, query]` query so match counts stay accurate (e.g., deleting a matching message immediately removes it from results).
- **Rationale**:
  - Satisfies `US-34` S1–S4, `FR-019`–`FR-023`, `INV-5`, `SC-003`, `SC-005`, and `A-003`.
  - Starting at `1 of N` (newest match) means the first match is immediately visible without extra page loads in typical conversations, while `"Next match"` incrementing `1 → 2 → 3` matches universal user expectation (Chrome/VS Code Find bar).
  - Reusing `apply_message_visibility_cutoff` makes it structurally impossible for search to diverge from feed visibility boundaries (`005` clear cutoff, `006` isolated sends, `008`/`009` group windows).
- **Alternatives considered**:
  - *Client-side-only search over currently loaded messages*: Rejected because `US-34` S1 explicitly requires finding older messages across the full allowed history (`FR-020`).
  - *Full-text `tsvector` / PostgreSQL `to_tsquery`*: Rejected because `FR-019` mandates case-insensitive literal substring matching (words, partial words, phrases, and special characters literally), whereas `tsvector` stems words and drops stop-words/punctuation.
  - *Adding a GIN trigram index on `messages.body`*: Deferred / rejected for now because search is strictly scoped to a single `conversation_id` (`WHERE conversation_id = :cid`), which already uses `idx_messages_conversation_created_seq` and avoids heavy GIN write amplification and RAM overhead on Neon Free Tier.

---

## R-07: Rate-Limiting Rules (`A-005`) and Log Hygiene

- **Decision**: Add three user-keyed rules to `backend/app/core/rate_limit.py` using the existing `InMemoryRateLimiter`:
  - `MESSAGE_EDIT_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)` (key: `msg_edit:user:{user_id}`)
  - `MESSAGE_DELETE_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)` (key: `msg_delete:user:{user_id}`)
  - `MESSAGE_SEARCH_USER_RULE = RateLimitRule(max_attempts=30, window_seconds=60)` (key: `msg_search:user:{user_id}`)
  - Throttled requests return `429 rate_limited` with `Retry-After` header and neutral message `"Too many attempts. Please wait a moment and try again."` (matching `001`–`006`).
  - Structured JSON logs record `event`, `conversation_id`, `message_id`, `seq`, `affected_reply_count` — NEVER `body`, `q` (search query text), or message snippets (`Constitution Technical Stack & Deployment Constraints`).
- **Rationale**:
  - Satisfies `FR-025`, `INV-9`, and `A-005` consistently with `MESSAGE_SEND_USER_RULE` (`20/10s`), `SIDEBAR_SEARCH_USER_RULE` (`30/60s`), and `USER_BLOCK_USER_RULE` (`20/60s`).
  - Keeping search queries and message bodies out of structured logs protects user privacy on Render Free Tier log drains.
- **Alternatives considered**:
  - *Sharing `MESSAGE_SEND_USER_RULE` across edit/delete*: Rejected so rapid edits/deletes are independently observable and cannot starve sending or vice versa.

---

## R-08: Zero-Dependency WCAG 2.2 AA UI Components and `Escape` Overlay Coordination

- **Decision**: Build all new `007` UI controls using existing React 19, Tailwind CSS v4, `lucide-react`, and existing `Button`/`Alert`/`ConversationActionMenu`/`ClearConversationDialog`/`BlockUserDialog` patterns (zero new npm packages):
  - **Message action trigger & menu (`MessageActionMenu`)**: Compact `MoreVertical` trigger (`min-h-11 min-w-11` on touch / accessible button) adjacent to each non-deleted message bubble, opening an accessible `role="menu"` with `Reply` (when composer is available), `Edit` (when `isOwn && !isDeleted && canModifyMessages && within15Min`), and `Delete` (same predicate). Deleted messages render no action menu.
  - **Inline message editor (`InlineMessageEditor`)**: Replaces the bubble text inside `MessageBubble` when editing, with auto-focusing `<textarea>`, live Unicode code-point counter (`1,800`/`1,950`/`2,000` thresholds reusing `validation.ts`), paste truncation & atomic media rejection, `Enter` to save / `Shift+Enter` for newline / `Escape` to cancel (without touching main composer draft or deselecting conversation), and explicit `Save` and `Cancel` buttons (`min-h-11`).
  - **Delete confirmation modal (`DeleteMessageDialog`)**: Zero-dependency React portal `role="alertdialog"` mirroring `ClearConversationDialog` / `BlockUserDialog` with focus trap, focus restoration to the bubble's action trigger, backdrop click / `Cancel` / `Escape` no-op dismissal, and `Delete` primary destructive action (`min-h-11`).
  - **Quoted-reply UI (`QuotedReplyBanner` above `MessageComposer`, `QuotedMessagePreview` inside `MessageBubble`)**: Compact left-accented block showing `"You"` (if `senderId === currentUserId`) or live `senderDisplayName` + truncated single/two-line plain-text snippet (or italic `"This message was deleted"` / `"Original message unavailable"`). Dismiss button (`aria-label="Cancel reply"`, `min-h-11 min-w-11`) in composer banner; clickable button (`type="button"`) in bubble preview when `isVisibleToViewer && !isDeleted`.
  - **In-conversation search bar (`ConversationSearchBar`)**: Toggleable from a `Search` icon button (`aria-label="Search messages in conversation"`, `min-h-11 min-w-11`) in `ConversationPanel`'s header. Renders below the header with `<input type="search">` (`250ms` debounced query), live match counter (`"1 of 3"` or `"No matches found"` in `aria-live="polite"`), `Previous match` (`↑`) and `Next match` (`↓`) buttons (`min-h-11 min-w-11`), and `Close search` (`×`, `min-h-11 min-w-11`). Pressing `Escape` while search is open closes search and restores focus to the header Search button without deselecting the conversation.
  - **`Escape` hierarchy in `AppShell`**: Include `isSearchOpen`, `editingMessageId !== null`, `deleteTargetMessage !== null`, and `openMessageMenuCount > 0` in `isAnyOverlayOpen` so `Escape` closes strictly the active control/overlay and NEVER deselects the open conversation (`002` `INV-6`, `FR-026`).
  - **Semantic CSS tokens**: Add WCAG 2.2 AA light/dark tokens in `frontend/src/index.css` for `--search-highlight` / `--search-highlight-foreground` (`>= 4.5:1` contrast) and `--jump-highlight` ring.
- **Rationale**:
  - Satisfies `FR-026`, `INV-9`, `SC-006`, `A-002`, and `A-006` while keeping bundle size minimal and preserving 100% consistency with `002`–`006` accessibility patterns.
- **Alternatives considered**:
  - *Install `@radix-ui/react-dropdown-menu` or `@radix-ui/react-dialog`*: Rejected per dependency policy; `005` and `006` already established zero-dependency accessible menu and portal alertdialog patterns with full Vitest/Playwright coverage.

---

## R-09: Client-Side 15-Minute Availability Refresh

- **Decision**: Compute `isWithinEditDeleteWindow(createdAtIso: string, nowMs: number)` cleanly in `frontend/src/features/messaging/validation.ts` (`nowMs <= Date.parse(createdAtIso) + 15 * 60 * 1000`). Re-evaluate `nowMs` when the user opens a message's action menu (reading `Date.now()` on menu open, plus an optional 15-second tick while a menu is open), so a message that crosses minute 15 automatically hides `Edit` and `Delete` without requiring a page reload, while the server remains the sole authoritative enforcer (`INV-1`).
- **Rationale**:
  - Avoids per-message `setInterval` timers (saving CPU/memory on low-end devices) while still ensuring opening a menu at minute 16 immediately reflects unavailability (`AC-1.2`, `AC-2.2`).
- **Alternatives considered**:
  - *One `setInterval` per rendered message bubble*: Rejected due to unnecessary timer proliferation in long conversations.

---

## R-10: Backward Compatibility & Cross-Sprint Handoff (`008`/`009`)

- **Decision**:
  - Keep all existing `001`–`006` routes, response fields, and tests 100% backward-compatible: all new fields on `MessageItemResponse`, `ConversationSummaryResponse`, and `SendMessageRequest` are optional with defaults (`edited_at = None`, `is_deleted = False`, `deleted_at = None`, `quoted_message = None`, `last_message_is_deleted = False`, `can_modify_messages = True`, `quoted_message_id = None`).
  - Reuse `POST /api/v1/__test__/seed-messages` (existing test-only endpoint in `backend/app/modules/messaging/api/test_router.py`) to seed backdated messages (>15 minutes old) and multi-page histories in Playwright E2E tests; optionally allow `quoted_message_id` on `SeedMessageItem` if helpful for test setup.
  - Document `ParticipantVisibility.is_read_only` and `apply_message_visibility_cutoff` as the explicit Sprint 6 (`008`) / Sprint 7 (`009`) group handoff contracts (`A-004`).
- **Rationale**:
  - Guarantees zero regressions across existing `001`–`006` unit, integration, and Playwright E2E suites while cleanly preparing Sprints 6 and 7.
- **Alternatives considered**:
  - *Create a v2 messaging endpoint*: Rejected as unnecessary API fragmentation when additive fields preserve 100% compatibility.
