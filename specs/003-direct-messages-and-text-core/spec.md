# Feature Specification: Direct Messages and Text Core

**Feature Branch**: `003-direct-messages-and-text-core`  
**Created**: 2026-12-26  
**Status**: Draft  
**Input**: User stories `US-10`, `US-11`, `US-28`, `US-29`, and `US-30` (16 SP) from `docs/user-stories/03-discovery-and-direct-messages.md` and `docs/user-stories/06-messaging-editing-and-search.md` for RealTimeChat Sprint 2 (`003-direct-messages-and-text-core`), governed by `.specify/memory/constitution.md` (v1.1.0) and continuing `specs/001-accounts-and-sessions/spec.md` and `specs/002-responsive-app-shell/spec.md`.

---

## Clarifications

### Session 2026-12-26

- Note (repository evidence — non-participant DM isolation): Consistent with `.specify/memory/constitution.md` Principle III (server-enforced authorization and visibility boundaries) and `specs/002-responsive-app-shell/spec.md` (`INV-3`, zero existence leakage), a signed-in user who is not a participant of a direct message MUST NOT read its history or send messages into it, and receives the same neutral unavailable outcome (`"That conversation is not available."`) as a non-existent conversation.
- Note (repository evidence — `002` shell continuity): Existing shell behavior in `frontend/src/features/shell/AppShell.tsx`, `ShellSidebar.tsx`, `ConversationPanel.tsx`, and `EmptyStatePanel.tsx` confirms `display_name` preserves consecutive internal spaces, unavailable conversation links redirect cleanly to `/` with the dismissible `"That conversation is not available."` notice, mobile `←` Back meets 44x44px touch target sizing with focus moved to the title heading on open and restored on Back, and `Escape` ignores text inputs (`INPUT`, `TEXTAREA`, `SELECT`, and `contentEditable`).
- Q: When user A selects user B from the directory and opens a brand-new direct message before either person sends a first message, should that empty direct message appear in user A's sidebar immediately, in both users' sidebars immediately, or only after the first message is sent? → A: Create the direct message record immediately when user A selects user B, show it in user A's sidebar only until the first message is sent (so user B is not surprised by an empty thread), and show it in both sidebars once the first message is sent.
- Q: When a user opens a direct message that has hundreds or thousands of persisted messages, should the app load the newest page of messages first and let the user load older messages on demand, or load the entire message history at once? → A: Open scrolled to the newest messages by loading the most recent page first (exact page size deferred to `/speckit-plan`), and load older pages on demand when scrolling to the top (or via a `"Load older messages"` action) while keeping the current reading position stable.
- Q: When a user pastes text that would push the message composer past 2,000 Unicode code points, how should the composer handle the pasted text? → A: Cap/truncate the pasted text so the draft stops at exactly 2,000 Unicode code points and display a clear limit warning stating the 2,000-character maximum was reached.
- Q: When a user pastes a clipboard payload that contains both plain text and disallowed non-text media (such as an image), should the entire paste be rejected leaving the composer unchanged, or should the plain text be inserted while rejecting only the media? → A: Reject the entire mixed clipboard paste without modifying the composer draft, and show the polite text-only notice explaining that only text messages are supported.
- Q: Should `003` enforce observable rate limiting on open directory search and message sending (with a clear, neutral retry-later notice when throttled and numeric limits deferred to `/speckit-plan`), matching the pattern already established in `001-accounts-and-sessions`? → A: Enforce observable rate limiting on both open directory search and message sending (numeric thresholds and windows deferred to `/speckit-plan`), showing a clear, neutral retry-later notice when throttled and preserving the user's message draft on throttled sends.
- Q: After a user types a query in the directory search bar and selects a matching user to open a direct message, should the search bar clear automatically back to the conversation list or keep the search query active? → A: Clear the search bar automatically upon selecting a directory result so the sidebar shows the existing direct messages list (with the newly opened conversation visibly highlighted on desktop and ready on mobile Back).
- Q: When a user types an unsent draft in one direct message and switches to another conversation (or returns to the mobile list) without sending, should the unsent draft be cleared or kept in memory for the current session? → A: Preserve each conversation's unsent draft in memory during the current signed-in session (clearing on page reload, sign-out, or after sending).
- Q: Should web addresses written without a protocol prefix (such as `www.example.com`) stay plain text or also render as clickable plain-text links? → A: Linkify only explicit `http://` and `https://` web addresses; leave bare `www.` strings and bare domains as plain text.
- Q: Should message bubble times and full date/time details always use 24-hour format (such as `14:05` and `21 December 2026, 14:05`) or follow the viewer's device locale (`14:05` vs. `2:05 PM`), and how should mobile/keyboard users reveal the full date and time? → A: Use 24-hour format consistently (`HH:MM` and full date like `21 December 2026, 14:05`) in the viewer's local timezone; reveal full date/time via hover/focus tooltip on desktop and tapping/activating the bubble's time label (or compact `"Message details"` trigger) on touch and keyboard.

---

## User Scenarios & Testing *(mandatory)*

Stories are ordered by criticality (`P1` critical MVP discovery, direct messaging, and plain-text sending; `P2` pure WhatsApp visual anatomy and strict text-only enforcement). Each story preserves its upstream scope verbatim and can be verified independently.

### User Story 1 - Search the open user directory (Priority: P1)

*Source: `US-10` · 2 SP · Dependencies: `US-02` (`001-accounts-and-sessions`)*

As a signed-in user, I want to search any registered user by display name or unique username without needing friend requests, so that I can start conversations quickly with anyone on RealTimeChat.

**Why this priority**: Discovering other registered users is the entry point for starting every direct message on RealTimeChat; without open directory search, users cannot find anyone to talk to.

**Independent Test**: Sign in with three registered accounts (`"Marco Diaz"` / `"marco_d"`, `"Maria Lopez"` / `"mlopez"`, and `"Sofia"` / `"Sofia_2026"`), search `"mar"` verifying both Marco and Maria appear without any friend request step, search `"sofia"` and `"@sofia"` verifying `"Sofia_2026"` appears with original casing, search an unmatched phrase verifying a friendly empty state, clear the query verifying all users are not dumped, and search the signed-in user's own display name and username verifying self-exclusion.

**Acceptance Scenarios**:

1. **AC-1.1 (Finding registered users by display name or username):** **Given** registered users `"Marco Diaz"` (username `"marco_d"`) and `"Maria Lopez"` (username `"mlopez"`) exist, **When** a signed-in user searches `"mar"` in the user directory, **Then** both matching users appear showing their display name and unique username, **And** no friend request or approval step is required to select them (`INV-2`, `INV-7`).
2. **AC-1.2 (Case-insensitive partial matching):** **Given** a registered user exists with username `"Sofia_2026"`, **When** another user searches `"sofia"`, **Then** `"Sofia_2026"` appears in the search results (`INV-2`).
3. **AC-1.3 (No matching users found):** **Given** no registered user matches the entered search phrase, **When** the search completes, **Then** a friendly empty state indicates that no users were found (`INV-2`).
4. **AC-1.4 (Current user cannot start a chat with themselves from the directory):** **Given** a signed-in user searches their own display name or username, **When** results are shown, **Then** their own account is excluded from selectable direct message targets (`INV-2`, `INV-3`).

---

### User Story 2 - Start or reopen a one-on-one direct message (Priority: P1)

*Source: `US-11` · 3 SP · Dependencies: `US-10`*

As a signed-in user, I want to start a direct message with another person or reopen our existing one automatically, so that our one-on-one history always lives in a single place.

**Why this priority**: One-on-one direct messaging is the core conversation container required before users can compose, persist, or read any messages.

**Independent Test**: Start a brand-new DM from user A to user B verifying a single empty DM opens with a helpful first-message prompt; send messages and return to directory search to select user B again (and also reopen via the sidebar DM list after a full-page reload) verifying the exact existing DM opens with full history intact and zero duplicates; trigger concurrent DM creation between A and B verifying strictly one DM exists; attempt self-chat via directory UI, direct link, and direct request verifying rejection with zero self-chat created.

**Acceptance Scenarios**:

1. **AC-2.1 (Starting a brand-new direct message):** **Given** user A and user B have never exchanged direct messages, **When** user A selects user B from the directory to start a direct message, **Then** the one-on-one conversation record is created immediately and opens with a helpful empty prompt inviting them to send the first text message, appearing in user A's sidebar immediately while remaining absent from user B's sidebar until the first message is sent (at which point it appears in both sidebars) (`INV-3`, `INV-7`).
2. **AC-2.2 (Reopening an existing direct message never creates duplicates):** **Given** user A and user B already have a direct message conversation, **When** user A searches for user B in the directory and opens a direct message with them, **Then** the existing direct message opens with all visible history intact, **And** no second duplicate conversation is created (`INV-3`, `INV-7`).
3. **AC-2.3 (Self-chat is strictly disallowed):** **Given** user A is signed in, **When** they attempt in any way to open a direct message with their own account, **Then** the action is prevented and no self-chat conversation is created (`INV-3`).

---

### User Story 3 - Compose and send plain-text messages (Priority: P1)

*Source: `US-28` · 5 SP · Dependencies: `US-11`, `US-15` (serves DMs immediately in `003`; group sending activates seamlessly in `008`)*

As an active participant in a direct message or group, I want to compose and send plain-text messages with emojis and clickable web addresses up to 2,000 characters, so that I can communicate clearly within the text-only scope.

**Why this priority**: Sending durable plain-text messages with emojis, clickable links, literal formatting, and strict validation is the primary everyday action of RealTimeChat.

**Independent Test**: Inside an open DM, send a plain-text message containing keyboard emojis and `"https://example.com"` verifying it appears immediately, renders the link cleanly without previews, and persists for the partner upon opening or reloading; send `*hello*` and `# title` verifying literal plain-text rendering; type/paste near, at, and past 2,000 Unicode code points verifying feedback and blocking; attempt empty, space-only, and newline-only sends verifying they are blocked; verify `Shift+Enter` inserts a newline while `Enter` and the visible `Send` button send and clear the composer.

**Acceptance Scenarios**:

1. **AC-3.1 (Sending plain text with emojis and clickable links):** **Given** a user is inside an open, active conversation (not blocked and not read-only), **When** they type a message containing text, standard keyboard emojis, and a web address (for example, `"https://example.com"`) and send it, **Then** the message appears in the conversation immediately, **And** the web address renders as a clickable plain-text link with no thumbnail, card, or media preview (`INV-4`, `INV-6`, `INV-7`).
2. **AC-3.2 (Rich formatting stays strictly plain text):** **Given** a user types text wrapped in symbols typically used for bold, italic, or headings (such as `*hello*` or `# title`), **When** the message is sent, **Then** those characters are displayed literally as plain text without bold, italic, or heading styling (`INV-4`).
3. **AC-3.3 (Enforcing the 2,000-character limit with feedback):** **Given** a user is typing in the message composer, **When** they approach or reach 2,000 characters, **Then** clear visual feedback displays the character count or limit warning, **And** the composer prevents entering or sending more than 2,000 characters (`INV-4`).
4. **AC-3.4 (Empty or whitespace-only messages blocked):** **Given** the message composer is empty or contains only spaces or blank lines, **When** the user presses `Enter` or clicks the `Send` button, **Then** no message is sent (`INV-4`).
5. **AC-3.5 (Keyboard shortcuts and Send button):** **Given** a user has typed valid text in the composer, **When** they press **Shift+Enter**, **Then** a new line is inserted inside the draft without sending, **And** when they press **Enter** or tap the visible **Send** button, the message is sent and the composer clears (`INV-4`).

---

### User Story 4 - View messages in pure WhatsApp visual anatomy (Priority: P2)

*Source: `US-29` · 3 SP · Dependencies: `US-28`*

As a user reading any conversation, I want messages laid out chronologically in the familiar pure WhatsApp style, so that I can scan who said what and when without visual clutter.

**Why this priority**: Clear, familiar message anatomy makes multi-day conversations scannable and establishes the reusable feed component consumed directly by group conversations in `008-groups-creation-and-membership`.

**Independent Test**: Verify end-to-end on a real multi-day DM (covering messages from both participants across `"Today"`, `"Yesterday"`, and an older date like `"21 December 2026"`) that messages flow chronologically top-to-bottom, own messages align right, partner messages align left, day separators divide calendar days, every bubble shows exact send time with inspectable full date and time on desktop and mobile/keyboard, and sender names are omitted inside DM bubbles and own bubbles. Verify group sender-label and centered system-notice variants through the reusable feed/bubble integration seam without exposing synthetic groups to real users.

**Acceptance Scenarios**:

1. **AC-4.1 (Chronological alignment for own messages, others, and notices):** **Given** a conversation contains messages from the current user, messages from other people, and group system notices, **When** the user views the conversation feed, **Then** messages flow strictly from oldest at the top to newest at the bottom, **And** the user's own messages are aligned to the right, **And** other people's messages are aligned to the left, **And** group system notices are centered and visually distinct (`INV-5`).
2. **AC-4.2 (Day separators and exact message time):** **Given** a conversation spans multiple calendar days, **When** the user scrolls through the message feed, **Then** horizontal day separators divide messages by date (such as `"Today"`, `"Yesterday"`, or `"21 December 2026"`), **And** every message bubble displays the message text and the exact send time, **And** hovering or opening message details lets the user inspect the full date and time (`INV-5`).
3. **AC-4.3 (Sender display name shown only where needed):** **Given** a user reads both a group conversation and a one-on-one direct message, **When** they look at the message bubbles, **Then** other participants' left-aligned messages inside groups explicitly show the sender's display name above the text, **And** the user's own right-aligned messages and messages inside one-on-one direct messages omit the sender name inside the bubble (`INV-5`, `INV-7`).

---

### User Story 5 - Enforce strict text-only boundaries on disallowed media (Priority: P2)

*Source: `US-30` · 3 SP · Dependencies: `US-28`*

As a user of RealTimeChat, I want clear, polite feedback when I try to share anything other than text—and no distracting unsupported controls—so that the app stays focused strictly on text messaging.

**Why this priority**: Enforcing the non-negotiable text-only boundary prevents unintended media handling, keeps the UI uncluttered, and honors Constitution Principle I across every screen.

**Independent Test**: Inside an open DM, paste an image, paste a mixed text+image clipboard payload, drag a document onto the composer, and drop audio, video, and multiple files into the conversation window confirming every non-text item is rejected cleanly without upload or insertion and triggers a brief polite English notice stating only text messages are supported; inspect headers, composers, sidebars, and menus confirming zero prohibited or out-of-scope controls exist; send links to a webpage, photo, and video confirming strictly clickable plain-text links appear with zero previews.

**Acceptance Scenarios**:

1. **AC-5.1 (Rejecting pasted, dragged, or dropped media files):** **Given** a user is inside any open conversation, **When** they attempt to paste an image, drag a document onto the composer, or drop an audio clip or video file into the window, **Then** the item is rejected cleanly without being uploaded or added to the chat, **And** a brief, polite notice explains that only text messages are supported (`INV-6`).
2. **AC-5.2 (Unsupported communication controls are absent):** **Given** a user explores any conversation header, composer, or menu, **When** they inspect available actions, **Then** there are no file attachment buttons, voice recording buttons, sticker or GIF pickers, voice call buttons, or video call buttons, **And** there are no emoji reaction buttons, pinned message tools, disappearing message toggles, or thread buttons (`INV-6`).
3. **AC-5.3 (Web addresses never generate rich link previews):** **Given** a message contains a link to a webpage, photo, or video, **When** participants view that message, **Then** only the clickable plain-text address appears, with no thumbnail, preview card, title summary, or embedded player (`INV-4`, `INV-6`).

---

### Edge Cases

- **Concurrent DM creation (duplicate prevention & idempotency):** User A and user B attempt to start a DM with each other at the exact same moment. Authoritative server-side enforcement guarantees strictly 1 unique DM is created for the pair `{A, B}`, zero duplicate conversations exist, and both users open that exact same DM.
- **Self-chat attempts across all entry paths:** User A tries to start a DM with themselves via the directory UI (already excluded from selectable results), by opening a direct conversation link targeting their own identifier, or by submitting a direct creation request. Every path is rejected authoritatively on the server and zero self-chat conversation is created.
- **Opening or starting a DM with a non-existent user, or accessing another pair's DM:** Submitting a direct request or opening a link targeting an identifier that matches no registered user—or a signed-in user attempting to read or send messages inside a direct message they do not participate in—fails cleanly with the same brief, neutral English notice (`"That conversation is not available."`) without leaking whether the user or conversation exists and creates no partial conversation.
- **Directory search boundary, casing, prefix, and special-character inputs:**
  - Empty query (`""`) or whitespace-only query (`"   "`, `"\t"`) MUST NOT return a full dump of all registered users; the sidebar keeps its calm initial state or shows the user's existing DMs.
  - A query consisting solely of `"@"` (with zero characters after it) has 0 searchable username characters and MUST NOT list all registered users.
  - Single-character valid queries (e.g., `"m"` or `"@m"`) return matching selectable users up to the bounded result cap in deterministic order.
  - Leading `@` prefix (e.g., `"@Sofia"` or `"@sofia_2026"`) matches usernames case-insensitively while preserving the original stored casing (`"Sofia_2026"`) in displayed results.
  - Mixed casing queries match both `display_name` and `username` case-insensitively.
  - Query matching **only** the signed-in user excludes the signed-in user and renders the friendly empty state indicating no users were found.
  - Special pattern/wildcard characters (such as `%`, `_`, `\`, `.`, `*`, `+`, `?`, `[`, `(`, `^`, `$`) are treated strictly as literal characters—for example, searching `"_"` matches only users whose display name or username literally contains an underscore.
  - Display names containing keyboard emojis or consecutive internal spaces (per `001-accounts-and-sessions` `INV-1`) are matched cleanly and displayed with internal spaces preserved and long text truncated cleanly without overflow.
- **Message length and whitespace boundaries:**
  - Trimmed length `0` (`""`, `"   "`, `"\n\n"`, `"\t  \n"`) is blocked by both composer and server; no empty message is persisted.
  - Trimmed length `1` (e.g., `"a"` or a single-code-point emoji) succeeds.
  - Exact trimmed length `2000` Unicode code points (including emojis and internal newlines) succeeds.
  - Typing beyond `2000` Unicode code points is blocked, pasting text that would push the draft past `2000` Unicode code points caps/truncates the paste so the draft stops at exactly `2000` Unicode code points with a clear limit warning stating the 2,000-character maximum was reached, and any direct server submission exceeding `2000` Unicode code points after trimming is rejected authoritatively without creating a message or silently losing the user's draft.
  - Leading and trailing whitespace is trimmed on send while preserving internal newlines (e.g., multi-line paragraphs) and internal spaces verbatim.
- **Linkification and link safety edge cases:**
  - `http://` and `https://` web addresses (including query strings, fragments, and paths) render as clickable plain-text links opening safely in a new tab or window without granting access to the originating page.
  - Trailing sentence punctuation adjacent to a link (e.g., `"Check https://example.com."` or `"(https://example.com)"` or `"See https://example.com, thanks!"`) stays as plain text outside the clickable link target, while balanced parentheses inside a URL remain part of the link.
  - Multiple links inside the same message each render independently as clickable plain-text links.
  - Unsafe schemes (such as `javascript:alert(1)`, `data:text/html,...`, or `vbscript:...`) and bare addresses without an explicit scheme (such as `www.example.com` or `example.com`) never render as clickable links and remain strictly inert plain text.
  - Links pointing directly to photo, image, audio, or video files (e.g., `.jpg`, `.png`, `.mp3`, `.mp4`, or video-hosting webpages) never fetch or render thumbnails, summary cards, titles, or embedded players.
- **Disallowed media paste, drag, and drop edge cases:**
  - Pasting an image or non-text file from the clipboard into the composer or conversation window is cleanly rejected with the polite text-only notice and zero upload or chat insertion.
  - Pasting a mixed clipboard payload containing both text and non-text media (e.g., an image) rejects the **entire** paste atomically without modifying the existing composer draft, uploading media, or inserting any media into the chat, displaying the polite text-only notice.
  - Dragging or dropping an image, document, audio clip, or video file onto either the composer or anywhere inside the conversation window is cleanly rejected (preventing the browser from navigating away to open the dropped file) with the polite text-only notice.
  - Dropping multiple files simultaneously rejects all of them cleanly in one action with the polite text-only notice and zero uploads.
- **Chronological ordering, day separators, time inspection, and reload persistence:**
  - Messages spanning midnight and multiple calendar days divide cleanly into `"Today"`, `"Yesterday"`, and full calendar dates such as `"21 December 2026"` evaluated in the viewer's local calendar day derived from authoritative UTC timestamps.
  - Rapid consecutive messages sent within the same minute preserve strict deterministic server UTC order (with deterministic tie-breaking when timestamps coincide).
  - Full date and time inspection uses 24-hour format (e.g., `21 December 2026, 14:05` in the viewer's local timezone) and works via hover or keyboard focus tooltip on desktop as well as tapping/activating the bubble's time label (or compact `"Message details"` trigger) on mobile/touch and keyboard-only workflows.
  - After a full-page reload (or opening the DM on the recipient's account), persisted DM messages and day separators appear intact in the exact same chronological order; long histories open scrolled to the newest messages by loading the most recent page first, and scrolling to the top (or activating `"Load older messages"`) loads earlier pages on demand while keeping the viewer's current reading position stable.
- **Rate-limiting boundary:** Rapid repeated bursts against open directory search or message sending trigger temporary throttling with a clear, neutral retry-later notice; throttled message sends preserve the user's unsent draft intact and do not falsely display the message as sent (`INV-9`).
- **Transient send failure handling:** If sending a valid message fails due to a temporary server or network error, the message is NOT falsely shown as sent; the user's draft text remains preserved so it can be sent again without retyping, accompanied by a clear, neutral English error notice. (Full offline `"Not sent"` / `"Retry"` queue behavior belongs to `012-offline-recovery`.)
- **Responsive desktop/mobile and `Escape` continuity (`002`):**
  - On mobile viewports (down to 320px width), selecting a user from directory search or tapping an existing DM in the sidebar opens the single-pane DM view (with keyboard focus moving to the conversation title heading), and activating `←` Back or browser/phone Back returns directly to the conversation list/sidebar in one step with focus restored.
  - Pressing `Escape` while focus is inside the directory search input or message composer MUST NOT deselect the active conversation (`002-responsive-app-shell` `INV-6`).
  - Selecting a user from directory search automatically clears the directory search bar back to the existing DM list (highlighting the newly opened DM on desktop and readying the list for mobile `←` Back).
  - Unsent composer drafts are preserved per conversation in memory during the current signed-in session across conversation switching and mobile Back navigation, and clear on page reload, sign-out, or after sending.
  - Dynamic desktop ↔ mobile viewport resizing preserves the open DM and composer draft context seamlessly with zero horizontal overflow.

---

## Requirements *(mandatory)*

### Mathematical & Business Invariants

- **INV-1 (Authenticated Access, Participant Authorization & Zero Data Leakage — continuity with `001` `INV-11` and `002` `INV-1`/`INV-3`):** For any directory search, DM list retrieval, DM creation/opening, message read, or message send request `r`, `has_active_session(r) == false => exposed_directory_data(r) == ∅ ∧ exposed_conversation_data(r) == ∅ ∧ exposed_message_data(r) == ∅ ∧ redirect(r) == sign_in`. Furthermore, for any authenticated user `u` and direct message `DM(A, B)`, `u not in {A, B} => read_dm(u, DM(A, B))` and `send_message(u, DM(A, B))` are rejected authoritatively with the same neutral unavailable outcome as a non-existent conversation (`existence_leakage == 0`). Unauthenticated, signed-out, expired, or revoked sessions cannot access or mutate any directory, DM, or message state.
- **INV-2 (Open Directory Search Semantics, Self-Exclusion & Bounds):** Let `q_raw` be the directory search input, `q = trim(q_raw)`, and `u_self` be the signed-in user.
  - Optional leading `@` handling: if `q` starts with a single `@`, define `q_match = q[1:]` (matching against `username` case-insensitively; if `q_match` is empty, no search is executed); otherwise `q_match = q` (matching against `display_name` and `username` case-insensitively).
  - Non-empty guard: `code_point_count(q_match) == 0 => search_results == ∅` (MUST NOT list all registered users; show calm initial state or existing DMs).
  - Literal matching: for `code_point_count(q_match) >= 1`, candidate `u` matches iff `u.id != u_self.id` AND `(contains_literal_case_insensitive(u.username, q_match) OR (not starts_with_at(q) AND contains_literal_case_insensitive(u.display_name, q_match)))`. Pattern/wildcard characters are never interpreted as wildcards.
  - Self-exclusion: `u_self.id not in {u.id for u in search_results}` for every query.
  - Determinism and cap: `search_results` uses a stable deterministic sort order and satisfies `length(search_results) <= max_directory_results` (exact cap deferred to `/speckit-plan`). *Example:* searching `"mar"` returns `"Marco Diaz"` (`@marco_d`) and `"Maria Lopez"` (`@mlopez`); searching `"@sofia"` matches `"Sofia_2026"` case-insensitively; searching `"   "` or `"@"` returns zero directory results without dumping users.
- **INV-3 (Unique Direct Message per Unordered Pair & Strict No-Self-Chat):** Let `DM(A, B)` denote the direct message conversation between users `A` and `B`.
  - No self-chat: `A == B => create_or_open_dm(A, B)` is rejected authoritatively on the server; `count(self_chats) == 0`.
  - Canonical uniqueness: for every distinct pair `{A, B}` (`A != B`), `DM(A, B) == DM(B, A)` and `count(dms_for_pair({A, B})) <= 1` at all times, including under concurrent creation attempts by `A` and `B`.
  - Idempotent reopening: calling `create_or_open_dm(A, B)` when `DM(A, B)` already exists returns the exact existing conversation with all visible history intact and creates `0` new conversations.
  - Pre-first-message sidebar visibility: when `message_count(DM(A, B)) == 0`, the conversation appears in the initiating user's sidebar (`A`) so it persists across reloads, and stays absent from the other participant's sidebar (`B`) unless `B` opens it directly via directory search. Once `message_count(DM(A, B)) >= 1`, `DM(A, B)` appears in **both** `A`'s and `B`'s sidebars.
  - Invalid target: if `B` does not correspond to an existing registered user, `create_or_open_dm(A, B)` is rejected cleanly with zero partial conversation created.
- **INV-4 (Strict Plain-Text Message Contract):** For every persisted user message `m` derived from draft text `raw`:
  - Normalization: `body = trim(raw)` strips leading and trailing whitespace while preserving all internal spaces and internal newline characters verbatim.
  - Exact Unicode code point bound: `1 <= code_point_count(body) <= 2000`. Empty or whitespace-only inputs (`code_point_count(body) == 0`) are blocked from sending. In the composer, typing past 2,000 Unicode code points is blocked, and pasting text that would exceed 2,000 Unicode code points caps/truncates the pasted content so the draft stops at exactly 2,000 Unicode code points with a clear limit warning stating the 2,000-character maximum was reached. Oversized direct server submissions (`code_point_count(body) > 2000`) are rejected authoritatively.
  - Literal rendering: formatting symbols (`*`, `_`, `~`, `` ` ``, `#`, `-`, etc.) render literally as plain text (`rich_formatting_nodes == 0`).
  - Safe plain-text linkification: only explicit `http://` and `https://` web addresses (excluding unmatched trailing sentence punctuation) render as clickable plain-text links opening safely in a new tab or window without granting access to the originating page; bare `www.` strings, bare domains, and unsafe schemes (`javascript:`, `data:`, `vbscript:`, etc.) remain inert plain text; `link_preview_cards == 0 ∧ thumbnails == 0 ∧ embedded_players == 0`.
  - Composer controls: `Shift+Enter` inserts a newline without sending; `Enter` sends (if valid) and clears the composer; visible `Send` button sends (if valid) and clears the composer.
- **INV-5 (Pure WhatsApp Visual Anatomy & Authoritative UTC Ordering):** For every conversation feed containing items `[e_1, e_2, ..., e_n]`:
  - Chronological order: `e_1.created_at_utc <= e_2.created_at_utc <= ... <= e_n.created_at_utc` (oldest at top, newest at bottom), with a deterministic tie-breaker when timestamps are equal.
  - Alignment: `author == viewer => align == right`; `(author != viewer AND type == user_message) => align == left`; `type == system_notice => align == center` and visually distinct.
  - Day separators: a horizontal day separator precedes `e_1` and every `e_i` whose local calendar date differs from `e_{i-1}`'s local calendar date, displaying `"Today"`, `"Yesterday"`, or full calendar date (such as `"21 December 2026"`).
  - Timestamp visibility: every message bubble displays exact send time in consistent 24-hour format (`HH:MM`, e.g., `14:05`) in the viewer's local timezone; full date and time in 24-hour format (e.g., `21 December 2026, 14:05`) are inspectable via hover/focus tooltip on desktop and tapping/activating the bubble's time label (or compact `"Message details"` trigger) on touch and keyboard.
  - Sender display name rule: `show_sender_name(e) == true` **if and only if** `conversation_type == group AND e.type == user_message AND e.author != viewer`. On own messages and inside all 1-on-1 DMs, `show_sender_name(e) == false`.
- **INV-6 (Strict Text-Only Enforcement & Absent Prohibited Controls — Constitution Principle I, `002` `INV-5`):**
  - Every paste, drag, or drop event carrying non-text media (images, photos, files, documents, audio, video—single, multiple, or mixed text+media clipboard payloads) results in `uploaded_media == 0 ∧ inserted_media_messages == 0` and displays a brief, polite English notice stating that only text messages are supported; mixed text+media clipboard pastes are rejected atomically without modifying the existing composer draft.
  - Across every header, composer, sidebar, and menu: `attachment_buttons == 0 ∧ voice_record_buttons == 0 ∧ sticker_or_gif_pickers == 0 ∧ call_buttons == 0 ∧ reaction_buttons == 0 ∧ pinned_message_tools == 0 ∧ disappearing_message_toggles == 0 ∧ thread_buttons == 0 ∧ rich_text_toolbars == 0 ∧ disabled_filter_chips == 0 ∧ dead_new_group_buttons == 0`.
- **INV-7 (Iteration Boundary `003` vs `004` & Identity Continuity — `001` `INV-1`/`INV-2`, `002` `INV-4`):**
  - During `003`, the sidebar provides open directory search (`US-10`) and lists the signed-in user's real existing DMs (showing partner `display_name` and immutable `@username` for reopening; empty DMs initiated by the user appear in their sidebar only until the first message is sent, after which they appear in both sidebars). Live push updates without reload, live sidebar reordering/previews/timestamps/unread badges, quick filters (`All`, `Direct messages`, `Groups`, `Unread`), combined conversation+directory search, `"Unread messages"` divider, and `"Jump to latest"` are strictly deferred to `004-realtime-sidebar-and-navigation`.
  - Authoritative `display_name` (preserving internal spaces, truncating cleanly) and immutable `@username` (original letter casing preserved) render consistently across directory results, sidebar DM rows, DM headers, and reusable group sender labels.
  - Sent messages appear immediately for the sender and persist durably so the partner sees them upon opening or reloading the DM. Long DM histories load incrementally newest-page-first with on-demand older-page loading that preserves reading position.
- **INV-8 (Responsive Shell Continuity, Keyboard Ergonomics & WCAG 2.2 AA — `002` `INV-2`/`INV-3`/`INV-6`, Constitution Principle II):**
  - Selecting a directory result or DM integrates seamlessly with `002`'s desktop split view and mobile single-pane view (with `←` Back returning to list in one step, initial focus on the title heading, and focus restoration on `←` Back).
  - Pressing `Escape` while keyboard focus is inside the directory search input or message composer MUST leave `selected_conversation_id` unchanged.
  - Across all screens down to `320px` width: `horizontal_overflow == 0`, `text_contrast >= 4.5:1`, `touch_target(primary_controls) >= 44x44px`, visible keyboard focus indicators, full keyboard operability, and `ui_language == English`.
- **INV-9 (Observable Rate Limiting — continuity with `001` `INV-9`):** Open directory search and message sending MUST limit repeated rapid attempts and respond with a clear, neutral retry-later notice when throttled. Throttled message sends MUST preserve the user's draft intact without falsely displaying the message as sent. Numeric thresholds and time windows are deferred to `/speckit-plan`.

---

### Functional Requirements

#### Authentication & Guard Continuity

- **FR-001**: The system MUST restrict open directory search, existing DM listing, DM creation/opening, message history reading, and message sending exclusively to users with an active, non-revoked authenticated session, exposing zero directory, conversation, or message data to unauthenticated, signed-out, expired, or revoked sessions. *(Covers INV-1)*

#### Open User Directory (`US-10`)

- **FR-002**: The system MUST provide an open user directory search control inside the sidebar allowing signed-in users to search registered users without any friend request or approval step. *(Covers AC-1.1, INV-2, INV-7)*
- **FR-003**: The system MUST perform case-insensitive partial matching against both `display_name` and `username` (accepting an optional single leading `@` to search usernames specifically, and treating special pattern or wildcard characters strictly as literal text) whenever at least 1 non-whitespace searchable character remains after trimming (and stripping a leading `@` if present). *(Covers AC-1.1, AC-1.2, INV-2)*
- **FR-004**: When the directory search input is empty, contains only whitespace, or contains only a lone `"@"`, the system MUST NOT list all registered users and MUST instead display the calm initial state or the signed-in user's existing DMs. *(Covers INV-2)*
- **FR-005**: For each matching user in directory results, the system MUST display their authoritative `display_name` (visually preserving consecutive internal spaces while truncating cleanly) and immutable `@username` (preserving original letter casing) as an immediately selectable target to start or open a DM. *(Covers AC-1.1, AC-1.2, INV-7)*
- **FR-006**: The system MUST strictly exclude the currently signed-in user from selectable DM targets in directory search results; when a search query matches only the signed-in user, the system MUST display the friendly empty state indicating no users were found. *(Covers AC-1.3, AC-1.4, INV-2)*
- **FR-007**: The system MUST order directory search results deterministically, cap the maximum number of returned results (exact cap deferred to planning), and display a friendly English empty state when zero selectable registered users match the query. *(Covers AC-1.3, INV-2)*

#### Direct Messages & Sidebar List (`US-11`)

- **FR-008**: When a signed-in user selects another registered user from the directory and no DM exists between them yet, the system MUST create the 1-on-1 DM record immediately, clear the directory search bar back to the existing DM list, open the DM with a helpful empty prompt inviting them to send the first text message, show it in the initiating user's sidebar immediately, and keep it absent from the other participant's sidebar until the first message is sent (unless the other participant opens it directly via directory search). *(Covers AC-2.1, INV-3, INV-7)*
- **FR-009**: When a signed-in user selects a user with whom they already have a DM (from directory search or from the sidebar DM list), the system MUST reopen that exact existing DM with all visible persisted history intact, clear the directory search bar back to the existing DM list when opened from search, and create zero duplicate conversations. *(Covers AC-2.2, INV-3, INV-7)*
- **FR-010**: The system MUST enforce strictly one unique DM per unordered pair of distinct users (`A != B`) authoritatively on the server, including when both users attempt to start a DM with each other simultaneously. *(Covers AC-2.1, AC-2.2, INV-3)*
- **FR-011**: The system MUST strictly disallow self-chat (`A == B`) across every entry path (directory UI, direct conversation link, and direct server request), rejecting any attempt without creating a self-chat conversation. *(Covers AC-1.4, AC-2.3, INV-3)*
- **FR-012**: When a user attempts to open or start a DM with a non-existent user—or when a signed-in user attempts to read or send messages inside a DM in which they are not a participant—the system MUST reject the request cleanly with the same brief, neutral English notice (`"That conversation is not available."`) without leaking existence or creating any partial conversation. *(Covers INV-1, INV-3)*
- **FR-013**: The sidebar MUST list the signed-in user's real existing DMs displaying each partner's authoritative `display_name` and immutable `@username` so users can reopen existing threads cleanly across page reloads; once at least one message has been sent in a DM, it MUST appear in both participants' sidebars, while empty DMs (`0` messages) appear only for the user who initiated or opened them. *(Covers AC-2.1, AC-2.2, INV-3, INV-7)*

#### Plain-Text Composing & Sending (`US-28`)

- **FR-014**: Inside every open, active DM, the system MUST provide a message composer accepting plain text and standard keyboard emojis, preserving each conversation's unsent draft in memory during the current signed-in session (clearing on page reload, sign-out, or after sending), and trimming leading and trailing whitespace upon send while preserving internal spaces and internal newlines verbatim. *(Covers AC-3.1, INV-4)*
- **FR-015**: The system MUST measure message length in Unicode code points, display clear visual feedback (character count or limit warning) as the user approaches or reaches 2,000 characters, block typing beyond 2,000 Unicode code points, cap/truncate any pasted text so the draft stops at exactly 2,000 Unicode code points with a clear limit warning stating the 2,000-character maximum was reached, and reject any direct server submission exceeding 2,000 Unicode code points after trimming. *(Covers AC-3.3, INV-4)*
- **FR-016**: When the composer is empty or contains only spaces, tabs, or blank lines, the system MUST block sending on both `Enter` and `Send` actions without creating or persisting any message. *(Covers AC-3.4, INV-4)*
- **FR-017**: Inside the message composer, pressing `Shift+Enter` MUST insert a newline inside the draft without sending; pressing `Enter` or activating the clearly visible `Send` button (via mouse, touch, or keyboard) MUST send a valid draft and clear the composer. *(Covers AC-3.5, INV-4)*
- **FR-018**: Sent messages MUST appear immediately in the sender's conversation feed and persist durably with authoritative server UTC timestamps so the partner sees them upon opening or reloading the DM; if sending fails due to a transient error, the system MUST NOT falsely display the message as sent, MUST preserve the user's draft, and MUST show a clear, neutral English error notice. *(Covers AC-3.1, INV-4, INV-7)*
- **FR-019**: Formatting characters typically used for bold, italic, strikethrough, code, or headings (such as `*hello*`, `_italic_`, `~strike~`, `` `code` ``, or `# title`) MUST be displayed strictly as literal plain text with zero styled formatting. *(Covers AC-3.2, INV-4)*
- **FR-020**: Only explicit `http://` and `https://` web addresses inside messages (supporting multiple links per message and excluding unmatched trailing sentence punctuation from the clickable target) MUST render as clickable plain-text links opening safely in a new tab or window without granting access to the originating page; bare `www.` strings, bare domains, and unsafe schemes (such as `javascript:`, `data:`, or `vbscript:`) MUST remain strictly inert plain text. *(Covers AC-3.1, AC-5.3, INV-4)*

#### Pure WhatsApp Visual Anatomy (`US-29`)

- **FR-021**: The conversation feed MUST render messages strictly chronologically from oldest at the top to newest at the bottom, ordered by authoritative server UTC timestamps with deterministic tie-breaking for simultaneous timestamps; opening a DM MUST load the most recent page of messages first (scrolled to the newest message at the bottom, exact page size deferred to `/speckit-plan`) and allow loading older pages on demand when scrolling to the top (or via a `"Load older messages"` action) while keeping the current reading position stable. *(Covers AC-4.1, INV-5, INV-7)*
- **FR-022**: Inside the conversation feed, the current user's own messages MUST align to the right, other participants' messages MUST align to the left, and group system notices MUST align centered and appear visually distinct from message bubbles. *(Covers AC-4.1, INV-5)*
- **FR-023**: Horizontal day separators MUST divide messages belonging to different local calendar days derived from authoritative UTC timestamps, displaying `"Today"`, `"Yesterday"`, or full calendar dates (such as `"21 December 2026"`). *(Covers AC-4.2, INV-5)*
- **FR-024**: Every message bubble MUST display the message text and exact send time in consistent 24-hour format (`HH:MM`, e.g., `14:05`) in the viewer's local timezone, and users MUST be able to inspect the full date and time in 24-hour format (e.g., `21 December 2026, 14:05`) via hover or keyboard focus tooltip on desktop and by tapping/activating the bubble's time label (or compact `"Message details"` trigger) on touch and keyboard-only devices. *(Covers AC-4.2, INV-5)*
- **FR-025**: Other participants' left-aligned messages inside group conversations MUST display the sender's authoritative `display_name` above the message text; the user's own right-aligned messages and all messages inside 1-on-1 DMs MUST omit the sender display name inside the bubble. *(Covers AC-4.3, INV-5, INV-7)*
- **FR-026**: One-on-one DM feed anatomy MUST be verified end-to-end on real persisted DMs, and the message feed/bubble presentation MUST expose a clean reusable integration seam allowing automated verification of group sender-label and centered system-notice variants without exposing synthetic groups to real production users. *(Covers AC-4.1, AC-4.3, INV-5, INV-6)*

#### Strict Text-Only Enforcement & Absent Controls (`US-30`)

- **FR-027**: Any attempt to paste, drag, or drop non-text media (images, photos, files, documents, audio clips, or video files—including single files, multiple files, or mixed text+media clipboard payloads) into the composer or conversation window MUST be cleanly rejected without uploading media, inserting it into the chat, or navigating away from the app, displaying a brief, polite English notice explaining that only text messages are supported; mixed text+media clipboard pastes MUST be rejected atomically without modifying the existing composer draft. *(Covers AC-5.1, INV-6)*
- **FR-028**: Headers, composers, sidebars, and menus MUST contain zero prohibited or out-of-scope controls—no file attachment buttons, voice recording buttons, sticker or GIF pickers, voice call buttons, video call buttons, emoji reaction buttons, pinned message tools, disappearing message toggles, reply/thread buttons, rich-text formatting toolbars, disabled filter chips, or dead `"New group"` buttons. *(Covers AC-5.2, INV-6)*
- **FR-029**: Messages containing web addresses—including links to webpages, photos, audio, or videos—MUST display strictly the clickable plain-text address with zero thumbnails, preview cards, title summaries, or embedded players. *(Covers AC-3.1, AC-5.3, INV-4, INV-6)*

#### Identity Continuity, Responsive Shell & Accessibility

- **FR-030**: Authoritative `display_name` (from `001-accounts-and-sessions` `INV-1`, preserving consecutive internal spaces and truncating cleanly) and immutable `@username` (preserving original letter casing) MUST render consistently across directory results, sidebar DM rows, DM headers, and reusable group sender labels. *(Covers INV-7)*
- **FR-031**: All directory, DM, feed, and composer screens MUST integrate cleanly with `002-responsive-app-shell` (desktop split view, mobile single-pane opening with focus moved to title heading and `←` Back returning to list with focus restored, and pressing `Escape` inside the directory search input or composer leaving the active conversation selected), MUST meet WCAG 2.2 AA (keyboard operability, visible focus indicators, contrast at least 4.5:1, touch targets at least 44x44px, zero horizontal overflow down to 320px), and MUST use 100% English user-facing copy. *(Covers INV-8)*
- **FR-032**: The system MUST enforce rate limiting on open directory search and message sending, displaying a clear, neutral retry-later notice when throttled and preserving the user's message draft intact on throttled sends. *(Covers INV-9)*

---

### Key Entities *(conceptual only — no storage or implementation details)*

- **User Directory Entry**: Read-only public identity projection of an existing **User Account** (`001-accounts-and-sessions`) visible to signed-in users (excluding self as a selectable DM target).
  - Attributes: unique immutable identifier, authoritative `display_name` (1–50 Unicode code points, consecutive internal spaces preserved), immutable `username` (original casing preserved, displayed with `@`).
  - Relationships: derived 1-to-1 from **User Account**; selecting an entry initiates or reopens a **Direct Message Conversation**.
- **Direct Message Conversation**: A permanent, unique one-on-one conversation between exactly two distinct registered users.
  - Attributes: unique conversation identifier, unordered participant pair `{participant_a, participant_b}` (`participant_a != participant_b`), creation timestamp (UTC).
  - Relationships: references exactly two distinct **User Accounts**; contains zero or more chronologically ordered **Messages**. At most one DM conversation exists per distinct pair of users.
- **Message**: A durable plain-text communication entry inside a conversation.
  - Attributes: unique message identifier, conversation reference, sender **User Account** reference, plain-text body (1–2,000 Unicode code points after trimming leading/trailing whitespace, preserving internal spaces and newlines), authoritative send timestamp (UTC), deterministic ordering tie-breaker.
  - Relationships: belongs to exactly one **Direct Message Conversation** (or future group conversation in `008`) and is authored by exactly one **User Account**.
- **Day Separator**: Presentation boundary derived from consecutive message timestamps grouped by the viewer's local calendar day.
  - Attributes: calendar label (`"Today"`, `"Yesterday"`, or full calendar date such as `"21 December 2026"`).
- **Conversation Feed Item (Integration Seam)**: Reusable display model supporting own messages, other participants' messages (with optional sender `display_name` for groups), and centered group system notices, enabling automated verification of group anatomy variants in `003` before real groups arrive in `008`.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001 (Open directory discovery & self-exclusion):** 100% of case-insensitive partial directory searches (including optional leading `@` and literal special characters) return matching registered users excluding the signed-in user without friend requests; 100% of directory result selections clear the search bar back to the DM list; 100% of empty/whitespace/lone-`@` queries avoid dumping all users; 100% of unmatched or self-only queries display a friendly empty state.
- **SC-002 (Unique DM guarantee & zero self-chat):** 100% of DM creations and reopenings guarantee strictly 1 unique DM per distinct user pair (including under concurrent creation attempts by both users), 0 self-chat conversations across all entry paths, and clean neutral rejection for non-existent users.
- **SC-003 (Plain-text sending, bounds, drafts & literal formatting):** 100% of valid plain-text messages (1–2,000 Unicode code points including emojis and internal newlines) send cleanly via `Enter` or the visible `Send` button (while `Shift+Enter` inserts a newline), display immediately for the sender, and render formatting symbols strictly as literal plain text; unsent drafts persist in memory per conversation during the active session (clearing on reload, sign-out, or send); 100% of empty/whitespace-only drafts are blocked, typing beyond 2,000 code points is blocked, oversized pastes cap at exactly 2,000 code points with a clear limit warning, and direct server submissions exceeding 2,000 code points are rejected.
- **SC-004 (Safe linkification & zero previews):** 100% of explicit `http://` and `https://` web addresses (including multiple links and excluding unmatched trailing punctuation) render as clickable plain-text links opening safely in a new tab/window with 0 thumbnails, 0 preview cards, 0 title summaries, and 0 embedded players; 100% of bare `www.` strings, bare domains, and unsafe schemes (`javascript:`, `data:`, `vbscript:`) remain inert plain text.
- **SC-005 (Pure WhatsApp visual anatomy & group seam):** 100% of real DM feeds display messages strictly chronologically top-to-bottom by authoritative UTC timestamp, own messages right-aligned, partner messages left-aligned, horizontal day separators (`"Today"`, `"Yesterday"`, `"21 December 2026"`), exact 24-hour send time on every bubble with inspectable full 24-hour date/time (desktop hover/focus tooltip and mobile/keyboard time-label or `"Message details"` trigger), and sender names omitted in DMs and own bubbles; 100% of reusable group sender-label and centered system-notice variants pass verification via the integration seam.
- **SC-006 (Strict text-only boundary & absent controls):** 100% of pasted, dragged, dropped, multiple-file, and mixed text+media attempts are cleanly rejected (mixed pastes leave the composer draft untouched) with 0 uploads, 0 media chat insertions, and a brief polite English notice stating only text messages are supported; 0 prohibited or out-of-scope controls exist anywhere in the UI.
- **SC-007 (Persistence, pagination & identity continuity):** 100% of sent DM messages persist durably and appear intact to both the sender (across reloads) and the partner (upon opening or reloading the DM); 100% of long DM histories load newest-page-first and paginate older messages on demand without shifting reading position; 100% of updated `display_name` values and original-casing `@username` values render consistently across directory results, sidebar DM rows, DM headers, and reusable group sender labels.
- **SC-008 (Responsive shell integration, accessibility & language):** 0 horizontal overflow down to 320px width, 100% WCAG 2.2 AA compliance (keyboard operability, visible focus, contrast >= 4.5:1, touch targets >= 44x44px, `Escape` inside search/composer never deselects active DM, mobile single-pane focus movement/restoration), and 100% English UI copy.
- **SC-009 (Rate-limiting enforcement):** 100% of repeated-attempt bursts exceeding configured thresholds on open directory search and message sending are throttled with a clear, neutral retry-later notice, preserving unsent drafts intact without falsely marking throttled messages as sent.

---

## Assumptions

- **A-001 (Directory result cap & ordering details deferred):** Exact numeric cap on directory search results (e.g., top 20 matches) and exact tie-breaking fields for deterministic alphabetical ordering are deferred to `/speckit-plan`; this specification mandates only deterministic ordering and a bounded result cap.
- **A-002 (Local timezone & 24-hour clock format):** Authoritative message timestamps are always stored and ordered in UTC on the server; day separator labels (`"Today"`, `"Yesterday"`, or full calendar dates such as `"21 December 2026"`), bubble send times (`HH:MM`), and full inspectable date/time details (e.g., `"21 December 2026, 14:05"`) are displayed in the viewer's local timezone using consistent 24-hour format.
- **A-003 (Unicode code point counting consistency):** Consistent with `001-accounts-and-sessions` (`INV-1`, `INV-4`), the 2,000-character message limit counts Unicode code points (not raw UTF-8 bytes or UTF-16 code units).
- **A-004 (Character counter warning threshold & page size deferred):** Exact character count threshold where visual warning emphasis begins before reaching 2,000 Unicode code points (and exact initial/older message page size for DM history loading) are deferred to `/speckit-plan`. Oversized paste behavior is fixed: cap/truncate at 2,000 Unicode code points with a clear limit warning.
- **A-005 (Mixed text+media clipboard paste rejection):** Mixed clipboard payloads containing both text and non-text media are rejected atomically without modifying the existing composer draft, with zero upload or media insertion, and display the polite text-only notice.
- **A-006 (Honest empty-state continuity from `002`):** When a signed-in user has zero existing DMs and no active directory search query, the sidebar displays the calm `"No conversations yet"` state alongside the working directory search control, and the unselected desktop right panel displays calm guidance on finding someone via the directory search without introducing dead `"New group"` buttons or promising group creation is active in `003`.
- **A-007 (Sidebar DM ordering in `003` before `004`):** Because live activity-based sidebar reordering, previews, timestamps, and unread badges belong to `004-realtime-sidebar-and-navigation`, the sidebar DM list in `003` renders existing DMs cleanly in deterministic order (partner `display_name` and `@username`) so users can reopen them across reloads; live reordering activates in `004`.
- **A-008 (Exact English microcopy flexibility):** Except for required literals from upstream docs and constitution (`"Today"`, `"Yesterday"`, `"21 December 2026"`, `"Send"`, `"No conversations yet"`, `"Back"`), exact friendly empty-state copy, first-message DM prompt, transient send-error text, and polite text-only rejection notice (e.g., `"Only text messages are supported."`) may be refined during planning/implementation while remaining brief, polite, neutral, and 100% English.
- **A-009 (Send button behavior on mobile/touch):** On mobile devices where software keyboards may offer newline or submit keys, the clearly visible `Send` button remains accessible and at least 44x44px so touch users can always send cleanly without relying solely on hardware keyboard shortcuts.
- **A-010 (Standard keyboard emojis only):** Emojis are entered through the user's native OS/device keyboard; no custom sticker, GIF, or media picker is introduced.
- **A-011 (Rate-limiting parameters deferred):** Exact numeric thresholds, burst limits, and cooldown durations for `INV-9` (open directory search and message sending) are deferred to `/speckit-plan`; this specification mandates only the observable throttling behavior, neutral retry-later notice, and draft preservation.

---

## Out of Scope

The following capabilities are explicitly excluded from `003-direct-messages-and-text-core`:

- **Real-time push updates without reload, live sidebar reordering/previews/timestamps/unread badges, quick filters (`All`, `Direct messages`, `Groups`, `Unread`), combined conversation+directory search, `"Unread messages"` divider, and `"Jump to latest"` button** (`004-realtime-sidebar-and-navigation`).
- **Hiding and clearing direct messages** (`005-dm-hide-and-clear`).
- **Blocking, unblocking, blocked-users list, and blocked-DM lock** (`006-blocking-and-privacy`).
- **15-minute message editing, 15-minute message deletion, quoted replies, and in-conversation search** (`007-message-actions-and-search`).
- **Real group creation, editing, membership management, roles, departures, read-only departed views, and live group system-notice emission** (`008-groups-creation-and-membership` and `009-groups-governance-and-departures`).
- **Online presence (`Online` / `Last seen`), live typing indicators, and delivery/read receipts (`Sent` / `Delivered` / `Read`)** (`010-presence-typing-and-receipts`).
- **Multi-device live convergence hardening and offline `"Not sent"` / `"Retry"` queue with automatic catch-up** (`011-persistence-and-multi-device-sync` and `012-offline-recovery`).
- **All prohibited media and out-of-scope features from Constitution Principle I:** images, photos, graphics, files, documents, attachments, voice notes, audio clips, voice/video calls, stickers, animated GIFs, rich link previews (thumbnails, cards, titles, embedded players), emoji reactions, pinned messages, global message search across conversations, rich text formatting, self-chat, disappearing/self-destructing messages, reply threads, sub-channels, multi-channel communities, bots, polls, temporary status stories, and administrative moderation/reporting/analytics dashboards.
