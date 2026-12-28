# Phase 0 Research: Blocking and Privacy

**Feature**: `006-blocking-and-privacy` | **Date**: 2026-12-27 | **Spec**: [spec.md](spec.md)

This document resolves all architectural, persistence, real-time, API, security, and UI decisions for `US-06`, `US-08`, and `US-09` (Sprint 4 part 2), building directly on `001`–`004` (implemented) and `005-dm-hide-and-clear` (planned, landing Alembic revision `0007_dm_hide_and_clear` ahead of `006`). Zero new backend or frontend dependencies and zero external services are introduced.

---

## R-01: Acyclic Backend Module Placement (`blocking`) & Cross-Sprint Port

- **Decision**: Create the cohesive backend domain module `backend/app/modules/blocking/` (explicitly named in `.specify/memory/constitution.md` Principle V) containing `domain/` (`entities.py`, `errors.py`, `ports.py`), `application/` (`service.py`), `infrastructure/` (`models.py`, `repository.py`), and `api/` (`router.py`, `schemas.py`). Maintain a strictly acyclic module DAG:
  - `messaging -> conversations -> blocking -> realtime -> accounts`
  - Expose `BlockingQueryPort` (`is_blocked`, `is_blocked_between`, `get_block_state_between`, `get_blocked_partner_ids`) in `blocking/domain/ports.py` (implemented by `BlockingService` / `BlockingRepository`) so `conversations`, `messaging`, and future `007`/`008` query authoritative block state without duplicating SQL, and future `010` (`realtime` presence/typing) can consume the same port via `app.state` injection (mirroring `004`'s `SessionDisconnector` pattern) with zero circular imports.
- **Rationale**: `blocking` only needs `accounts` (authentication + target user existence + live `display_name`/`username` join) and `realtime` (publishing `user_blocked`/`user_unblocked` to the acting user). Placing `blocking` below `conversations` and `messaging` keeps the entire monolith acyclic and honors Constitution Principle V and `INV-7` (`FR-011`).
- **Alternatives considered**:
  - *Embedding block tables inside `accounts` or `conversations`*: Rejected because Constitution Principle V explicitly designates `blocking` as its own domain module and future `008` (groups) and `010` (presence) depend on block state independently of DM-specific logic.
  - *Direct cross-module ORM imports from `realtime` to `blocking`*: Rejected because `blocking` already depends on `realtime` for `RealtimeBroker`; wiring a minimal protocol via `app.state` prevents circular imports when `010` lands.

---

## R-02: Directional `user_blocks` Storage & Deterministic Blocked-Users Ordering (`A-002`)

- **Decision**: Persist directional block relationships in a new PostgreSQL table `user_blocks` (`blocker_user_id`, `blocked_user_id`, `created_at`) in Alembic migration `0008_blocking_and_privacy.py` (`down_revision = "0007_dm_hide_and_clear"`), with composite primary key `(blocker_user_id, blocked_user_id)`, `CHECK (blocker_user_id <> blocked_user_id)` (`ck_user_blocks_no_self_block`), and two targeted indexes:
  - `idx_user_blocks_blocker_created (blocker_user_id, created_at DESC, blocked_user_id ASC)` for deterministic Blocked users list ordering (most recently blocked first, tie-broken by `blocked_user_id ASC`, resolving `A-002`).
  - `idx_user_blocks_blocked_user_id (blocked_user_id, blocker_user_id)` for fast reverse-direction lookups (`is_blocked_between` and future `010` presence filtering).
  - Resolve `display_name` and immutable original-casing `username` live via `JOIN users` on every read (zero denormalized name snapshot, guaranteeing `US-04` / `FR-020` / `INV-6` accuracy).
- **Rationale**: A directional composite PK natively enforces idempotency (`INSERT ... ON CONFLICT DO NOTHING`, `FR-012`, `INV-6`), supports mutual blocking with independent unblock (`INV-4`, `FR-010`), and rejects self-blocking at the database constraint layer (`FR-002`, `INV-1`). Most-recently-blocked-first ordering matches user expectations immediately after blocking someone and is deterministic across reloads.
- **Alternatives considered**:
  - *Single unordered pair row with two boolean flags (`low_blocks_high`, `high_blocks_low`)*: Rejected because it complicates `created_at` per direction, requires row cleanup logic when both flags become false, and makes `ORDER BY blocked_at DESC` indexing awkward.
  - *Alphabetical ordering by `display_name`*: Rejected because a blocked user renaming themselves (`US-04`) would silently shuffle the blocker's list order; `created_at DESC, blocked_user_id ASC` is stable regardless of renames.

---

## R-03: Isolated Blocked-DM Sends & Zero Activity/Sidebar Leakage (`INV-2`, `INV-3`, `INV-5`)

- **Decision**: Extend `messages` with a single nullable column `visible_only_to_user_id UUID NULL REFERENCES users(id) ON DELETE CASCADE` (`CHECK (visible_only_to_user_id IS NULL OR visible_only_to_user_id = sender_id)`) and extend `conversation_members` with a single nullable column `last_isolated_message_at TIMESTAMPTZ NULL` (`CHECK (last_isolated_message_at IS NULL OR last_isolated_message_at >= joined_at)`).
  - When `sender` sends a DM to `partner`:
    1. If `blocks(sender, partner) == true`: reject authoritatively with `403 conversation_blocked` (`"Unblock this user to send messages."`) (`FR-006`, `INV-3`).
    2. If `blocks(partner, sender) == true` (and `blocks(sender, partner) == false`): accept and persist the message with `visible_only_to_user_id = sender_id`. Update `conversation_members.last_isolated_message_at = GREATEST(COALESCE(last_isolated_message_at, effective_created_at), effective_created_at)` and `is_hidden = FALSE` **strictly on `sender`'s row**. Do **NOT** update `conversations.last_message_at`, do **NOT** un-hide `partner`'s `conversation_members.is_hidden`, and publish `message_created` **strictly to `sender`** (zero WS events to `partner`).
    3. If neither blocks the other: persist normally (`visible_only_to_user_id = NULL`), update `conversations.last_message_at`, un-hide hidden members (`005`), and publish `message_created` to both participants.
  - Every message query (`list_messages_page`, sidebar `latest` preview, `unread` count/first-unread, `mark_conversation_read` `max_seq`, `clear_conversation` `max_seq`/`max_created_at`, and `007` search seam) enforces the unified visibility predicate:
    `(m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = :user_id)` combined with `005`'s clear cutoff.
  - Every sidebar/detail query computes viewer-scoped activity time:
    `viewer_last_message_at = NULLIF(GREATEST(COALESCE(c.last_message_at, '-infinity'::timestamptz), COALESCE(cm.last_isolated_message_at, '-infinity'::timestamptz)), '-infinity'::timestamptz)` and `effective_activity_at = COALESCE(viewer_last_message_at, c.created_at)`.
- **Rationale**: Leaving `conversations.last_message_at` untouched on isolated sends guarantees 0% leakage to the blocker's sidebar sort order, activity timestamp, preview, unread count, hidden status (`005` `FR-009`), or pre-first-message DM reveal (`003` `INV-3`), while `cm.last_isolated_message_at` guarantees the blocked user's own sidebar updates normally and never jumps backward or loses their messages after unblock (`Clarification Q2`, `FR-007`, `FR-015`). It also cleanly enables Sprint 8 (`010`) to keep `visible_only_to_user_id IS NOT NULL` messages permanently at `"Sent"`.
- **Alternatives considered**:
  - *Rejecting blocked user's send with `403`*: Rejected — directly violates WhatsApp-style discretion (`INV-2`, `FR-003`, `FR-007`).
  - *Dropping the blocked user's message without persisting it*: Rejected — breaks reload durability for the blocked user (making the message vanish on reload would leak the block, violating `INV-2`, `INV-3`, and `Clarification Q2`).
  - *Separate `isolated_messages` table*: Rejected — duplicates sequence ordering, pagination, clear-cutoff logic, and feed union queries, adding complexity and index overhead on Neon Free Tier.
  - *Updating shared `conversations.last_message_at` on isolated sends*: Rejected — would bump the blocker's sidebar row to the top and alter their activity timestamp, leaking that the blocked user sent a message (`FR-007`, `INV-3`).

---

## R-04: REST API Design, Neutral Authorization & Rate Limiting (`A-005`, `FR-001`, `FR-002`, `FR-024`)

- **Decision**: Expose three authenticated endpoints under `/api/v1/blocks` (adding `"/api/v1/blocks"` to `_NO_STORE_PREFIXES` in `backend/app/main.py`):
  - `GET /api/v1/blocks` — returns the signed-in user's blocked users list (`items: list[BlockedUserEntryResponse]`).
  - `PUT /api/v1/blocks/{user_id}` — idempotently blocks `user_id` (`200 OK`, returns `{ "blocked_user": { ... } }`). Rejects self-block with `400 self_block_not_allowed` and malformed/non-existent `user_id` with `404 user_unavailable`.
  - `DELETE /api/v1/blocks/{user_id}` — idempotently unblocks `user_id` (`200 OK`, returns `{ "unblocked_user_id": "<uuid>" }`). Rejects malformed UUID with `404 user_unavailable`; valid UUIDs not currently blocked succeed idempotently (`200 OK`, zero WS event emitted).
  - Add strictly additive `is_blocked_by_me: bool = False` to `ConversationSummaryResponse` (`GET /api/v1/conversations`, `GET /api/v1/conversations/{id}`, `POST /api/v1/conversations/dm`, `GET /api/v1/search`) — NEVER exposing `is_blocked_by_partner` or `is_blocked_between` to clients (`INV-2`).
  - Add user-keyed rate limits in `backend/app/core/rate_limit.py` (resolving `A-005`):
    - `USER_BLOCK_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)` (`block_user:user:{user_id}`)
    - `USER_UNBLOCK_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)` (`unblock_user:user:{user_id}`)
- **Rationale**: `PUT` and `DELETE` on `/api/v1/blocks/{user_id}` express idempotency (`FR-012`, `FR-017`) natively in REST semantics, strictly scope ownership to `current_user.id` from the verified session (`FR-001`), and reuse existing `InMemoryRateLimiter` + `RateLimitedError` (`429` + `Retry-After`). Exposing only `is_blocked_by_me` prevents any client-side leakage of whether the partner blocks the viewer.
- **Alternatives considered**:
  - *`POST /api/v1/users/{id}/block` and `DELETE /api/v1/users/{id}/block`*: Rejected to keep all blocking routes cleanly isolated under the `blocking` module's `/api/v1/blocks` prefix rather than scattering them into `accounts`.
  - *Returning `404` when unblocking a user who is not blocked*: Rejected — violates `FR-017` and `INV-6` idempotency.

---

## R-05: Acting-User-Only Real-Time Convergence Events (`INV-2`, `INV-9`, `FR-022`)

- **Decision**: Add two `v: 1` server-to-client WebSocket events in `backend/app/modules/realtime/domain/events.py` and `frontend/src/features/realtime/types.ts`:
  - `user_blocked`: `{ "blocked_user": { "id", "display_name", "username", "blocked_at" } }`
  - `user_unblocked`: `{ "unblocked_user_id": "<uuid>" }`
  - Both are published strictly post-commit via `RealtimeBroker.publish_to_user(current_user_id, ...)` **only when state transitioned** (`changed == True`), and NEVER published to the blocked/unblocked user (`INV-2`).
  - Client `applyRealtimeServerEvent` updates `["blocks"]` cache, toggles `is_blocked_by_me` on matching cached `["conversations", ...]` lists/detail entries (leaving previews, timestamps, unread counts, and hidden status untouched), and clears any unsent in-memory draft on `user_blocked` (`INV-8`).
- **Rationale**: Reuses the exact `005` `publish_to_user` pattern (`dm_hidden`/`dm_unhidden`/`dm_cleared`), guaranteeing zero leakage to the blocked user and immediate multi-tab/multi-device convergence for the acting user without extra polling or page reloads.
- **Alternatives considered**:
  - *Requiring manual reload or polling `GET /api/v1/blocks`*: Rejected — violates `FR-022` and `INV-9`.
  - *Emitting `conversation_updated` to both participants*: Rejected — violates `INV-2` discretion.

---

## R-06: Accessible Partner Profile Popover, Block Confirmation Modal & Composer Replacement (`Clarifications Q1–Q5`, `INV-8`, `INV-10`)

- **Decision**: Implement all new UI surfaces in a cohesive `frontend/src/features/blocking/` slice with zero new npm dependencies (matching `005`'s zero-dependency accessible menu/dialog pattern):
  1. **DM Header Entry Points (`FR-004`, `Clarification Q5`)**:
     - Keep `<h1 ref={titleHeadingRef} tabIndex={-1}>` as the mobile focus target (`002` `INV-6`). Place an accessible trigger `<button type="button" aria-haspopup="dialog" aria-expanded={isProfileOpen}>` inside `<h1>` (valid HTML5 phrasing content) wrapping the partner `display_name` (preserving consecutive internal spaces via `whitespace-pre` and truncating cleanly with `min-w-0 truncate`), with `min-h-11` (`>= 44px`) touch area, opening `PartnerProfilePopover`.
     - Extend the open DM header `ConversationActionMenu` (`005`) with `"View profile"` (opens `PartnerProfilePopover`) and `"Block"` (when `!isBlockedByMe`, opens `BlockUserDialog`) or `"Unblock"` (when `isBlockedByMe`, executes immediately with no modal).
     - Keep the sidebar DM row menu (`005`) unchanged (`"Hide chat"` only) and keep blocked sidebar rows visually unchanged with zero `"Blocked"` badge (`Clarification Q3`, `INV-3`).
  2. **`PartnerProfilePopover`**: Accessible dialog/sheet displaying live `display_name` (`whitespace-pre`), immutable `@username` (original casing), Close button (`min-h-11 min-w-11`), and direct `Block` / `Unblock` action (`min-h-11`). Closes on Close button, outside click, or `Escape` without deselecting the active conversation.
  3. **`BlockUserDialog`**: Zero-dependency portal `role="alertdialog"` (`aria-modal="true"`) explaining that blocking stops direct messages from this person without notifying them, with explicit `Cancel` and `Block` buttons (`min-h-11`), keyboard focus trap, focus restoration, and 100% no-op dismissal on Cancel / backdrop / `Escape` (`FR-005`, `INV-8`). Confirming discards any unsent in-memory composer draft (`useDraftStore.getState().clearDraft(conversationId)`).
  4. **`BlockedComposerNotice` (`Clarification Q1`, `FR-006`)**: When `activeConversation.isBlockedByMe === true`, completely replaces `<MessageComposer />` inside `ConversationPanel` (zero `<textarea>` or `Send` button rendered), showing a calm notice stating the user is blocked and a direct `Unblock` button (`min-h-11`, no extra modal, `FR-013`).
  5. **`BlockedUsersSection` (`US-08`, `FR-018`–`FR-020`)**: Rendered inside `SettingsPage.tsx` below the profile card with `<h2>Blocked users</h2>`, friendly empty state when empty, live `display_name` (`whitespace-pre truncate`) + immutable `@username` + direct `Unblock` button (`min-h-11`) per row, and honest inline `role="alert"` on network/rate-limit failure (`FR-023`, `FR-024`).
- **Rationale**: Satisfies all 5 Clarifications verbatim, preserves `002`'s mobile focus and `Escape` overlay guards, requires zero new packages, and keeps all primary controls `>= 44x44px` with zero horizontal overflow down to `320px`.
- **Alternatives considered**:
  - *Adding `@radix-ui/react-dialog` or `@radix-ui/react-popover`*: Rejected — unnecessary dependency addition when `005` already establishes a lightweight, fully tested zero-dependency focus-trapped dialog and popover pattern.
  - *Keeping a disabled `<textarea>` visible under a banner*: Rejected — explicitly ruled out by `Clarification Q1` ("Completely replace the composer").
  - *Dedicated `/settings/blocked` sub-route*: Rejected — `SettingsPage` is a compact single-column account settings screen; embedding `BlockedUsersSection` directly in Account Settings keeps navigation immediate and preserves all `001`–`005` routes and tests untouched.

---

## R-07: Concurrent Block vs Send Serialization & `005` Clear/Hide Interoperability (`INV-3`, `INV-5`)

- **Decision**:
  - Inside `MessagingService.send_message` / `MessagingRepository.create_message_and_touch_conversation`, check `get_block_state_between(sender_id, partner_id)` **after** acquiring the existing `conversations` `FOR UPDATE` row lock (or re-read inside the same transaction under lock) so concurrent `Block` + `send_message` requests serialize cleanly without race leakage.
  - Inside `ConversationsRepository.clear_conversation` and `mark_conversation_read`, filter `messages` by `(m.visible_only_to_user_id IS NULL OR m.visible_only_to_user_id = :user_id)` so a blocker clearing or marking read never observes or exposes the blocked user's isolated message `seq` or `created_at`.
  - When `A` hides a blocked DM (`005` `US-12`), `B`'s isolated send does NOT touch `cm_A.is_hidden`, so the DM never resurfaces (`FR-009`, `INV-5`). When `A` reopens the hidden blocked DM via sidebar search (`People`), `POST /api/v1/conversations/dm` restores `cm_A.is_hidden = FALSE` and returns `is_blocked_by_me: true`, rendering `BlockedComposerNotice` immediately (`FR-009`, `A-006`).
- **Rationale**: Preserves the exact lock ordering established in `003`/`005` (zero deadlock risk) and guarantees zero existence or timestamp leakage across every `005` + `006` interaction.
- **Alternatives considered**:
  - *Checking block status outside the send transaction*: Rejected — opens a race window where a block commits milliseconds before `send_message` commits, potentially leaking a message to the blocker.
