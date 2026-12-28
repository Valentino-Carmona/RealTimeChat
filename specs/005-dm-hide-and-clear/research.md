# Phase 0 Research: Direct Message Hide and Clear

**Feature**: `005-dm-hide-and-clear` | **Date**: 2026-12-27 | **Spec**: [spec.md](spec.md)

All technical decisions below resolve deferred planning parameters (`A-002`, `A-005`) and architectural choices using existing repository dependencies only (zero new packages, zero external services).

---

### R-01. Per-User Clear Cutoff Representation & Timestamp Coincidence Tie-Breaking (`FR-006`, `FR-008`, `FR-009`, `FR-010`, `FR-011`, `INV-2`)

- **Decision**: Persist a paired, strictly monotonic per-member cutoff on `conversation_members` consisting of `cleared_at TIMESTAMPTZ NULL` and `cleared_before_seq BIGINT NULL` (constrained so both are `NULL` or both are `NOT NULL`, with `cleared_before_seq >= 0`). During Clear, acquire the same `SELECT ... FOR UPDATE` row lock on `conversations` used by `MessagingRepository.create_message_and_touch_conversation`, compute `max_msg_seq` and `max_msg_created_at` for the conversation, and atomically advance:
  - `cleared_at := GREATEST(COALESCE(cleared_at, :now_utc), :now_utc, COALESCE(max_msg_created_at, :now_utc))`
  - `cleared_before_seq := GREATEST(COALESCE(cleared_before_seq, 0), COALESCE(max_msg_seq, 0))`
  Every per-user message feed, older-page load, sidebar preview, unread calculation, and future in-conversation search query (`US-34`, Sprint 5) enforces the single predicate:
  `cm.cleared_at IS NULL OR (m.created_at, m.seq) > (cm.cleared_at, COALESCE(cm.cleared_before_seq, 0))`.
  To eliminate the concurrent `send_message` vs. `clear_conversation` timestamp race (where `send_message` previously computed `created_at` before acquiring the row lock), `MessagingRepository.create_message_and_touch_conversation` computes/clamps `effective_created_at = max(created_at, datetime.now(UTC), max_member_cleared_at)` **after** acquiring the `conversations` `FOR UPDATE` row lock, guaranteeing that every message committed after Clear has both `m.created_at >= cm.cleared_at` and `m.seq > cm.cleared_before_seq`, so `(m.created_at, m.seq) > (cm.cleared_at, cm.cleared_before_seq)` is always `TRUE`.
- **Rationale**: Acquiring the conversation row lock serializes Clear against concurrent `send_message` transactions on the same DM, and clamping `effective_created_at` under the lock guarantees that every message committed before Clear satisfies `(m.created_at, m.seq) <= (cleared_at, cleared_before_seq)` while every message committed after Clear satisfies `(m.created_at, m.seq) > (cleared_at, cleared_before_seq)` — even when two operations overlap or share the exact same UTC microsecond (`INV-2` tie-breaking). The tuple comparison aligns directly with the existing B-tree index `idx_messages_conversation_created_seq (conversation_id, created_at DESC, seq DESC)` with zero extra indexes on `messages`. Clearing a 0-message DM sets `(now_utc, 0)` cleanly and idempotently (`FR-011`).
- **Alternatives considered**:
  - *Timestamp-only (`cleared_at`) without `cleared_before_seq`*: Rejected because messages sent in the exact same microsecond as Clear would be ambiguous under `m.created_at > cleared_at` and could either leak pre-clear messages or drop post-clear messages.
  - *Sequence-only (`cleared_before_seq`) without `cleared_at`*: Rejected because `spec.md` `INV-2` and `Key Entities` explicitly require an authoritative server-recorded UTC `cleared_at_utc` cutoff, and future queries/auditing benefit from both the UTC timestamp and deterministic `seq` tie-breaker.
  - *Per-user tombstone/join table for hidden messages*: Rejected because it scales linearly with message count, wastes Neon Free Tier storage/compute, and complicates pagination and search.

---

### R-02. Unread State & Read Cursor Alignment on Clear vs. Hide (`FR-006`, `FR-007`, `FR-013`, `FR-016`, `INV-3`, `INV-4`)

- **Decision**:
  - **On Clear**: If `max_msg_seq > 0`, atomically advance `last_read_seq := GREATEST(COALESCE(last_read_seq, 0), max_msg_seq)` and `last_read_at := CASE WHEN COALESCE(last_read_seq, 0) < max_msg_seq THEN GREATEST(:now_utc, joined_at) ELSE last_read_at END` in the same `UPDATE` that sets `(cleared_at, cleared_before_seq)`. All unread SQL queries ALSO apply the `(m.created_at, m.seq) > (cm.cleared_at, COALESCE(cm.cleared_before_seq, 0))` cutoff predicate. `is_hidden` and `conversations.last_message_at` remain untouched so the cleared DM stays visible at its existing sidebar sort position and activity timestamp with an empty preview (`last_message_preview = null`, `last_message_sender_id = null`) and `unread_count = 0`.
  - **On Hide**: Update strictly `is_hidden := TRUE` on the acting user's `conversation_members` row. Leave `cleared_at`, `cleared_before_seq`, `last_read_seq`, `last_read_at`, and `conversations.last_message_at` completely untouched (`INV-4`).
- **Rationale**: Advancing `last_read_seq` alongside the clear cutoff ensures both `last_read_seq` and `(cleared_at, cleared_before_seq)` agree immediately on `unread_count == 0` and `first_unread_seq == null`, respects existing `ck_conversation_members_last_read_at_requires_seq` and `ck_conversation_members_last_read_after_join` constraints, and prevents any stale `"Unread messages"` divider on subsequent fresh messages (`FR-010`). Keeping `last_read_seq` untouched on Hide guarantees zero side effects on read state so hiding a DM with `3` unread messages and receiving `1` new message resurfaces it with badge `4` (`INV-4`, Clarification Q1).
- **Alternatives considered**:
  - *Updating `conversations.last_message_at` on Clear*: Rejected because `conversations` is shared between both participants (`INV-1`) and Clarification Q3 explicitly requires keeping the cleared DM's existing sidebar position and activity timestamp without bumping it to the top.
  - *Marking messages read on Hide*: Rejected because Clarification Q1 and `INV-4` explicitly specify that hiding has zero side effects on read state.

---

### R-03. Hide Reappearance Paths: Search, Direct Link, and Incoming Message (`FR-013`, `FR-015`, `FR-016`, `FR-018`, `INV-3`, `A-003`)

- **Decision**:
  - **Sidebar & combined search exclusion**: Add `AND cm.is_hidden = FALSE` to `ConversationsRepository.list_visible_dms` (covering `all`, `dm`, `groups`, `unread`) and to the `conversations` query in `ConversationsRepository.search_combined`. Add `AND cm.is_hidden = FALSE` inside the `NOT EXISTS (...)` subquery of `search_combined`'s `users` (`People`) query so hidden DM partners automatically appear in the open directory `People` section with zero duplicates.
  - **Reopen via search (`POST /api/v1/conversations/dm`)**: Extend `ConversationsRepository.get_or_create_dm` to reset `is_hidden = FALSE` on conflict for the caller (preserving `cleared_at`, `cleared_before_seq`, `last_read_seq`, `last_read_at`) and report `unhidden: bool` when `is_hidden` transitioned `TRUE -> FALSE`. When `unhidden` is `True`, `ConversationsService.open_or_create_dm` publishes a `dm_unhidden` WebSocket event to all active sessions of `current_user_id`.
  - **Reopen via direct URL (`GET /api/v1/conversations/{id}` + `POST /api/v1/conversations/dm`)**: Keep `GET /api/v1/conversations/{id}` strictly side-effect-free and expose an additive `is_hidden: bool` field on `ConversationSummaryResponse` (default `false`). When `AppShell` resolves a direct-linked conversation via `useConversationDetail` and observes `is_hidden === true`, it invokes `openDm.mutate(detail.partner.id)` once, reusing the exact `POST /api/v1/conversations/dm` un-hide and `dm_unhidden` convergence path.
  - **Reappear on incoming message (`POST /api/v1/conversations/{id}/messages`)**: Inside `MessagingRepository.create_message_and_touch_conversation` (under the existing `conversations` row lock), execute `UPDATE conversation_members SET is_hidden = FALSE WHERE conversation_id = :conversation_id AND is_hidden = TRUE`. The subsequent `message_created` WebSocket broadcast automatically delivers the updated `ConversationSummary` (with new preview, timestamp, and cumulative `unread_count`) to all active sessions of the recipient, resurfacing the DM at the top of their sidebar.
- **Rationale**: Reusing `POST /api/v1/conversations/dm` for both search-based reopen and direct-link reopen eliminates a redundant `/unhide` endpoint, keeps HTTP `GET` strictly read-only, guarantees zero duplicate DMs (`003` `INV-3`), and delivers identical `dm_unhidden` real-time convergence across sessions. Un-hiding inside the message-send transaction guarantees atomicity between message persistence and sidebar reappearance.
- **Alternatives considered**:
  - *Mutating `is_hidden = FALSE` inside `GET /api/v1/conversations/{id}`*: Rejected because HTTP `GET` should remain side-effect-free and cache/prefetch-safe.
  - *Adding a separate `POST /api/v1/conversations/{id}/unhide` endpoint*: Rejected because `POST /api/v1/conversations/dm` already exists, is idempotent, and handles the exact reopen-and-unhide transition with the same authorization and rate-limit guarantees.

---

### R-04. Real-Time Multi-Device Convergence Events (`FR-018`, `INV-1`, `INV-6`)

- **Decision**: Extend the existing `v: 1` WebSocket protocol (`backend/app/modules/realtime/domain/events.py` and `frontend/src/features/realtime/types.ts`) with three strictly user-scoped control events published exclusively via `RealtimeBroker.publish_to_user(current_user_id, ...)` after DB commit:
  - `dm_hidden`: `{ conversation_id }` — removes the DM from all cached `["conversations", ...]` queries, clears `["conversations", "detail", conversation_id]`, discards any in-memory composer draft (`useDraftStore.getState().clearDraft(id)`), and closes the active view cleanly (`navigate("/", { replace: true, state: null })`) if open in that session without triggering `"That conversation is not available."`.
  - `dm_unhidden`: `{ conversation: ConversationSnapshotPayload }` — upserts the restored DM into matching cached `["conversations", ...]` queries (`all`, `dm`, and `unread` when `unread_count > 0`) sorted by `(effective_activity_at DESC, id ASC)` without switching the session's active open conversation.
  - `dm_cleared`: `{ conversation_id, cleared_at, cleared_before_seq, last_read_seq, unread_count: 0 }` — clears `last_message_preview` and `last_message_sender_id` to `null` (preserving `effective_activity_at` and `last_message_at`), sets `unread_count = 0` and `first_unread_seq = null`, removes from `unread` filter cache, prunes any cached `["messages", conversation_id]` items at or prior to the monotonic cutoff (`m.seq <= cleared_before_seq` combined with microsecond-safe UTC comparison, resetting to an empty page with `has_more: false, next_cursor: null` if none remain), discards the in-memory composer draft, and increments `clearGenerationById[conversation_id]` in a lightweight Zustand store (`useRealtimeControlStore` in `features/realtime/control-store.ts`) so `MessageFeed` resets its visit-scoped unread divider and `"Jump to latest"` state while `RealtimeProvider` remains above `<Outlet />` (keeping WS alive on `/settings`).
- **Rationale**: Scoping all three events strictly to `publish_to_user(current_user_id, ...)` enforces `INV-1` (zero events or side effects delivered to the other participant) while satisfying `INV-6` (prompt multi-tab/multi-device convergence without manual reload). Pruning cached messages by `(cleared_at, cleared_before_seq)` rather than unconditionally wiping prevents accidentally dropping a concurrent post-clear message.
- **Alternatives considered**:
  - *Refetching all queries on a generic `conversation_updated` event*: Rejected because it causes extra DB queries on Neon Free Tier and cannot cleanly distinguish `dm_hidden` (which must close the active view without showing an unavailable notice) from `dm_unhidden` (which must not switch the active view) or `dm_cleared` (which must immediately reset `MessageFeed`'s visit divider state).

---

### R-05. Rate Limiting Thresholds for Hide and Clear Mutations (`FR-020`, `INV-7`, `A-005`)

- **Decision**: Add two user-keyed rules to `backend/app/core/rate_limit.py` using the existing bounded `InMemoryRateLimiter`:
  - `CONVERSATION_HIDE_USER_RULE = RateLimitRule(max_attempts=30, window_seconds=60)` keyed by `f"conv_hide:user:{current_user_id}"`.
  - `CONVERSATION_CLEAR_USER_RULE = RateLimitRule(max_attempts=10, window_seconds=60)` keyed by `f"conv_clear:user:{current_user_id}"`.
  Throttled requests return `429 Too Many Requests` with `Retry-After` header and neutral error code `rate_limited`, identical to existing `001`/`003`/`004` endpoints.
- **Rationale**: Matches established user-keyed limits (`DM_OPEN_USER_RULE` 20/60s, `SIDEBAR_SEARCH_USER_RULE` 30/60s), protects PostgreSQL write locks on Neon Free Tier from rapid Clear/Hide abuse, and keeps normal user workflows (tidying multiple DMs in sequence or retrying after error) completely unblocked.
- **Alternatives considered**:
  - *IP-only rate limiting*: Rejected because authenticated endpoints in `003`/`004` are consistently keyed by `user_id` to avoid penalizing users behind shared NATs.
  - *No rate limiting on Hide/Clear*: Rejected because `FR-020` and `INV-7` explicitly require observable rate limiting.

---

### R-06. Accessible Action Menu & Clear Confirmation Dialog Without New Dependencies (`FR-003`–`FR-005`, `FR-012`, `FR-021`, `INV-5`, `INV-8`)

- **Decision**: Implement two lightweight, zero-dependency, WCAG 2.2 AA components under `frontend/src/features/conversations/components/` reusing existing `lucide-react` icons (`MoreVertical`, `EyeOff`, `Trash2`) and `Button`:
  - `ConversationActionMenu`: WAI-ARIA Menu Button pattern (`aria-haspopup="menu"`, `aria-expanded`, `aria-controls`, `role="menu"`, `role="menuitem"`), `44x44px` (`min-h-11 min-w-11`) trigger button, `min-h-11` menu items, arrow-key/Home/End navigation, outside-click dismissal, and `Escape` handling (`event.preventDefault(); event.stopPropagation()`) that closes only the menu and restores focus to its trigger.
  - `ClearConversationDialog`: Portal-rendered modal (`createPortal(..., document.body)`) with `role="alertdialog"`, `aria-modal="true"`, `aria-labelledby`, `aria-describedby`, `min-h-11` `"Cancel"` (initial safe focus) and destructive `"Clear chat"` buttons, deterministic `Tab`/`Shift+Tab` focus trap, backdrop click cancel (disabled while request is pending), `Escape` closing only the dialog (`event.preventDefault(); event.stopPropagation()`), and focus restoration to the header menu trigger on cancel/dismiss.
  In `AppShell`, additionally guard the global `Escape` conversation-deselection listener whenever a menu or the Clear dialog is open (`isOverlayOpen`), and render `actionErrorNotice` inside `ConversationPanel` when a conversation is open on mobile (and in `ShellSidebar` on desktop/mobile list) so failed Hide/Clear attempts always display an honest English error notice on every viewport (`FR-019`, `FR-020`).
- **Rationale**: Satisfies all WCAG 2.2 AA requirements (`INV-8`: focus trap, focus restoration, `44x44px` touch targets, `4.5:1` contrast, `Escape` isolation, `0` horizontal overflow down to `320px`) without adding `@radix-ui/react-dialog` or `@radix-ui/react-dropdown-menu` to `frontend/package.json`.
- **Alternatives considered**:
  - *Installing `@radix-ui/react-dialog` and `@radix-ui/react-dropdown-menu`*: Rejected because adding new npm packages is unnecessary for a single alertdialog and a 1–2 item action menu, and zero-dependency native/ARIA components are small, deterministic in `jsdom`/`Vitest`, and fully controllable.
  - *Browser `window.confirm()`*: Rejected because it fails WCAG custom focus/styling control, cannot show loading/error state honestly, and breaks consistent cross-browser UX.

---

### R-07. Sidebar Row Markup Structure for Accessibility & Backward Compatibility (`FR-012`, `FR-021`, `INV-5`, `INV-8`)

- **Decision**: In `ShellSidebar.tsx`, wrap each conversation row in a flex container `<div className="flex w-full min-w-0 items-center gap-1 rounded-md ...">` holding the existing selection `<button type="button" data-conversation-id={conversation.id} aria-current={isActive ? "page" : undefined}>` as `flex-1 min-w-0` alongside a sibling `ConversationActionMenu` trigger button (`shrink-0 min-h-11 min-w-11`, rendered when `onHideConversation` is provided and `conversation.type !== "group"`).
- **Rationale**: Avoids invalid nested `<button>` elements (WCAG 2.2 AA / HTML5 spec), keeps `data-conversation-id` and `aria-current="page"` selectors 100% compatible with existing `002`/`003`/`004` unit and Playwright tests, preserves `>= 44x44px` touch targets (`responsive-app-shell.spec.ts` `assertTouchTargetsAtLeast44px`), and prevents horizontal overflow down to `320px` width.
- **Alternatives considered**:
  - *Hover-only Hide button*: Rejected because hover-only controls are inaccessible on touch devices and keyboard-only navigation (`INV-8`).
  - *Right-click context menu only*: Rejected because context menus are undiscoverable on mobile touchscreens and fail keyboard discoverability.

---

### R-08. Reusable Per-User Visibility Cutoff Seam for Sprint 5 In-Conversation Search (`FR-009`, `INV-2`, `A-004`)

- **Decision**: Expose `ParticipantVisibility(conversation_id, cleared_at, cleared_before_seq)` from `ConversationsService.get_participant_visibility()` (replacing raw `require_participant` inside `MessagingService.list_messages`) and centralize the SQLAlchemy cutoff predicate helper (`apply_message_visibility_cutoff(stmt, cleared_at, cleared_before_seq)`) in `MessagingRepository` (or a small helper module in `messaging/infrastructure/`).
- **Rationale**: Guarantees that `GET /api/v1/conversations/{id}/messages` (including older-page pagination) and Sprint 5's in-conversation search (`US-34` in `007-message-actions-and-search`) share the exact same server-enforced cutoff boundary without duplicating SQL logic or creating circular imports (`messaging -> conversations` remains strictly acyclic).
- **Alternatives considered**:
  - *Inline cutoff SQL inside each endpoint*: Rejected because duplicating the `(created_at, seq) > (cleared_at, cleared_before_seq)` predicate across feed, pagination, and future search risks drift and pre-clear leakage (`SC-002`).

---

### R-09. Active View Closure on Hide Without Spurious Unavailable Notice (`FR-014`, `FR-018`, `INV-5`)

- **Decision**: When `AppShell` hides the currently active DM (either locally via `useHideConversation` `onSuccess` or remotely via the `dm_hidden` WebSocket event):
  1. Discard the unsent draft (`useDraftStore.getState().clearDraft(conversationId)`).
  2. Remove `conversationId` from all cached `["conversations", ...]` list queries AND remove `["conversations", "detail", conversationId]` from TanStack Query cache.
  3. Navigate immediately to `/` via `navigate("/", { replace: true, state: null })` BEFORE (or in the same tick as) cache removal so `AppShell`'s unavailable-conversation `useEffect` never sees a mismatched `conversationId` param and never sets `showUnavailableNotice = true`.
  4. On mobile, reset `pendingRestoreConversationIdRef.current = null` and focus `listContainerRef.current` so focus lands cleanly on the conversation list rather than a removed row button.
- **Rationale**: Eliminates the race where removing a conversation from cache while `useParams().conversationId` still matches would otherwise trigger `002`'s `"That conversation is not available."` redirect banner (`FR-014`). Also ensures `useConversationDetail` never re-fetches and accidentally re-unhides a DM that was just hidden from another session (`FR-018`).
- **Alternatives considered**:
  - *Relying on `002`'s unavailable-conversation redirect*: Rejected because `FR-014` and `INV-5` explicitly forbid showing `"That conversation is not available."` when hiding the active DM.
