# Phase 0 Research & Technical Decisions: Presence, Typing Indicators, and Delivery/Read Receipts

**Feature**: `010-presence-typing-and-receipts`  
**Date**: 2026-12-30  
**Spec**: [spec.md](spec.md)

Every technical decision below resolves a deferred assumption (`A-001`–`A-007`), architectural seam, or requirement (`FR-001`–`FR-024`, `INV-1`–`INV-9`, `SC-001`–`SC-006`) using only dependencies already present in the repository and honoring `.specify/memory/constitution.md` (v1.1.0).

---

## R-01: Acyclic Backend Module Wiring for Presence, Typing, and Receipts

- **Decision**: Keep the existing 5-module backend monolith DAG strictly acyclic (`messaging -> conversations -> blocking -> realtime -> accounts`) by introducing three minimal, justified port interfaces wired at application startup in `app/main.py`:
  1. `RealtimeLifecycleHandler` (defined in `realtime/domain/ports.py`, implemented in `backend/app/modules/messaging/application/realtime_lifecycle.py` wired via `app.state.realtime_lifecycle_handler`): handles `on_user_connected(user_id, became_online)`, `on_user_disconnected(user_id)` (triggered centrally by `InMemoryRealtimeBroker` whenever `unregister_connection` empties `_by_user[user_id]`), and `on_typing_signal(user_id, conversation_id, is_typing)`.
  2. `BlockPresenceNotifier` (defined in `blocking/domain/ports.py`, wired on `app.state`): called by `BlockingService` after committing a block or unblock so `DM(A, B)` presence and typing indicators update live for both participants without `blocking` importing `conversations` or `messaging`.
  3. `ConversationReceiptHook` (defined in `conversations/domain/ports.py`, implemented by `backend/app/modules/messaging/application/realtime_lifecycle.py` and injected via `conversations/api/router.py`): invoked by `ConversationsService` on `mark_conversation_read`, `leave_group`, and `remove_group_member` so all `message_receipts` and `E(m)` SQL stays exclusively in `messaging/infrastructure/repository.py` and typing clears cleanly on departure without `conversations` importing `messaging`.
- **Rationale**: Mirrors the exact `SessionDisconnector` pattern established in `004-realtime-sidebar-and-navigation` (`R-02`), keeps `realtime` and `blocking` independent of higher-level domain modules, satisfies Constitution Principle V, and avoids introducing a new top-level module. *(Traces to `INV-1`, `INV-2`, `INV-3`, `FR-001`, `FR-015`, `FR-016`, `FR-021`)*
- **Alternatives considered**:
  - *Creating a new `presence` top-level module*: Rejected because Constitution Principle V explicitly fixes the 5 cohesive backend modules (`accounts`, `blocking`, `conversations`, `messaging`, `realtime`), and live presence/typing belong naturally to `realtime` + `accounts.last_seen_at`.
  - *Importing `ConversationsRepository` and `MessagingRepository` directly inside `realtime/api/router.py`*: Rejected because `conversations` and `messaging` already import `realtime.domain`, which would create a circular module dependency.

---

## R-02: Multi-Session Ephemeral Online Presence & Disconnect-Only `last_seen_at` Persistence

- **Decision**: Derive `is_online(user_id)` strictly from `InMemoryRealtimeBroker.is_user_online(user_id)` (`len(self._by_user.get(user_id, ())) >= 1`). Add a nullable `last_seen_at TIMESTAMPTZ` column to `users` (Alembic migration `0015_presence_and_receipts.py`) with `CHECK (last_seen_at IS NULL OR last_seen_at >= created_at)`. Persist `users.last_seen_at = now_utc` **only** when a user's active connection count transitions from `>= 1` to `0` (last active WebSocket disconnects or is forcibly closed on sign-out/revocation). On transition `0 -> 1` or `1 -> 0`, query the user's unblocked DM partner IDs (`is_blocked_between == false`) and publish `presence_updated` only to currently online partners. When `is_online == false` and `last_seen_at IS NULL` (brand-new user who has never disconnected yet), the DM header omits Line 2 rather than fabricating a timestamp.
- **Rationale**: Satisfies Constitution Principle IV ("Live online presence and typing indicators MUST remain ephemeral in memory, persisting `last_seen` only on disconnect or throttled intervals to conserve Neon compute hours"), enforces `INV-2` multi-session accuracy (closing Tab 1 while Tab 2 remains open never marks the user offline), and guarantees `0` invented timestamps (`spec.md` §`Edge Cases`). *(Traces to `US-14`, `FR-014`–`FR-017`, `FR-023`, `INV-2`, `INV-9`, `SC-001`, `SC-006`)*
- **Alternatives considered**:
  - *Persisting `last_seen_at` on every REST request or 30s WebSocket ping*: Rejected because frequent writes keep Neon Free Tier compute awake continuously and violate Constitution Principle IV.
  - *Deriving online status from `device_sessions` rows in PostgreSQL*: Rejected because a signed-in user with all browser tabs closed still has an unrevoked `device_sessions` row, which would falsely show `"Online"` when offline.

---

## R-03: Discreet Bidirectional Block Suppression for Presence and Typing

- **Decision**: Represent DM partner presence on REST responses (`ConversationSummaryResponse.partner_presence`) and WebSocket events (`presence_updated.payload.presence`) as a nullable object `{ "is_online": bool, "last_seen_at": datetime | null } | null`. Whenever `is_blocked_between(viewer_id, partner_id) == true`, the server returns `null` (never exposing `is_online` or `last_seen_at` and never emitting any block-named flag to the blocked user). On `PUT /api/v1/blocks/{target_id}`, immediately clear any active typing state in `DM(A, B)` and push `presence_updated(..., presence=None)` plus `typing_updated(..., typers=[])` (if active) to both users. On `DELETE /api/v1/blocks/{target_id}`, re-evaluate `is_blocked_between(A, B)`; only when `false` (no reverse block) push each user's live presence to the other if online.
- **Rationale**: Guarantees 100% bidirectional suppression (`INV-3`, `SC-002`) with live transitions while a DM is open (`FR-016`, `FR-021`) and zero block disclosure to the blocked user (`006` `INV-2`). Using `null` instead of a boolean `blocked` field prevents leaking reverse-block state on wire payloads. *(Traces to `US-14` S4, `US-36` S4, `FR-016`, `FR-021`, `INV-3`, `SC-002`)*
- **Alternatives considered**:
  - *Client-side hiding using `is_blocked_by_me` only*: Rejected because the blocked user does not know they are blocked (`is_blocked_by_me == false`), so server-side suppression is mandatory (`INV-3`).
  - *Sending a `block_state_changed` event to the blocked user*: Rejected because it would violate discreet blocking (`006` `INV-2`).

---

## R-04: Ephemeral Typing Indicator Protocol, Inactivity Timeout (`A-001`), Ordering (`A-003`), and Throttling (`A-007`)

- **Decision**: Transport typing signals over the existing authenticated WebSocket (`WS /api/v1/ws`) using `v: 1` client frames `typing_start` and `typing_stop` (`{ "v": 1, "type": "typing_start" | "typing_stop", "payload": { "conversation_id": "<uuid>" } }`). Maintain an in-memory `InMemoryTypingTracker` in `backend/app/modules/realtime/infrastructure/typing_tracker.py` storing per-conversation active typers `{ user_id -> TypingEntry(user_id, display_name, started_at_utc, expires_at_mono) }` with:
  - **Client throttle & local pause timeout (`A-001`)**: Client emits `typing_start` immediately when composer input transitions from empty/idle to non-empty, refreshes `typing_start` at most once every `2.5s` while keystrokes continue, and emits `typing_stop` immediately when the draft becomes empty, on message send, on conversation switch/unmount, or after `3.5s` of local typing inactivity.
  - **Server authoritative auto-expiration (`A-001`)**: Server schedules a `5.0s` `asyncio` expiry timer per `(conversation_id, user_id)` entry (reset on each `typing_start` refresh) and immediately removes the entry on `typing_stop`, `send_message`, `leave_group`, `remove_group_member`, `block_user`, or last-WS disconnect.
  - **Deterministic ordering (`A-003`)**: Sort active typers in a conversation by `(started_at_utc ASC, user_id ASC)` so 2-person labels (`"[Name 1] and [Name 2] are typing..."`) remain stable without visual flickering.
  - **Rate limiting (`A-007`)**: Add `TYPING_SIGNAL_USER_RULE = RateLimitRule(max_attempts=15, window_seconds=10)` keyed by `typing_signal:user:{user_id}`; excess `typing_start` frames are silently dropped without disconnecting the socket, while `MAX_CLIENT_FRAMES_PER_WINDOW` is raised from `20` to `40` per `10.0s` so normal multi-tab `ping` + `typing` traffic never hits `1008` policy disconnect.
  - **Broadcast payload**: Publish `typing_updated` (`{ "conversation_id": "<uuid>", "typers": [{ "user_id": "<uuid>", "display_name": "..." }] }`) to all active participants of `conversation_id` (excluding departed group members and suppressing entirely for blocked DMs); clients filter out `currentUserId` so a user never sees their own typing indicator across tabs.
- **Rationale**: Zero database writes for ephemeral typing (Constitution Principle IV), sub-second propagation (`SC-001`), resilient auto-clearing even if a client crashes mid-type (`FR-020`), deterministic anti-flicker ordering (`A-003`), and silent server-side authorization preventing block or membership leakage (`INV-1`, `INV-3`, `INV-5`). *(Traces to `US-36`, `FR-018`–`FR-022`, `FR-024`, `INV-5`, `A-001`, `A-003`, `A-007`, `SC-001`, `SC-002`, `SC-005`)*
- **Alternatives considered**:
  - *REST `POST /conversations/{id}/typing` endpoint*: Rejected due to higher latency, unnecessary HTTP/CORS preflight overhead, and DB session checkout per keystroke burst.
  - *Alphabetical sorting of typers*: Rejected because a second typer with an alphabetically earlier name would jump in front of the first typer mid-sentence, causing visual flicker.

---

## R-05: Durable Per-Recipient Receipts (`message_receipts`) & Monotonic Aggregate `messages.receipt_status`

- **Decision**:
  1. Add `receipt_status VARCHAR(16) NOT NULL DEFAULT 'sent'` to `messages` (`CHECK (receipt_status IN ('sent', 'delivered', 'read'))`) and a new `message_receipts` table (`message_id`, `recipient_user_id`, `delivered_at TIMESTAMPTZ NOT NULL`, `read_at TIMESTAMPTZ NULL`, composite PK `(message_id, recipient_user_id)`, `CHECK (read_at IS NULL OR read_at >= delivered_at)`, plus index `idx_message_receipts_recipient_msg`).
  2. **Delivery trigger**:
     - *Online recipient on send*: After `send_message` commits `m` (with `receipt_status = 'sent'`), `MessagingService` delivers `message_created` via `RealtimeBroker.publish_to_user(recipient_id, ...)` for each eligible active recipient (`visible_only_to_user_id IS NULL`). For every recipient where `publish_to_user` delivered to `>= 1` active socket, upsert `message_receipts(m.id, recipient_id, delivered_at=now_utc)` and recalculate `m.receipt_status`.
     - *Offline recipient reconnection*: In `on_user_connected(user_id)` (immediately after `WS /api/v1/ws` registers the connection), batch-insert `message_receipts` (`delivered_at = now_utc`, `ON CONFLICT DO NOTHING`) for all non-deleted, non-isolated `user_message` rows visible to `user_id` where `sender_id != user_id`, `user_id` is an active member (and unblocked for DMs), and no receipt row exists yet; recalculate affected messages' `receipt_status` and publish `message_receipt_updated` to each affected sender.
  3. **Read trigger**: Inside `ConversationsService.mark_conversation_read`, when `last_read_seq` advances for an active member (excluding departed group members since they are not in `E(m)`), upsert `message_receipts` (`delivered_at = COALESCE(delivered_at, now_utc)`, `read_at = COALESCE(read_at, now_utc)`) for all visible non-deleted, non-isolated `user_message` rows with `sender_id != viewer_id` and `seq <= new_last_read_seq` that are still unread by `viewer_id`; recalculate aggregate `receipt_status` for affected messages and publish `message_receipt_updated` to each affected sender (always emitting when a group member reads `m` so open **Message details** panels refresh live per `FR-012`, even if aggregate status stays `'delivered'`).
  4. **Departure / removal recalculation (`FR-009`, `INV-7`)**: Inside `leave_group` and `remove_group_member` (after closing the departing member's interval and setting `status IN ('left', 'removed')`), recalculate aggregate `receipt_status` for all non-deleted `user_message` rows in group `G` where `receipt_status IN ('sent', 'delivered')` over the new eligible set `E'(m)`:
     - `E'(m) = { u in conversation_members(G) | u.status = 'active' AND u.user_id != m.sender_id AND EXISTS non-discarded group_membership_intervals covering m.seq }`.
     - If `|E'(m)| == 0`: do **not** promote (`INV-7` solo-member / zero-eligible boundary).
     - If `|E'(m)| >= 1` and all `u in E'(m)` have `read_at IS NOT NULL`: monotonically update `m.receipt_status = 'read'`.
     - Else if `|E'(m)| >= 1` and `m.receipt_status == 'sent'` and all `u in E'(m)` have `delivered_at IS NOT NULL`: monotonically update `m.receipt_status = 'delivered'`.
     - Publish `message_receipt_updated` to each affected active sender (plus a lightweight invalidation signal for open **Message details** panels in `G`).
- **Rationale**: Storing monotonic `messages.receipt_status` makes `GET /conversations/{id}/messages` O(1) per message with zero receipt-table joins during feed scrolling, mathematically guarantees `Sent -> Delivered -> Read` monotonicity (`INV-6`, `SC-003`), isolates blocked-DM sends permanently at `'sent'` (`INV-4`, `SC-002`), handles `009` multi-interval absence gaps exactly via `group_membership_intervals` (`INV-7`, `SC-004`), and keeps Neon Free Tier query costs minimal. *(Traces to `US-37`, `US-38`, `FR-002`–`FR-013`, `FR-023`, `INV-4`, `INV-6`, `INV-7`, `INV-8`, `SC-002`–`SC-004`, `SC-006`)*
- **Alternatives considered**:
  - *Computing aggregate `receipt_status` dynamically on every `GET /messages` query*: Rejected because correlating `messages` against `conversation_members`, `group_membership_intervals`, and `message_receipts` on every 50-message page load is expensive on Neon Free Tier and risks accidental backward regression if membership state shifts.
  - *Deriving group read timestamps solely from `conversation_members.last_read_at`*: Rejected because `last_read_at` is overwritten whenever a member reads newer messages, destroying the exact per-message `read_at_utc` required by `US-38` S3 and `INV-8`.

---

## R-06: Group Message Details Endpoint, Deterministic Ordering (`A-004`), and Rate Limit (`A-007`)

- **Decision**: Add `GET /api/v1/conversations/{conversation_id}/messages/{message_id}/details` inside `backend/app/modules/messaging/api/router.py` (under existing `_NO_STORE_PREFIXES` `/api/v1/conversations`), gated by `MESSAGE_DETAILS_USER_RULE = RateLimitRule(max_attempts=30, window_seconds=60)` keyed by `msg_details:user:{user_id}`. Enforce strict server-side authorization: caller must be an active member of group `conversation_id`, `message.kind == 'user_message'`, `message.deleted_at IS NULL` (`409 message_already_deleted` via existing `MessageAlreadyDeletedError` if deleted), and `message.sender_id == current_user.id` (`403 message_details_forbidden` for other active group members; `404 conversation_unavailable` for non-members, departed members, or DMs). Partition `E(m)` into:
  - `read_by`: sorted by `(read_at DESC, lower(display_name) ASC, user_id ASC)` (most recent reader first, deterministic tie-break).
  - `unread_by`: sorted by `(lower(display_name) ASC, user_id ASC)` (alphabetical by display name, deterministic tie-break).
  Both lists `JOIN users` live so `US-04` display-name updates reflect immediately.
- **Rationale**: Enforces `INV-1`, `INV-7`, `INV-8`, and `FR-011`–`FR-013` authoritatively on the server, guarantees an exact disjoint partition `users(read_by) ∪ unread_by == E(m)`, provides deterministic flicker-free ordering (`A-004`), and bounds query load (`A-007`). *(Traces to `US-38` S3, `FR-001`, `FR-011`–`FR-013`, `FR-024`, `INV-1`, `INV-7`, `INV-8`, `A-004`, `A-007`, `SC-004`)*
- **Alternatives considered**:
  - *Embedding `read_by` / `unread_by` arrays inside every `MessageItemResponse` in `GET /messages`*: Rejected because 50 messages x 100 members would bloat payloads up to 5,000 member objects per page and expose reader details to non-senders.

---

## R-07: Zero-Dependency WCAG 2.2 AA UI Surfaces & Exact Upstream Literals (`A-002`, `A-005`)

- **Decision**: Implement all new UI surfaces using existing Tailwind CSS v4 tokens, `lucide-react` (`Check`, `CheckCheck`, `Info`, `X`), and native `Intl.DateTimeFormat` (`date-format.ts`, `hourCycle: "h23"`) with zero new npm packages:
  1. **DM Header 3-Line Stack (`ConversationPanel.tsx`)**: Line 1 `display_name` (clickable trigger for `PartnerProfilePopover`), Line 2 live status (`"[Name] is typing..."` while typing, else `"Online"`, else `"Last seen Today, HH:MM"` / `"Last seen Yesterday, HH:MM"` / `"Last seen 21 December 2026, HH:MM"`, collapsing cleanly when blocked or when offline with `last_seen_at === null`), Line 3 `@username`.
  2. **Dual-Placement Typing Indicator**: Simultaneously (a) temporarily replace Line 2 header subtitle in DMs or `"N members"` in active groups with the formatted typing text (`"[Name] is typing..."`, `"[Name 1] and [Name 2] are typing..."`, `"Several people are typing..."`), and (b) render a compact left-aligned ephemeral `TypingIndicatorBubble` at the bottom of `MessageFeed` (only when near the bottom, never yanking scroll when reading older history) with CSS-animated typing dots (`motion-reduce:animate-none`) and accessible text (`"[Name] is typing..."` in DMs; formatted group text alongside/above dots in groups).
  3. **Receipt Check Icons (`MessageReceiptIndicator.tsx`, `A-005`)**: Rendered strictly on own non-deleted `user_message` bubbles next to the timestamp: single `Check` (`Sent`), muted `CheckCheck` (`Delivered`), accent-highlighted `CheckCheck` (`Read` using a WCAG AA `>= 4.5:1` contrast token on `bg-bubble-own` — distinct in both icon shape/stroke and color), paired with `aria-label` and `title` tooltip reading `"Sent"`, `"Delivered"`, or `"Read"`.
  4. **Permanent `"Message details"` Menu Item & `MessageDetailsDrawer.tsx`**: Add `"Message details"` (`Info` icon) to `MessageActionMenu` for own non-deleted group messages when the viewer is an active group member, **outside** the 15-minute `isWithinEditDeleteWindow` check (`FR-011`). Clicking opens `MessageDetailsDrawer` — a right-anchored slide-over sheet on desktop and full-width drawer on mobile (matching `GroupDetailsDrawer`), with focus trapping/restoration, `Escape` dismissal without deselecting the active conversation (`002` `INV-6`), `"Read by"` (with exact 24-hour local date/time via the shared `formatRelativeDateTime` helper in `date-format.ts`: `"Today, HH:MM"` / `"Yesterday, HH:MM"` / `"21 December 2026, HH:MM"`, also reused by `formatLastSeenLabel`) and `"Not yet read"` sections, honest empty state for 1-member groups (`0` eligible recipients), and clean closure/deleted notice if the message is deleted while open (`FR-013`).
- **Rationale**: Satisfies 100% of `spec.md` §`Clarifications`, `FR-002`, `FR-011`–`FR-014`, `FR-016`–`FR-022`, `FR-024`, `INV-9`, `SC-005`, `SC-006`, and Constitution Principles I & II with zero new dependencies.
- **Alternatives considered**:
  - *Adding `@radix-ui/react-dialog` or `@radix-ui/react-tooltip`*: Rejected because zero-dependency portal drawers/dialogs and accessible tooltips are already established in `GroupDetailsDrawer` and `MessageBubble`, keeping bundle size minimal.
