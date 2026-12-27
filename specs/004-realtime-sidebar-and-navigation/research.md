# Phase 0 Research: Realtime Sidebar and Navigation

**Feature**: `004-realtime-sidebar-and-navigation` | **Date**: 2026-12-26 | **Spec**: [spec.md](spec.md)

Every material technical decision for Sprint 3 is recorded below in strict `Decision / Rationale / Alternatives considered` format, anchored strictly to `spec.md`, `.specify/memory/constitution.md` (v1.1.0), `001`–`003` plans, and the verified repository codebase. Zero new dependencies and zero external services are introduced.

---

## R-01: Real-Time Transport, Single-Use WebSocket Tickets & CSWSH Protection

**Decision**: Use FastAPI/Starlette native WebSockets at `WS /api/v1/ws?ticket=<opaque-ticket>` authenticated via short-lived, single-use tickets issued by `POST /api/v1/auth/ws-ticket` (protected by `get_current_session` + `get_current_user`, `Cache-Control: no-store`, rate-limited at `30/60s` per user). Tickets are 256-bit CSPRNG opaque strings (`secrets.token_urlsafe(32)`) stored only as SHA-256 digests in a bounded in-memory `InMemoryWsTicketStore` (30-second TTL, max `10,000` entries, atomic single-use `pop` on handshake). During handshake, re-verify `device_session.status_at(now_utc) == "active"` in PostgreSQL and release the DB session immediately before entering the message loop. Validate the `Origin` header against `settings.cors_origins_list` (rejecting mismatched origins with close code `4403`, and rejecting missing `Origin` in `staging`/`production` with `4403`).

**Rationale**: Directly fulfills Constitution Principle IV (native WebSockets, zero Redis) and Principle VI (no long-lived JWT/refresh token in query strings; `POST /api/v1/auth/ws-ticket` seam explicitly reserved by `001` `contracts/rest-api.md`). Re-checking the session row once at upgrade closes the millisecond race between ticket issuance and logout/password reset while avoiding idle-in-transaction Neon connections while sockets stay open. `Origin` enforcement prevents Cross-Site WebSocket Hijacking (CSWSH) across `*.onrender.com`. Satisfies `FR-001`, `FR-002`, `INV-1`, and `SC-002`.

**Alternatives considered**:
- *Passing Access JWT in `?token=` query string*: Rejected — violates Constitution Principle VI and leaks credentials into proxy/server access logs.
- *Persisting WS tickets in a PostgreSQL table*: Rejected — unnecessary DB write/delete churn and Neon compute wakeups for ephemeral 30-second single-use tokens on a single-worker instance.
- *Server-Sent Events (SSE)*: Rejected — Constitution Principle IV specifies native WebSockets and upcoming sprints (`010`) require bidirectional low-overhead typing/presence frames on the same socket.

---

## R-02: Acyclic Modular Monolith DAG & `RealtimeBroker` Port

**Decision**: Introduce `backend/app/modules/realtime/` with a `RealtimeBroker` protocol (`publish_to_user`, `publish_to_users`, `disconnect_sessions`, `disconnect_user`, `update_session_expiry`, `register_connection`, `unregister_connection`, `active_connection_count`) and an `asyncio` `InMemoryRealtimeBroker` adapter wired onto `app.state.realtime_broker` in `app/main.py`. Keep module dependencies strictly acyclic (`messaging -> conversations -> realtime -> accounts`, with `messaging -> accounts` and `conversations -> accounts`). Define a minimal `SessionDisconnector` protocol in `app/modules/accounts/domain/ports.py` (structurally satisfied by `InMemoryRealtimeBroker`) injected into `AccountsService` via FastAPI dependency from `request.app.state.realtime_broker`, so `accounts` imports zero code from `realtime`, `conversations`, or `messaging`.

**Rationale**: Matches Constitution Principle IV (in-memory `asyncio` broker behind a Redis-ready `RealtimeBroker` port) and Principle V (modular monolith, no circular imports). Wiring `SessionDisconnector` via `app.state` ensures `logout` (`session_id`), `refresh` token-reuse revocation (`session_id`), and `password_reset` (`user_id`) terminate live WebSocket delivery instantaneously post-commit (`post_revocation_events == 0`), while `refresh` success updates the connection's tracked `session_expires_at` in memory so idle-expired sessions are dropped before any frame is sent without querying PostgreSQL per broadcast. Satisfies `FR-002`, `FR-003`, `INV-1`, `INV-2`, and `SC-002`.

**Alternatives considered**:
- *Polling PostgreSQL for revoked sessions before every broadcast*: Rejected — wastes Neon compute hours and breaks single-worker latency guarantees.
- *Redis Pub/Sub*: Rejected — unapproved external service violating Render Free Tier constraints (Constitution Principle IV).
- *Importing `realtime` directly inside `accounts`*: Rejected — creates a circular import cycle with `realtime -> accounts` auth dependencies.

---

## R-03: Versioned WebSocket Event Envelope, Heartbeat & Transparent Reconnect

**Decision**: Use a versioned JSON event envelope (`v: 1`, `type`, `event_id`, `occurred_at`, `payload`) with active `004` types (`connected`, `ping`, `pong`, `message_created`, `read_state_updated`) and documented, typed extensible seam payloads for future sprints (`message_edited`, `message_deleted`, `group_updated` per `007`/`008`/`009`). On the client, send `{"v":1,"type":"ping"}` every `30s`; the server replies `{"v":1,"type":"pong"}` without DB access. On send, enforce a `5s` per-socket send timeout under a per-connection `asyncio.Lock` so stalled clients never block healthy recipients and are evicted cleanly. On disconnect, the frontend reconnects automatically with bounded exponential backoff (`500ms -> 1s -> 2s -> 4s -> 8s -> 15s` cap, `±20%` jitter). On close code `4401`, perform at most one `refreshSessionSingleFlight()` attempt; if refresh fails, clear auth session and redirect to `/login`. After any transparent reconnect (not the initial connect), quietly refetch `["conversations"]` and the active conversation's `["messages", activeConversationId]` query.

**Rationale**: Satisfies `FR-003`–`FR-006`, `INV-2`, `INV-7`, `A-004`, and `SC-001`–`SC-002` while strictly deferring visible offline banners, `"Not sent"`/`"Retry"` queues, and event-cursor catch-up to `012-offline-recovery`. Bounded send timeouts protect the 512 MB RAM Render Free Tier process against slowloris/zombie tabs.

**Alternatives considered**:
- *Persistent event-log table and `Last-Event-ID` catch-up in `004`*: Rejected — explicitly deferred to `012-offline-recovery` by `spec.md` §Out of Scope and Clarification 2026-12-26.
- *Unbounded instant reconnect loop*: Rejected — risks thundering-herd load against the single Uvicorn worker and Neon during transient restarts.
- *Showing an offline banner during `004`*: Rejected — explicitly out of scope per `spec.md` (`012-offline-recovery`).

---

## R-04: Single Chronological Read Cursor (`conversation_members.last_read_seq`)

**Decision**: Extend `conversation_members` in Alembic migration `0004_realtime_sidebar_and_read_state.py` with `last_read_seq BIGINT NULL` (`CHECK (last_read_seq IS NULL OR last_read_seq >= 0)`) and `last_read_at TIMESTAMPTZ NULL` (`CHECK (last_read_at IS NULL OR last_read_seq IS NOT NULL)`). Derive unread count authoritatively in SQL as `COUNT(*) FROM messages WHERE conversation_id = c.id AND sender_id <> :user_id AND seq > COALESCE(cm.last_read_seq, 0)` and derive `first_unread_seq` in the same scan as `MIN(seq)` over the identical predicate. Add `POST /api/v1/conversations/{conversation_id}/read` (clamping `last_read_seq` to `<= conversation max seq` and updating monotonically via `GREATEST(COALESCE(last_read_seq, 0), :effective_seq)`). Note the explicit `005`/`008` extension seam comments (`cleared_at` / `joined_at` filters) without applying `m.created_at >= cm.joined_at` to `004` DMs so `003`'s historical `seed-messages` fixture remains accurate.

**Rationale**: Uses a single authoritative chronological read cursor (no split unread ranges), eliminates negative or self-authored unread counts structurally, prevents concurrent out-of-order tabs from regressing read progress, prevents malicious clients from silencing future messages via oversized `seq`, and provides `first_unread_seq` with zero extra queries. Directly satisfies `FR-012`, `FR-023`, `INV-6`, `A-005`, `A-008`, and Clarification 2026-12-26.

**Alternatives considered**:
- *Denormalized `unread_count` counter column on `conversation_members`*: Rejected — prone to drift under concurrent sends/reads and harder to reconcile when `005` clears or `008` join boundaries land.
- *Filtering DM unread counts by `m.created_at >= cm.joined_at` in `004`*: Rejected — inconsistent with `003`'s `list_messages_page` and would miscount seeded historical messages created before `opened_at`/`joined_at` in integration/E2E tests.
- *Split per-message read table*: Rejected — belongs to `010-presence-typing-and-receipts` group read receipts and would inflate DB rows unnecessarily in `004`.

---

## R-05: Viewer-Neutral Sidebar Preview & `"You: "` Prefix

**Decision**: Compute `last_message_preview` and `last_message_sender_id` from the latest visible message in each conversation (PostgreSQL `LATERAL` subquery ordered by `created_at DESC, seq DESC LIMIT 1`). Server collapses line breaks (`\r\n`, `\r`, `\n`) into single spaces and truncates at `200` Unicode code points (appending `"…"` if truncated), without baking `"You: "` into the database or broadcast payload. The frontend prepends `"You: "` strictly when `conversation.type === "dm"` and `last_message_sender_id === currentUser.id`, then applies CSS `truncate` for single-line visual fit. When `message_count == 0` (or cleared via future `005` seam), both fields are `null` and the row renders an empty preview.

**Rationale**: Keeping the stored/broadcast preview viewer-neutral lets one event payload schema serve both participants (each client computes `"You: "` locally from `sender_id === currentUser.id`), collapses multi-line bodies cleanly without losing internal spaces, preserves Unicode code-point parity, and prevents layout overflow down to `320px`. Satisfies `FR-009`, `FR-010`, `FR-011`, `INV-3`, `A-003`, and Clarification 2026-12-26.

**Alternatives considered**:
- *Storing pre-rendered preview text on `conversations`*: Rejected — complicates future `005` per-user DM clearing and `007` edit/delete preview updates.
- *Hard-truncating previews to 40 chars on the server*: Rejected — cuts off text prematurely on wide desktop sidebars; `200` code points bounds payload size while CSS `truncate` adapts cleanly to every viewport width.

---

## R-06: Unified Sidebar Keyset Pagination, Server-Side Filtering & Deterministic Tie-Breaking

**Decision**: Extend `GET /api/v1/conversations` backward-compatibly with optional `filter` (`all | dm | groups | unread`, default `all`), `limit` (default `50`, range `1..100`), and opaque base64url `cursor` encoding `(effective_activity_at_iso, id_uuid)`. Order strictly by `COALESCE(c.last_message_at, c.created_at) DESC, c.id ASC` backed by expression index `idx_conversations_effective_activity` (`COALESCE(last_message_at, created_at) DESC, id ASC`) and `idx_messages_conversation_seq_sender` (`conversation_id, seq DESC, sender_id`). Filter `groups` returns an empty page (`items: [], has_more: false, next_cursor: null`) in `004` without synthetic rows; filter `unread` filters strictly over the user's entire authorized conversation set (`unread_count > 0`), never just the currently loaded page. Return additive fields (`has_more`, `next_cursor` on list response; `title`, `effective_activity_at`, `last_message_preview`, `last_message_sender_id`, `unread_count`, `first_unread_seq`, `last_read_seq` on summary).

**Rationale**: Satisfies `FR-007`, `FR-013`–`FR-016`, `INV-3`, `INV-4`, `A-006`, `A-007`, and Clarifications 2026-12-26 (paginate on demand when >100 conversations; filter across full authorized set). Deterministic `(effective_activity_at DESC, id ASC)` tie-breaking prevents row flickering across reloads and live updates. Using separate TanStack Query keys (`["conversations", filter]`) with `useInfiniteQuery` keeps live WS cache updates straightforward and deterministic.

**Alternatives considered**:
- *Offset pagination (`OFFSET`/`LIMIT`)*: Rejected — duplicates or skips rows whenever incoming live messages reorder conversations during scrolling.
- *Client-side filtering of only the loaded 50-row page*: Rejected — explicitly forbidden by `INV-4` and `FR-014` because unread or older DMs beyond page 1 would vanish under `Unread`.

---

## R-07: Combined Sidebar Search Endpoint & Strict Deduplication

**Decision**: Add `GET /api/v1/search?q=<raw_query>` in `conversations/api/router.py` (keeping `GET /api/v1/users/search` untouched for `003` backend backward compatibility). Reuse `normalize_directory_query` from `accounts.domain.entities` (rejecting `\x00` with `422`, returning empty sections for `""`/`"   "`/`"@"` with zero DB scans, handling leading `"@"` as username-only, escaping `%`, `_`, `\` literally). Return `{ conversations: [...], users: [...] }` where:
- `conversations` (cap `20`, ordered `effective_activity_at DESC, id ASC`): visible conversations matching title (`partner.display_name` / `partner.username` for DMs; `@` matches `partner.username` only; future group name seam for `008`). Never matches `messages.body`.
- `users` (cap `20`, ordered `lower(display_name) ASC, username_normalized ASC, id ASC`): registered users excluding self (`u.id <> :viewer`) AND excluding any user with a visible DM for `:viewer` via SQL `NOT EXISTS` matching `opened_at IS NOT NULL OR last_message_at IS NOT NULL`.

Apply `SIDEBAR_SEARCH_USER_RULE = 30/60s` (`InMemoryRateLimiter`) keyed by `current_user.id`. On the frontend, replace `DirectorySearch` in `ShellSidebar` with `CombinedSidebarSearch` (`aria-label="Search conversations and users"`, `250ms` debounce, clear button, section headings `"Conversations"` and `"People"` omitting empty sections, empty state `"No conversations or people matched your search."`).

**Rationale**: Guarantees zero duplicate rows across sections while preserving `003` `INV-3` empty-DM visibility semantics (for the initiator, the partner appears in `"Conversations"` and is excluded from `"People"`; for the passive partner, the initiator remains in `"People"` until the first message is sent). Keeps `accounts` free of `conversations` imports. Satisfies `FR-017`–`FR-022`, `INV-5`, `A-002`, `A-007`, `A-010`, and `SC-005`.

**Alternatives considered**:
- *Client-side merging of `/api/v1/conversations` + `/api/v1/users/search`*: Rejected — fails when the user has >50 conversations (unloaded older conversations wouldn't be searched) and risks showing a deduplicated person twice or losing matches to the 20-user cap.
- *Adding `pg_trgm` or full-text search*: Rejected — violates zero-extension Neon Free Tier constraint and `003` `R-02`.

---

## R-08: Unread Badge Cap, `"99+"` Accessibility & Quick Filter Reset Lifecycle

**Decision**: Keep quick filter state (`"all" | "dm" | "groups" | "unread"`) in React state inside `AppShell` (never persisted to `localStorage`, `sessionStorage`, or URL query params). Because `AppShell` stays mounted across `/` ↔ `/conversations/:id` and mobile `←` Back and wraps `CombinedSidebarSearch`, the active filter persists seamlessly during search/clear, conversation switching, and mobile Back, while automatically resetting to `"all"` on full page reload or navigating to `/settings` and returning via `"Back to app"` (which remounts `AppShell`). Render unread count badge only when `unread_count > 0`: exact integer text for `1..99`, visual `"99+"` for `>= 100`, with accessible label `"<exact_count> unread message(s)"` so screen readers hear the true integer count while internal state keeps the exact number.

**Rationale**: Zero new browser storage keys, exact alignment with Clarification 2026-12-26 (filter reset on reload and `"Back to app"`, `"99+"` badge cap with exact assistive count), and preserves `002`/`003` `AppShell` persistent mounting semantics. Satisfies `FR-009`, `FR-014`, `FR-030`, `FR-031`, `INV-4`, `INV-6`, and `SC-003`–`SC-004`.

**Alternatives considered**:
- *Persisting filter in URL `?filter=` or `localStorage`*: Rejected — explicitly contradicts Clarification 2026-12-26 (must reset to **All** on full reload and `"Back to app"`).

---

## R-09: Unread Divider Pinning, Large-Unread Handling (`>50`) & Background-Tab Read Clearing

**Decision**: On opening a conversation (when `activeConversationId` changes to a non-null ID), capture a visit-scoped snapshot `{ firstUnreadSeq: summary.first_unread_seq, unreadCountAtOpen: summary.unread_count, highestSeenBottomSeq: null }`. Always open at the newest message at the bottom (`003` parity).
- Let `hasLoadedFirstUnread = visitFirstUnreadSeq !== null && loadedItems.length > 0 && loadedItems[0].seq <= visitFirstUnreadSeq` (or `!hasMore`).
- While `visitFirstUnreadSeq !== null && !hasLoadedFirstUnread`: keep the unread badge at its full count (`60`), do **not** show the divider, and do **not** call `POST .../read` (even when new messages arrive at the bottom — badge increments honestly to `61`).
- Once `hasLoadedFirstUnread === true`: render a single visible `"Unread messages"` divider (`role="separator"`, `aria-label="Unread messages"`) directly above the first loaded message with `senderId !== currentUserId && seq >= visitFirstUnreadSeq`, pinned for the duration of the visit until switching conversations, returning to the list, reloading, or sending the viewer's own message.
- Track `highestSeenBottomSeq` (initialized to the newest message's `seq` on open, and updated only when `isNearBottom === true` or when sending own message — never when scrolled up!).
- Call `POST /api/v1/conversations/{id}/read` with `{ last_read_seq: targetSeq }` (deduplicated/single-flight per highest target `seq`) when:
  1. Initial load has `hasLoadedFirstUnread === true` and `unreadCountAtOpen > 0` (clears unread immediately for `<= 50` unread visits, matching `A-008`).
  2. For `> 50` unread visits, the user scrolls upward and the element containing `firstUnreadMessage` enters the scroll viewport (via `IntersectionObserver` with scroll-rect fallback), passing `highestSeenBottomSeq` so messages that arrived *while scrolled up* stay honestly unread!
  3. A new incoming message arrives via WebSocket while `isNearBottom === true` and no earlier unread messages remain unloaded above (`!hasUnloadedUnreadAbove`), **regardless of `document.hidden`** (Clarification 2026-12-26).
  4. The user clicks `"Jump to latest"` or scrolls manually back to `<= 120px` from bottom when `!hasUnloadedUnreadAbove`, advancing to the newest loaded `seq`.
  5. The user sends their own message: dismiss any active `"Unread messages"` divider, move to bottom, and advance read cursor to `createdMessage.seq`.

**Rationale**: Handles every subtle race and edge case (`>50` unread, new message arriving while reading older history, hidden/backgrounded tab, multi-tab clear propagation, divider persistence during visit, own-message dismissal) with one clean state machine and zero extra backend endpoints. Satisfies `FR-023`–`FR-028`, `INV-6`, `A-005`, `A-008`, and `SC-006`.

**Alternatives considered**:
- *Opening directly scrolled to the first unread message*: Rejected — explicitly rejected by Clarification 2026-12-26 (always open at bottom matching `003`).
- *Clearing unread on initial open even when unread messages are above page 1*: Rejected — explicitly rejected by Clarification 2026-12-26 (must keep badge at `60` until scrolled up to load and view the first unread message).
- *Gating read-marking on `document.visibilityState === "visible"`*: Rejected — explicitly rejected by Clarification 2026-12-26.

---

## R-10: Near-Bottom Scroll Threshold, Gentle Auto-Scroll & `"Jump to latest"` Button

**Decision**: Reuse `003`'s `BOTTOM_STICK_THRESHOLD_PX = 120` in `MessageFeed.tsx`. Whenever `distanceFromBottom > 120`, render a floating, accessible `"Jump to latest"` button (`min-h-11`, `>= 44x44px`, `ArrowDown` icon + `"Jump to latest"` label) anchored at the bottom-right/center above the composer. When new messages arrive while scrolled up (`distanceFromBottom > 120`), do **not** alter `scrollTop`, increment a local `pendingNewCount` indicator (displayed visually as a compact count pill, e.g., `1`, `3`, `99+`, with `aria-label="Jump to latest, <count> new message(s)"`), and refrain from calling `POST .../read`. When new messages arrive while `distanceFromBottom <= 120`, scroll gently into view (`el.scrollTo({ top: el.scrollHeight, behavior: prefersReducedMotion ? "auto" : "smooth" })`). Clicking `"Jump to latest"` scrolls immediately to the newest message at the bottom (`behavior: "auto"`), hides the button, resets `pendingNewCount`, and advances read state when `!hasUnloadedUnreadAbove`.

**Rationale**: Reuses existing `003` scroll-anchor math (`heightDelta` compensation when prepending older messages), honors `prefers-reduced-motion` (WCAG 2.2 AA), and satisfies `FR-025`–`FR-027`, `INV-6`, `A-001`, `A-002`, and Clarification 2026-12-26.

**Alternatives considered**:
- *Hiding `"Jump to latest"` until a new message arrives while scrolled up*: Rejected — Clarification 2026-12-26 explicitly chose showing `"Jump to latest"` whenever scrolled upward past the near-bottom threshold, with an extra new-message indicator when incoming messages arrive.

---

## R-11: `Escape` Guard Override on `<input type="search">`

**Decision**: In `CombinedSidebarSearch.tsx`, attach an `onKeyDown` handler on the `<input type="search">` that checks `if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); }` unconditionally (whether the input is empty or non-empty). Keep `AppShell`'s existing `isTextInputTarget` guard unchanged so `Escape` inside the message composer or sidebar search never deselects the active conversation and never clears the search text.

**Rationale**: Chromium and WebKit natively clear `<input type="search">` values on `Escape` unless `preventDefault()` is called. Clarification 2026-12-26 explicitly mandates leaving **both** the sidebar search text and the active conversation unchanged when pressing `Escape` inside a non-empty sidebar search input. Satisfies `FR-030` and `INV-8` (`002` `INV-6`).

**Alternatives considered**:
- *Switching to `<input type="text">`*: Keeping `type="search"` preserves semantic ARIA role `"searchbox"` (expected by accessibility and existing `003` unit tests) while `preventDefault()` eliminates inconsistent browser-native clearing.

---

## R-12: Sidebar On-Demand Pagination UX & Rate-Limit Rules

**Decision**: Use an `IntersectionObserver` sentinel at the bottom of the sidebar conversation list (plus an accessible `"Load more conversations"` fallback button with `min-h-11` when `hasNextPage` is true) to fetch the next `50`-row keyset page seamlessly. Define user-keyed `InMemoryRateLimiter` rules in `backend/app/core/rate_limit.py`:
- `WS_TICKET_USER_RULE = RateLimitRule(max_attempts=30, window_seconds=60)` (`ws_ticket:user:{user_id}`)
- `SIDEBAR_SEARCH_USER_RULE = RateLimitRule(max_attempts=30, window_seconds=60)` (`sidebar_search:user:{user_id}`)
- `CONVERSATION_READ_USER_RULE = RateLimitRule(max_attempts=60, window_seconds=10)` (`conv_read:user:{user_id}`)

Surface `429` responses neutrally (`"Too many attempts. Please wait a moment and try again."`) without clearing search text, losing reading position, or leaking private data.

**Rationale**: Keeps Render Free Tier RAM and Neon bandwidth bounded even for users with >100 conversations, reuses `001`/`003` `InMemoryRateLimiter` and neutral `429` error envelope, and satisfies `FR-007`, `FR-032`, `INV-3`, `INV-8`, `A-007`, and `A-010`.

**Alternatives considered**:
- *Loading all conversations in one unbounded query*: Rejected — violates Clarification 2026-12-26 and wastes RAM/bandwidth on accounts with >100 threads.

---

## R-13: 24-Hour Sidebar Activity Formatting

**Decision**: Add `formatSidebarActivityTime(value: string | Date, now?: Date): string` in `frontend/src/features/messaging/date-format.ts`, reusing `getLocalDayKey`, `BUBBLE_TIME_FORMATTER` (`en-GB`, `hourCycle: "h23"`), and `DAY_SEPARATOR_FORMATTER` (`en-GB`, day numeric, month long, year numeric):
- Same local calendar day as `now` → `HH:MM` (e.g., `"14:05"`)
- Local yesterday → `"Yesterday"`
- Earlier date → `"21 December 2026"`

**Rationale**: Reuses the exact `003` native `Intl.DateTimeFormat` formatters with zero new dependencies and guarantees 100% consistent 24-hour local formatting between the feed and sidebar (`A-011`, Clarification 2026-12-26).

**Alternatives considered**:
- *Adding `date-fns` or `dayjs`*: Rejected — unapproved new dependency duplicating existing `date-format.ts`.

---

## R-14: Verification Strategy & Cross-Sprint Seam Testing

**Decision**: Follow existing CI quality gates unmodified (`ruff`, `ruff format --check`, `mypy --strict`, Alembic `upgrade -> downgrade -> upgrade`, `pytest` with real PostgreSQL, `ESLint`, `tsc --noEmit`, `Vitest` coverage thresholds, `Playwright E2E` Chromium). Verify:
- **End-to-end production behavior** (real DMs, live WS push, multi-tab sync, revocation, reconnect quiet refresh, unified sorting, pagination, quick filters, combined search deduplication, `"Unread messages"` divider, `>50` unread cursor, `"Jump to latest"`, `Escape` guard, `320px` overflow, rate limits) via `pytest` (with Starlette/httpx + real uvicorn/WS tests) and `Playwright E2E` (`realtime-sidebar-and-navigation.spec.ts`).
- **Cross-sprint seams** (`005` cleared-DM empty preview, `007` `message_edited`/`message_deleted`/quoted-preview events, `008`/`009` group rows/filter/search/`group_updated`/system-notice/read-only transitions) strictly via backend `pytest` schema/broker tests and frontend `Vitest` event-handler & component-props seam tests—with zero synthetic production groups and zero test-only publish endpoints.
- **Explicit backward-compatibility test deltas**: Update `backend/tests/integration/test_conversations.py` (line 100 strict `== {"items": []}` assertion) for additive `has_more`/`next_cursor` fields, and update `003` search label/empty-state selectors (`"Search users"` → `"Search conversations and users"`, `"No users found."` → `"No conversations or people matched your search."`) in affected frontend unit and E2E tests as documented in `contracts/ui-routes.md`.

**Rationale**: Proves every `US`, `FR`, `INV`, `SC`, and cross-sprint seam cleanly without weakening assertions, adding dependencies, or introducing production-risking test endpoints. Satisfies Constitution Principle VIII and `FR-033`.

**Alternatives considered**:
- *Adding a `POST /api/v1/__test__/publish-event` endpoint*: Rejected — unnecessary surface area when `pytest` + `Vitest` already exercise the exact broker/reducer/UI seam contracts deterministically.
