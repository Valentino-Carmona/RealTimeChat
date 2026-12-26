# Contract: UI Routes, Interactions & Accessibility (`003-direct-messages-and-text-core`)

**Date**: 2026-12-26  
**Scope**: Additive delta over `specs/002-responsive-app-shell/contracts/ui-routes.md`. Zero new routes; zero modifications to `/login`, `/register`, `/forgot-password`, `/reset-password`, or `/settings`.

---

## 1. Route Matrix & Data Resolution Delta

| Route | Auth Guard | Behavior Change in `003` |
| --- | --- | --- |
| `/` | `AuthGuard` | Mounts `AppShell` inside `<ConversationDataProvider value={realDms}>` fed by TanStack Query `GET /api/v1/conversations`. Sidebar shows open directory search bar above real DM list (or `"No conversations yet"` when user has 0 visible DMs and no active query). |
| `/conversations` | `AuthGuard` | Unchanged (`Navigate` to `/` with `replace`). |
| `/conversations/:conversationId` | `AuthGuard` | If `conversationId` is in the loaded DM list, opens immediately. While the list is loading, displays calm `"Loading conversation..."` status (never premature redirect). If absent after list loads, executes `GET /api/v1/conversations/:conversationId`: on `200 OK` opens the DM (supporting direct links to shared 0-message DMs); on `404` redirects to `/` with `replace` and `state: { unavailableConversation: true }` displaying `"That conversation is not available."`. |
| `/conversations/*` | `AuthGuard` | Unchanged (redirects to `/` with dismissible `"That conversation is not available."` notice). |
| `/settings` | `AuthGuard` | Unchanged. Updating `display_name` invalidates `["conversations"]` and `["directorySearch"]` queries (or updates automatically on refetch) so updated names render everywhere. |

---

## 2. Sidebar & Open User Directory (`US-10`, `FR-002`–`FR-007`, `FR-013`)

- **Directory search bar**:
  - Rendered at the top of `ShellSidebar` above the DM list (always visible on desktop and on mobile list view).
  - Native `<input type="search">` with `maxLength={100}` (matching backend `q` max length `100`), accessible label (`aria-label="Search users"`), and visible placeholder `"Search users by name or @username"`.
  - Debounced query dispatch (`250ms`) to `GET /api/v1/users/search?q=<raw>`.
  - When trimmed input is empty `""`, whitespace-only, or lone `"@"`: do **not** call search with wildcard dump; show the user's real existing DM list (or calm `"No conversations yet"` empty state when 0 DMs exist).
  - When searching with `>= 1` non-whitespace searchable character (after stripping optional leading `@`):
    - Loading state: subtle `"Searching..."` status (`role="status"`).
    - Results state: selectable rows showing authoritative `display_name` (`truncate whitespace-pre` preserving internal spaces) and `@username` (original casing preserved). Touch target `>= 44px` height. Zero friend-request/approval buttons.
    - Empty state: `"No users found."` (`role="status"`).
    - Rate-limited (`429`) state: `"Too many attempts. Please wait a moment and try again."` (`role="alert"`).
    - Error state: neutral retry notice.
  - **Selecting a directory result**:
    - Calls `POST /api/v1/conversations/dm` with `{ recipient_id }`.
    - On success (`200` or `201`), clears the search bar back to `""`, updates/invalidates the `["conversations"]` query cache so the newly opened DM is immediately present in the user's sidebar (highlighted on desktop via `aria-current="page"`), and navigates to `/conversations/{conversation.id}` preserving `002`'s zero-stack history rules (`fromList: true` when opened from unselected state; `replace: true` preserving `fromList` when switching DMs on desktop).
    - On `404 conversation_unavailable` or `400 self_chat_not_allowed`: shows the neutral dismissible alert without creating a chat or navigating to a broken route.
- **DM list rows**:
  - Show partner's `display_name` (`truncate whitespace-pre`) and `@username` (`truncate`), both preserving `001` identity semantics.
  - `003` explicitly excludes quick filters (`All`, `Direct messages`, `Groups`, `Unread`), live activity reordering, message previews, timestamps, and unread badges (deferred to `004-realtime-sidebar-and-navigation`).

---

## 3. Exact Copy & Intentional Deltas from `002`

| Surface | Exact English Copy | Notes |
| --- | --- | --- |
| Empty state (`desktop-zero` right panel) | Heading: `"Start a conversation"` · Body: `"To start chatting, search for a person by name or @username in the sidebar."` | Removes `"or create a new group"` per `003` `A-006` and `FR-028` (re-added in `008`) |
| Empty state (`mobile-zero`) | Heading: `"No conversations yet"` · Body: `"Search for a person above to start a direct message."` | Preserves `"No conversations yet"` heading asserted by `001` E2E tests |
| Empty state (`desktop-unselected`) | Heading: `"Select a conversation"` · Body: `"Select a conversation from the list, or search for a person by name or @username."` | Removes `"or create a new group"` per `003` `A-006` and `FR-028` |
| Empty state (`desktop-zero` sidebar) | Heading: `"No conversations yet"` | Preserved verbatim (`001` `accounts-and-sessions.spec.ts`, `accessibility.spec.ts`) |
| Brand-new DM empty prompt | `"No messages yet. Say hello to start the conversation."` | Calm first-message prompt (`AC-2.1`, `FR-008`) |
| Directory empty result | `"No users found."` | `AC-1.3`, `FR-007` |
| Unavailable conversation notice | `"That conversation is not available."` | Preserved verbatim from `002` (`FR-012`) |
| Disallowed media notice | `"Only text messages are supported."` | Polite notice on paste/drag/drop rejection (`AC-5.1`, `FR-027`) |
| Character limit warning (`2,000`) | `"Maximum 2,000 characters reached."` | Shown at 2,000 code points or on truncated oversized paste (`AC-3.3`, `FR-015`) |
| Rate-limit notice | `"Too many attempts. Please wait a moment and try again."` | Matches `001` exact neutral `429` copy (`FR-032`) |
| Transient send error | `"Your message could not be sent. Please try again."` | Draft preserved intact (`FR-018`) |
| Load older messages button | `"Load older messages"` | Optional explicit trigger alongside top-scroll (`FR-021`) |
| Send button | `"Send"` | Visible button, `>= 44x44px` (`AC-3.5`, `FR-017`, `A-009`) |
| Mobile Back button | `aria-label="Back"` | Preserved verbatim from `002` (`>= 44x44px`) |

---

## 4. Conversation Header, Feed Anatomy & Composer (`US-28`, `US-29`, `US-30`)

### Header

- Displays mobile `←` Back button (on `< 768px`, `>= 44x44px`), partner `display_name` (`<h1>`, `tabIndex={-1}`, `truncate whitespace-pre`), and immutable `@username` subtitle (`truncate`).
- Zero call buttons, search buttons, pin buttons, disappearing toggles, attachment buttons, or menu clutter (`FR-028`).

### Message Feed

- Strictly chronological oldest-at-top, newest-at-bottom.
- Horizontal centered **Day Separators** (`"Today"`, `"Yesterday"`, or `"21 December 2026"` in viewer local calendar day derived from UTC `created_at`).
- **Own messages**: aligned right, semantic emerald bubble surface (`--bubble-own`), sender display name **omitted**.
- **Partner messages (in DMs)**: aligned left, neutral bubble surface (`--bubble-other`), sender display name **omitted**.
- **Other messages (in reusable group seam)**: aligned left, sender `display_name` shown explicitly above message text.
- **System notices (in reusable group seam)**: centered pill/banner (`--notice-surface`), visually distinct from message bubbles.
- **Message body rendering**:
  - `whitespace-pre-wrap break-words` preserving internal spaces and line breaks.
  - Pure JSX text nodes (formatting symbols `*hello*`, `# title`, `_it_`, `` `code` ``, `~x~` stay strictly literal).
  - Explicit `http://`/`https://` URLs rendered as clickable `<a href={url} target="_blank" rel="noopener noreferrer">` plain-text links (unmatched trailing punctuation outside link; balanced parens preserved; bare `www.` and unsafe schemes stay inert text; zero previews/thumbnails/embeds).
- **Timestamp & Full Date/Time Inspection**:
  - Every bubble shows exact 24-hour send time (`HH:MM`, `hourCycle: "h23"`, viewer local timezone).
  - Hovering or focusing the time button shows a non-blocking tooltip with full 24-hour date/time (e.g., `"21 December 2026, 14:05"`).
  - Tapping/clicking or pressing `Enter`/`Space` on the time button (`aria-label="Message details, sent 21 December 2026, 14:05"` or toggleable detail popover) keeps the full date/time visible for touch and keyboard users; pressing `Escape` closes the popover **and stops propagation** so the active conversation stays open.
- **Incremental pagination**:
  - Opens scrolled to the bottom (newest message) after initial page loads.
  - Shows `"Load older messages"` button above the oldest loaded message when `has_more === true`, and triggers loading automatically when scrolling within `40px` of the top.
  - Preserves exact reading position via `useLayoutEffect` scroll-height delta compensation when older items prepend.

### Message Composer & Media Rejection

- Auto-growing plain `<textarea>` (no `maxLength` attribute so Unicode code points are counted accurately) with `aria-label="Message"` and placeholder `"Type a message..."`, paired with a clearly visible `Send` button (`>= 44x44px`, disabled when trimmed length is `0` or sending is in flight).
- Unsent draft is read/written from `useDraftStore` (in-memory Zustand keyed by `conversationId`; preserved across switches and mobile Back; cleared on send, page reload, and sign-out).
- **Keyboard handling**:
  - `Enter` (without `Shift`, not IME composing): prevents newline, sends if trimmed length is `1..2000`, clears draft on success.
  - `Shift+Enter`: inserts newline without sending.
  - `Escape`: does NOT deselect active conversation (handled by `002`'s `isTextInputTarget` guard).
- **Character limit feedback (`INV-4`, `A-004`)**:
  - Below `1,800` code points: no distracting counter.
  - `1,800..1,949`: shows subtle counter (`"1,800 / 2,000"`).
  - `1,950..1,999`: warning contrast emphasis (`"1,950 / 2,000"`).
  - `2,000` (or after oversized plain-text paste truncation): `"2,000 / 2,000"` + `"Maximum 2,000 characters reached."` (`aria-live="polite"`).
  - IME composition (`isComposing`) is respected cleanly; finalized input enforces the 2,000 code-point cap.
- **Disallowed media rejection (`FR-027`, `INV-6`)**:
  - Composer `paste`: if `clipboardData.files.length > 0` or any item has `kind === "file"`, `preventDefault()`, leave draft **completely unchanged** (atomic rejection for mixed text+media pastes), show dismissible polite alert `"Only text messages are supported."` (`role="status"`).
  - Whole conversation panel `dragenter`/`dragover`/`drop`: if `dataTransfer.types` includes `"Files"` or any file item exists, `preventDefault()` (preventing browser navigation away) and show `"Only text messages are supported."` once per drop even for multiple files.
- **Prohibited controls absent (`FR-028`, `INV-6`)**:
  - Zero attachment buttons, voice record buttons, sticker/GIF pickers, call buttons, emoji reaction buttons, pinned message tools, disappearing toggles, reply/thread buttons, rich-text toolbars, disabled filter chips, or dead `"New group"` buttons.

---

## 5. Intentional Existing Test Deltas & Seam Retirement (`002` Continuity)

`002-responsive-app-shell`'s `frontend/tests/e2e/responsive-app-shell.spec.ts` and `frontend/tests/unit/app-shell.test.tsx` asserted Sprint 1 constraints that `003` intentionally evolves:
1. `responsive-app-shell.spec.ts` line `106` asserted `input, textarea, select` count `0` → update in `003` to allow the directory search `<input type="search">` and active-DM composer `<textarea>`, while continuing to forbid prohibited controls (`file` inputs, attachment/call/voice/reaction/filter/new-group buttons).
2. `responsive-app-shell.spec.ts` lines `293` and `308` asserted `"create a new group"` inside empty-state copy → update in `003` to match `A-006` directory-only guidance copy. Line `290` (`aside.locator("p", { hasText: /search the directory/i }).toHaveCount(0)`) remains unchanged and valid.
3. `frontend/tests/unit/app-shell.test.tsx` lines `309` and `1179` asserted `queryByRole("searchbox").not.toBeInTheDocument()` → update in `003` to permit the active `DirectorySearch` input while still asserting zero prohibited controls.
4. Consistent with `002`'s `contracts/conversation-data-seam.md` §3, `003` retires `VITE_ENABLE_SHELL_TEST_SEAM` (`window.__RTC_SHELL_TEST_CONVERSATIONS__` / `rtc:test-conversations-change`) from `conversation-data.tsx`, `frontend/.env.example`, and `.github/workflows/ci.yml`, updates `frontend/tests/unit/conversation-data.test.tsx`, and migrates `responsive-app-shell.spec.ts` `V-02`–`V-07` to real PostgreSQL-backed DMs.
5. All `001` tests (`accounts-and-sessions.spec.ts`, `accessibility.spec.ts`) asserting `"No conversations yet"` remain completely unaffected and green.

---

## 6. WCAG 2.2 AA Verification Requirements (`FR-031`, `INV-8`)

- Contrast ratio `>= 4.5:1` for all text, timestamps, day separators, links, notices, and placeholders in both light and dark modes.
- Touch targets `>= 44x44px` (`min-h-11 min-w-11`) for `Send`, mobile `← Back`, directory result buttons, DM list buttons, dismiss notice buttons, and `"Load older messages"`.
- Visible `:focus-visible` outlines on every interactive control including clickable links and timestamp detail buttons.
- Zero horizontal overflow (`scrollWidth <= clientWidth`) down to `320px` width even with 50-character unspaced display names, emojis, long URLs (`overflow-wrap: anywhere` / `break-words`), and multi-line messages.
- Full keyboard navigation: search input → arrow/Tab into directory result → `Enter` opens DM → mobile focus moves to conversation `<h1>` → Tab into composer → `Enter` sends → `← Back` restores focus to sidebar list/item.
- Single `<main>` landmark and single visible `<h1>` per active view state (preserving `002` landmark matrix).
