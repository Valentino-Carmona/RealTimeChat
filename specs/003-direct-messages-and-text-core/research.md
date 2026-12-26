# Research & Technical Decisions: Direct Messages and Text Core (`003-direct-messages-and-text-core`)

**Date**: 2026-12-26  
**Feature**: `003-direct-messages-and-text-core`  
**Branch**: `003-direct-messages-and-text-core`

All technical unknowns and deferred decisions from `spec.md` (`A-001`, `A-004`, `A-011`) and cross-cutting architectural boundaries are resolved below using strictly repository-verified technologies (zero new dependencies, zero external services).

---

### R-01: Modular Monolith Module Placement & Dependency Direction

Decision: Extend the existing backend modular monolith with `backend/app/modules/conversations/` and `backend/app/modules/messaging/`, while placing the open user directory search endpoint (`GET /api/v1/users/search`) inside `backend/app/modules/accounts/`. Enforce a strict acyclic dependency direction: `messaging -> conversations -> accounts`.
Rationale: Matches Constitution Principle V (domain modules `accounts`, `conversations`, `messaging` with zero circular dependencies). Directory search queries only the `users` table owned by `accounts` (`FR-001`–`FR-007`). DM creation, uniqueness, and participant checks belong to `conversations` (`FR-008`–`FR-013`, `INV-3`). Plain-text message validation, persistence, and pagination belong to `messaging` (`FR-014`–`FR-021`, `INV-4`), reusing participant authorization from `conversations` and `UserAccount` / `get_current_user` from `accounts`.
Alternatives considered: Placing directory search in `conversations` was rejected because it would force `conversations` to reach directly into `UserModel` SQL internals owned by `accounts`. Placing messages inside `conversations` was rejected because Constitution Principle V explicitly designates `messaging` as its own domain module and `007`/`010`/`012` will expand it substantially.

---

### R-02: Open Directory Search Semantics, Literal Escaping, Cap & Ordering (`A-001`)

Decision: Implement `GET /api/v1/users/search?q=<query>` using parameterized SQL `func.lower(col).like(pattern, escape="\\")` with explicit escaping of `\`, `%`, and `_` before wrapping in `%...%`. Strip outer whitespace; if `q` starts with a single `@`, strip that one `@` and match only `users.username_normalized`; otherwise match `users.username_normalized` OR `func.lower(users.display_name)`. Reject empty, whitespace-only, or lone-`@` queries by returning `{"items": []}` without querying all users. Always exclude `users.id == current_user.id`. Order deterministically by `func.lower(users.display_name) ASC, users.username_normalized ASC, users.id ASC`, capped at `MAX_DIRECTORY_RESULTS = 20`.
Rationale: Satisfies `FR-002`–`FR-007`, `INV-2`, `SC-001`, and resolves `A-001`. Literal `ESCAPE '\'` neutralizes SQL LIKE wildcards (`%`, `_`, `\`) and avoids regex metacharacter issues (`.`, `*`, `+`, `?`, `[`, `(`, `^`, `$`). Matching `func.lower(display_name)` preserves consistency with `username_normalized` while returning stored original casing of `username` and space-preserved `display_name` (`FR-030`). Capping at 20 with deterministic tie-breaking bounds Neon Free Tier bandwidth and query latency.
Alternatives considered: Adding PostgreSQL `pg_trgm` GIN indexes was rejected as premature for Sprint 2 free-tier scale and adds migration/extension operational overhead; a clean migration can add `pg_trgm` later if user volume warrants it. Returning an error (`422`) on empty or lone-`@` queries was rejected because `FR-004` expects the calm initial state/DM list without dumping users or showing scary errors while typing. Client-side filtering of a downloaded user list was rejected because it violates `INV-2` (never dump all users) and privacy/scalability bounds.

---

### R-03: Unique DM Storage, Canonical Ordering, No-Self-Chat & Pre-First-Message Visibility

Decision: Create `conversations` (`id`, `type='dm'`, `dm_user_low_id`, `dm_user_high_id`, `created_by_user_id`, `created_at`, `last_message_at`) and `conversation_members` (`conversation_id`, `user_id`, `joined_at`, `opened_at`) in Alembic migration `0003_direct_messages_and_messages.py` (`down_revision = "0002_hardening_idx_and_checks"`). Enforce `CHECK (dm_user_low_id < dm_user_high_id)` and `UNIQUE (dm_user_low_id, dm_user_high_id)` in PostgreSQL. Create/reopen DMs atomically with `INSERT ... ON CONFLICT (dm_user_low_id, dm_user_high_id) DO NOTHING`, followed by `SELECT` in the same transaction, then upsert both `conversation_members` rows (setting `opened_at = now_utc` for the caller via `COALESCE(opened_at, EXCLUDED.opened_at)` and `opened_at = NULL` for the partner on initial insert). List sidebar DMs using `WHERE cm.user_id = :me AND (cm.opened_at IS NOT NULL OR c.last_message_at IS NOT NULL)`.
Rationale: Satisfies `FR-008`–`FR-013`, `INV-3`, `SC-002`, and the 2026-12-26 clarification on pre-first-message sidebar visibility. PostgreSQL `CHECK (dm_user_low_id < dm_user_high_id)` makes self-chat physically impossible at the DB layer and canonicalizes unordered pairs `{A, B} == {B, A}`. Under concurrent DM creation by A and B simultaneously, PostgreSQL's `ON CONFLICT DO NOTHING` blocks cleanly until the winner commits so both callers receive the exact same conversation ID with zero 500s or duplicate rows. Tracking `opened_at` per member ensures user A sees the empty DM immediately (even across reloads) while user B does not see an empty thread until either B explicitly opens A via directory search or the first message sets `last_message_at`.
Alternatives considered: Storing a `has_messages` boolean without `opened_at` fails when user B explicitly opens the still-empty DM initiated by user A (`FR-013`). Catching `IntegrityError` after plain `INSERT` aborts the surrounding transaction in PostgreSQL unless wrapped in a `SAVEPOINT`, making `ON CONFLICT DO NOTHING` cleaner and more idiomatic. Creating speculative `008` group columns (`name`, `description`, `role`, `left_at`) now was rejected to keep the schema minimal and strictly scoped to `003`.

---

### R-04: Message Table, Monotonic Tie-Breaker & Keyset Pagination (`A-004`)

Decision: Store messages in `messages` (`id UUID PK`, `seq BIGINT GENERATED ALWAYS AS IDENTITY UNIQUE`, `conversation_id FK`, `sender_id FK`, `body TEXT`, `created_at TIMESTAMPTZ`) with composite index `idx_messages_conversation_created_seq (conversation_id, created_at DESC, seq DESC)`. Implement newest-page-first keyset pagination on `GET /api/v1/conversations/{conversation_id}/messages?limit=<1..100>&before=<opaque_cursor>` with default `MESSAGE_PAGE_SIZE = 50`. Encode `next_cursor` as URL-safe base64 JSON `{"created_at": "<iso_utc>", "seq": <int>}` representing the oldest message in the returned page. Return `items` sorted chronologically ascending (`created_at ASC, seq ASC`) so the client renders top-to-bottom directly without reversing. Update `conversations.last_message_at = GREATEST(COALESCE(last_message_at, :now), :now)` inside the same transaction as every message insert.
Rationale: Satisfies `FR-018`, `FR-021`, `INV-5`, `INV-7`, `SC-007`, and resolves `A-004`. `seq` provides an authoritative, total, strictly deterministic tie-breaker whenever two messages share the exact same UTC timestamp. Keyset pagination avoids `OFFSET` drift when new messages arrive while paging upward and stays O(log n + page_size) on Neon Free Tier. A page size of 50 fills desktop and mobile viewports comfortably with scroll headroom while keeping JSON payloads small.
Alternatives considered: `OFFSET`/`LIMIT` pagination was rejected because inserting a new message shifts page boundaries and causes duplicate or skipped messages while loading older history. Relying solely on `UUID` tie-breaking was rejected because UUIDv4 has no chronological order. Returning all messages at once was rejected by the 2026-12-26 clarification and violates Render/Neon free-tier resource efficiency.

---

### R-05: Neutral Authorization & Self-Chat Error Semantics

Decision: Map non-existent `recipient_id` on `POST /api/v1/conversations/dm`, non-existent `conversation_id`, malformed UUID path segments, and non-participant access attempts on `GET /api/v1/conversations/{id}`, `GET .../messages`, and `POST .../messages` identically to HTTP `404 Not Found` with `code: "conversation_unavailable"` and `message: "That conversation is not available."`. Map self-chat attempts (`recipient_id == current_user.id`) on `POST /api/v1/conversations/dm` to HTTP `400 Bad Request` with `code: "self_chat_not_allowed"` and `message: "You cannot start a direct message with yourself."`. Return `404` on direct link `/conversations/:conversationId` when the authenticated user is not a participant, triggering `002`'s existing redirect to `/` with the dismissible `"That conversation is not available."` notice.
Rationale: Satisfies `FR-011`, `FR-012`, `INV-1`, `INV-3`, and preserves `002`'s exact neutral notice copy (`"That conversation is not available."`) and zero-existence-leakage invariant (`002` `INV-3`). Distinguishing `400 self_chat_not_allowed` leaks zero external information because the caller already knows their own user ID.
Alternatives considered: Returning `403 Forbidden` for non-participants was rejected because it reveals that a conversation UUID exists (violating `INV-1` zero existence leakage). Returning FastAPI's default `422` for malformed UUID path parameters on conversation endpoints was rejected because it distinguishes invalid UUID syntax from non-existent valid UUIDs and complicates uniform frontend handling; parsing `conversation_id: str` explicitly in the router with `UUID(...)` catches malformed strings and returns `404 conversation_unavailable`.

---

### R-06: Plain-Text Normalization, Unicode Code-Point Limit & Warning Threshold (`A-004`)

Decision: Enforce `body = raw.strip()` (Python) / `raw.trim()` (TypeScript) on send, preserving internal spaces and internal newlines verbatim. Count length strictly in Unicode code points (`len(s)` in Python, `Array.from(s).length` in TypeScript — never UTF-16 `s.length` and never HTML `maxlength`). Require `1 <= code_point_count(body) <= 2000`. In the composer, do not block typing mid-IME composition (`compositionstart`/`compositionend`); enforce the 2,000-code-point hard cap on finalized input and cap/truncate oversized plain-text pastes cleanly to `2000 - remaining_space` code points while displaying `"Maximum 2,000 characters reached."`. Show the compact live character counter starting at `1,800` code points (`1,800 / 2,000`), switching to stronger warning emphasis at `1,950` code points and limit-reached styling at `2,000`, with polite `aria-live="polite"` announcements only at milestone transitions (`1,800`, `1,950`, `2,000`, or paste truncation).
Rationale: Satisfies `FR-014`–`FR-016`, `INV-4`, `SC-003`, `A-003`, and resolves `A-004`. Matches `001-accounts-and-sessions` code-point counting parity (important for multi-byte emojis such as `😀` or ZWJ sequences). Truncating oversized pastes matches the 2026-12-26 clarification. Hiding the counter below `1,800` keeps the pure WhatsApp composer visually calm for everyday messages while announcing thresholds cleanly for screen-reader users without chattering on every keystroke.
Alternatives considered: Using native `<textarea maxLength={2000}>` was rejected because browsers enforce `maxLength` in UTF-16 code units, incorrectly rejecting valid 2,000-code-point emoji messages. Rejecting the entire oversized plain-text paste was rejected by the 2026-12-26 clarification (which specifies truncating at 2,000 code points with a warning).

---

### R-07: Safe Plain-Text Linkification & Zero Rich Previews

Decision: Implement a pure zero-dependency React JSX tokenizer (`frontend/src/features/messaging/linkify.tsx`) that scans plain text for `https?://[^\s<>"']+` (case-insensitive scheme), trims unmatched trailing sentence punctuation (`.,!?;:'"` and unmatched closing `)`, `]`, `}` while preserving balanced parentheses inside URLs), validates via `new URL(candidate)` strictly allowing `protocol === "http:" || protocol === "https:"`, and renders `<a href={url} target="_blank" rel="noopener noreferrer">` with plain-text link label. Render all other text (including `*bold*`, `# heading`, `www.example.com`, bare domains, `javascript:`, `data:`, `vbscript:`) as raw React text nodes. Never use `dangerouslySetInnerHTML`, never fetch remote metadata, and never render images, embeds, cards, or thumbnails.
Rationale: Satisfies `FR-019`, `FR-020`, `FR-029`, `INV-4`, `INV-6`, `SC-004`, and the 2026-12-26 clarification (protocol-prefixed `http://`/`https://` only). Pure JSX tokenization eliminates XSS risk completely with zero new dependencies and guarantees literal rendering of formatting syntax.
Alternatives considered: Installing `linkify-it`, `autolinker`, or a Markdown renderer was rejected because Markdown parses formatting syntax (violating `FR-019`) and external libraries add unapproved dependencies. Auto-linking bare `www.` strings was rejected by the 2026-12-26 clarification.

---

### R-08: Disallowed Media Rejection (Paste, Drag & Drop)

Decision: Reject all non-text media atomically on the client without any upload endpoint existing on the backend. On composer `paste`: inspect `clipboardData.files` and `clipboardData.items` (`item.kind === "file"`); if any file or non-text media item is present, call `event.preventDefault()` unconditionally without altering the existing draft (even for mixed text+image clipboard payloads) and display the polite notice `"Only text messages are supported."`. On the entire conversation panel (covering composer, feed, and empty prompt): handle `dragenter`, `dragover`, and `drop` whenever `dataTransfer.types` includes `"Files"` (or `dataTransfer.files.length > 0` / any item with `kind === "file"`), calling `event.preventDefault()` on `dragover` and `drop` to stop browser navigation away from the app, rejecting single or multiple files together with the same polite `"Only text messages are supported."` notice.
Rationale: Satisfies `FR-027`, `INV-6`, `SC-006`, and the 2026-12-26 clarification on atomic mixed-paste rejection. Also keeping zero file-upload / multipart endpoints in FastAPI guarantees server-side text-only enforcement (`Constitution Principle I`).
Alternatives considered: Allowing mixed text+image pastes to insert the text portion was rejected by the 2026-12-26 clarification. Attaching drop handlers only on the `<textarea>` was rejected because dropping a file onto the message feed causes the browser to navigate away and open the file (`AC-5.1`).

---

### R-09: Rate Limiting Thresholds & Reuse (`INV-9`, `A-011`)

Decision: Reuse `app.core.rate_limit.InMemoryRateLimiter` with two new `RateLimitRule` constants:
- `DIRECTORY_SEARCH_USER_RULE = RateLimitRule(max_attempts=30, window_seconds=60)` keyed by `f"dir_search:user:{user_id}"`
- `MESSAGE_SEND_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=10)` keyed by `f"msg_send:user:{user_id}"`
On limit exceeded, raise `RateLimitedError(decision.retry_after_seconds)` returning `001`'s exact `429` JSON envelope (`code: "rate_limited"`, `message: "Too many attempts. Please wait a moment and try again."`, `Retry-After` header). On the frontend, directory search shows the neutral retry-later notice inline in the directory results region; message send preserves the user's unsent draft intact and displays the neutral retry-later notice without inserting the message into the feed.
Rationale: Satisfies `FR-032`, `INV-9`, `SC-009`, and resolves `A-011`. Reuses `001`'s existing `RateLimiter` port and `DELETE /api/v1/__test__/rate-limits` E2E reset seam with zero Redis cost. Debouncing frontend directory search at `250ms` keeps typical typing well below 30 requests/minute while reliably throttling scripted scraping bursts. Twenty messages per 10 seconds accommodates fast human messaging while stopping flood bursts.
Alternatives considered: IP-keyed rate limiting for authenticated endpoints was rejected because multiple legitimate users behind shared NAT/university/office Wi-Fi would throttle each other; keying by authenticated `user_id` isolates bursts fairly. Adding external Redis-backed rate limiting violates Render Free Tier constraints (`Constitution Principle IV`).

---

### R-10: Timezone, Day Separators & 24-Hour Time Inspection (`A-002`)

Decision: Keep all server storage, SQL comparisons, and API serialization strictly in UTC (`TIMESTAMPTZ`, ISO-8601 `Z` suffix). On the frontend (`frontend/src/features/messaging/date-format.ts`), convert each UTC timestamp to the viewer's local calendar day and format using native `Intl.DateTimeFormat("en-GB", { ..., hourCycle: "h23" })`:
- Day separator: compare local `(year, month, day)` tuples against viewer's `now` → `"Today"`, `"Yesterday"`, or `"21 December 2026"` (`day: "numeric", month: "long", year: "numeric"`).
- Bubble send time: `"14:05"` (`hour: "2-digit", minute: "2-digit", hourCycle: "h23"`).
- Full inspectable date/time: `"21 December 2026, 14:05"`.
Use `hourCycle: "h23"` explicitly so midnight renders as `00:00` (never `24:00`). Reveal full date/time via hover/focus tooltip (`aria-describedby` / non-blocking floating popover) on desktop and clicking/tapping or activating (`Enter`/`Space`) the bubble's time button (compact `Message details` trigger) on touch and keyboard devices, closing on `Escape` (stopping propagation so `002`'s active-conversation `Escape` handler does not deselect the DM!) or outside click.
Rationale: Satisfies `FR-023`, `FR-024`, `INV-5`, `SC-005`, `A-002`, and the 2026-12-26 clarification. Zero date library dependencies (no `date-fns`/`dayjs`). Stopping `Escape` propagation when closing an open timestamp detail popover preserves smooth keyboard UX.
Alternatives considered: Relying on `hour12: false` alone was rejected because Chromium/ICU can format midnight as `"24:00"` under certain locales unless `hourCycle: "h23"` is set explicitly. Adding `date-fns` or `dayjs` was rejected as an unnecessary dependency.

---

### R-11: Session-Only Per-Conversation Drafts, Pagination Scroll Stability & Sidebar Continuity

Decision: Store unsent message drafts in a dedicated in-memory Zustand store (`frontend/src/features/messaging/draft-store.ts`: `Record<string, string>`, cleared per conversation on send and cleared globally via `clearAllDrafts()` on sign-out / `AuthBootstrap` `onSignedOut` callback). On page reload, React memory resets automatically. When opening a DM with messages, scroll to the newest bottom message once the initial page renders. When loading older pages (`"Load older messages"` button or scrolling near `scrollTop <= 40px`), capture `prevScrollHeight` and `prevScrollTop` right before prepending items and restore `scrollTop = newScrollHeight - prevScrollHeight + prevScrollTop` in `useLayoutEffect` so the reading position stays anchored visually.
In `003`, fetch the user's real DM list via TanStack Query (`GET /api/v1/conversations`) inside the authenticated route branch and pass it into `002`'s `<ConversationDataProvider value={...}>` (passing through untouched when a parent `ConversationDataProvider` is already mounted so `002`'s `renderAppRouter()` unit tests remain intact). Consistent with `002`'s `contracts/conversation-data-seam.md` §3, retire `VITE_ENABLE_SHELL_TEST_SEAM` cleanly in `003`: remove the temporary `window.__RTC_SHELL_TEST_CONVERSATIONS__` / `rtc:test-conversations-change` bridge from `frontend/src/features/shell/conversation-data.tsx` and `frontend/.env.example`, remove the seam build env var and `dist/` grep step from `.github/workflows/ci.yml`, and migrate `002`'s E2E journeys `V-02`–`V-07` to real PostgreSQL-backed DMs. Extend `ConversationSummary` backward-compatibly with optional `partnerUsername?: string` and `type?: "dm" | "group"` fields so `ShellSidebar` renders `@username` neatly on real DM rows while existing `002` unit tests passing `{ id, title }` continue compiling and passing unchanged. When selecting a user from directory search, clear the search input immediately back to the DM list and navigate to `/conversations/{id}` (`state: { fromList: true }` when opening from unselected state, preserving `fromList` via `replace: true` when switching conversations on desktop per `002`'s zero-stack history contract).
Rationale: Satisfies `FR-008`, `FR-009`, `FR-013`, `FR-014`, `FR-021`, `FR-030`, `FR-031`, `INV-7`, `INV-8`, and the 2026-12-26 clarifications (session-only drafts, auto-clear search on selection, newest-page-first pagination with stable scroll). Retiring `VITE_ENABLE_SHELL_TEST_SEAM` eliminates temporary test-seam debt and removes coupling between `router.tsx` and `window` events. Zero new storage keys (`localStorage` stays strictly `rtc_refresh_token`).
Alternatives considered: Persisting drafts in `localStorage` was rejected by the 2026-12-26 clarification (drafts must clear on page reload and sign-out) and risks leaking message text in shared browsers. Replacing `002`'s `ConversationDataProvider` was rejected because `002` specifically designed it as the clean `003` swap-in seam. Retaining `VITE_ENABLE_SHELL_TEST_SEAM` alongside real PostgreSQL DMs was rejected (Phase 5 audit `I2`, Option B) because it adds unnecessary seam-bridging complexity in `router.tsx` and prolongs dead test scaffolding after real DMs exist.

---

### R-12: Direct-Link DM Resolution & Sidebar Sync (`002` Continuity)

Decision: On `/conversations/:conversationId`, resolve `conversationId` first against the loaded `GET /api/v1/conversations` list. If absent while the list is still loading, wait cleanly (`"Loading conversation..."` status) before evaluating unavailability. If absent after the list loads, issue a single `GET /api/v1/conversations/{conversationId}` lookup:
- If `200 OK` (for example, user B followed a direct link to a 0-message DM that user A created before sending the first message, or a freshly created DM): render the DM normally (and note that `GET /api/v1/conversations/{id}` stays read-only and does not mutate `opened_at` unless user B explicitly opens via directory or sends a message, keeping `INV-3` predictable!).
- If `404 conversation_unavailable` (non-existent, malformed, or non-participant): redirect to `/` with `replace: true` and `state: { unavailableConversation: true }`, reusing `002`'s dismissible `"That conversation is not available."` alert unchanged.
Rationale: Prevents false `"That conversation is not available."` redirects during initial async load of real PostgreSQL conversations and supports user B opening a valid direct link to a shared 0-message DM while still guaranteeing zero existence leakage (`FR-012`, `INV-1`, `INV-3`).
Alternatives considered: Redirecting immediately when `conversations` array is empty during initial fetch would break reloads and deep links to every DM.

---

### R-13: Reusable Group Anatomy Integration Seam (`FR-026`) & Logging/Security Hygiene

Decision: Design `<MessageFeed>` (`frontend/src/features/messaging/components/MessageFeed.tsx`) as a pure, props-driven presentation component accepting `conversationType: "dm" | "group"`, `currentUserId: string`, and `items: readonly FeedItem[]` (discriminated union of `user_message` and `system_notice`). Show `senderDisplayName` above bubble text strictly when `conversationType === "group" && item.kind === "user_message" && item.senderId !== currentUserId`. Render `system_notice` centered and visually distinct. Verify group sender-label and centered system-notice variants through comprehensive Vitest component tests (and zero synthetic group routes/data exposed to real production users). On the backend, extend `_NO_STORE_PREFIXES` in `app/main.py` with `"/api/v1/users/search"` and `"/api/v1/conversations"`, and add `"message_body"` to `_SENSITIVE_KEY_PARTS` in `app/core/logging.py` while guaranteeing messaging handlers never log message `body` content.
Rationale: Satisfies `FR-022`, `FR-025`, `FR-026`, `INV-5`, `INV-6`, `Constitution Technical Stack` (no private message bodies in logs), and `002` `INV-5` (zero synthetic data in production).
Alternatives considered: Adding a synthetic group fixture endpoint or hidden production route was rejected because it risks exposing fake groups to users and violates `FR-026` and `Constitution Principle I`.

---

### R-14: Security & Styling Tokens for Pure WhatsApp Bubbles (WCAG 2.2 AA)

Decision: Add semantic CSS tokens to `frontend/src/index.css` (light and dark modes, matching `001`/`002` emerald palette) for own bubbles (`--bubble-own`, `--bubble-own-foreground`, `--bubble-own-meta`), partner bubbles (`--bubble-other`, `--bubble-other-foreground`, `--bubble-other-meta`), system notices (`--notice-surface`, `--notice-foreground`), and day separator pills (`--separator-surface`, `--separator-foreground`), verifying `>= 4.5:1` foreground/background contrast for all text including timestamps and clickable links. Keep primary interactive controls (`Send`, `← Back`, directory result rows, composer timestamp detail trigger) at `>= 44x44px` touch targets. Update `EmptyStatePanel.tsx` copy to remove `"or create a new group"` until `008` (`A-006`, `FR-028`) and document the exact affected assertions in `002`'s `responsive-app-shell.spec.ts` and `app-shell.test.tsx`.
Rationale: Satisfies `FR-028`, `FR-031`, `INV-8`, `SC-008`, `A-006`, and Constitution Principle II (pure WhatsApp anatomy + WCAG 2.2 AA, zero `.agents/skills/shadcn/SKILL.md` static-site rules).
Alternatives considered: Hardcoding raw Tailwind hex colors inside components would drift from `001`/`002`'s centralized token system and risk dark-mode contrast failures.
