# Feature Specification: Realtime Sidebar and Navigation

**Feature Branch**: `004-realtime-sidebar-and-navigation`  
**Created**: 2026-12-26  
**Status**: Draft  
**Input**: User stories `US-35`, `US-24`, `US-25`, `US-26`, and `US-27` (16 SP) from `docs/user-stories/05-interface-navigation-and-sidebar.md` and `docs/user-stories/07-realtime-signals-and-reliability.md` for RealTimeChat Sprint 3 (`004-realtime-sidebar-and-navigation`), governed by `.specify/memory/constitution.md` (v1.1.0) and continuing `specs/001-accounts-and-sessions/spec.md`, `specs/002-responsive-app-shell/spec.md`, and `specs/003-direct-messages-and-text-core/spec.md`.

---

## User Scenarios & Testing *(mandatory)*

Stories are ordered by criticality (`P1` critical MVP live delivery and unified activity-sorted sidebar, `P2` important quick filters and combined sidebar search, `P3` complementary unread divider and stable reading navigation). Each story preserves its upstream scope verbatim and can be verified independently.

### User Story 1 - Receive live updates without reloading (Priority: P1)

*Source: `US-35` · 5 SP · Dependencies: `US-28` (`003-direct-messages-and-text-core`); `US-31`, `US-32`, `US-16` extend via seam in `007`–`009`*

As a user actively using RealTimeChat, I want messages, edits, deletions, group changes, and sidebar updates to appear immediately without refreshing, so that every conversation feels truly live.

**Why this priority**: Instantaneous live delivery transforms RealTimeChat from a reload-based direct message core into a genuinely real-time messaging product and establishes the live update foundation consumed by all subsequent sprints (`005`–`012`).

**Independent Test**: Sign in as user A and user B simultaneously (and additionally open a second tab/window for user B). Send a new direct message from user A to user B confirming it appears immediately inside user B's open conversation and moves the conversation to the top of both users' sidebars (and across user B's second tab) without reloading. Simulate a transient connection drop confirming transparent basic reconnection without reloading, and revoke a session confirming live delivery terminates immediately with zero further data leakage. Exercise edit, deletion, quoted-preview, and group governance/system-notice live update contracts through the clean integration seam without exposing synthetic groups or unbuilt actions in production.

**Acceptance Scenarios**:

1. **AC-1.1 (Instant message arrival and sidebar reordering):** **Given** user A and user B are signed in simultaneously, **When** user A sends a new message to user B (in a direct message or shared group), **Then** the message appears instantaneously inside user B's open conversation and moves that conversation to the top of user B's sidebar without reloading (`INV-1`, `INV-2`, `INV-3`).
2. **AC-1.2 (Instant edits, deletions, and quoted-reply updates):** **Given** two participants are viewing the same conversation, **When** an author edits or deletes a message within 15 minutes, **Then** the updated text with the `"Edited"` label, or the `"This message was deleted"` placeholder (along with any affected quoted previews), updates live on the other participant's screen (`INV-2`, `INV-7`). *(Delivered end-to-end when `007-message-actions-and-search` lands; live event contract verified via integration seam in `004`.)*
3. **AC-1.3 (Instant group governance updates):** **Given** multiple active members have a group open, **When** an Admin renames the group, adds a member, removes a member, promotes or demotes an Admin, or someone leaves, **Then** the header, member list, centered system notice, and read-only status (for departing members) update instantaneously for everyone affected (`INV-2`, `INV-7`). *(Delivered end-to-end when `008-groups-creation-and-membership` and `009-groups-governance-and-departures` land; live event contract verified via integration seam in `004`.)*

---

### User Story 2 - View and track conversations in the unified live-sorted sidebar (Priority: P1)

*Source: `US-24` · 3 SP · Dependencies: `US-11`, `US-28` (`003-direct-messages-and-text-core`); `US-15` extends via seam in `008`*

As a user with several ongoing direct messages and groups, I want them ordered together by most recent activity with clear previews and unread badges, so that I can spot new messages at a glance.

**Why this priority**: The unified live-sorted sidebar is the primary navigation hub for tracking active conversations, reading previews, and identifying unread messages without switching threads.

**Independent Test**: Sign in with multiple direct messages having different activity timestamps and unread states (plus one newly opened empty DM with zero messages). Confirm rows render strictly from most recent effective activity descending, each displaying conversation title, latest visible preview (empty for 0-message DM), activity time/date, and unread count badge (hidden when `0`). Send a message from another user inside an older DM confirming it jumps live to the top with updated preview, timestamp, and incremented unread badge. Open and view that DM confirming the unread badge clears cleanly across active tabs of the viewer. Verify mixed DM+group ordering, system-notice previews, and cleared-DM empty previews through the clean integration seam without exposing synthetic groups in production.

**Acceptance Scenarios**:

1. **AC-2.1 (Unified list reorders live by most recent activity):** **Given** a user has both direct messages and groups in their sidebar, **When** a new message or group system notice occurs in an older conversation, **Then** that conversation moves instantaneously to the top of the unified list without requiring a reload (`INV-2`, `INV-3`, `INV-7`).
2. **AC-2.2 (Sidebar row displays essential summary information):** **Given** a conversation appears in the unified sidebar, **When** the user scans the list, **Then** each row displays the conversation title (other person's display name for a DM, or group name), a short preview of the latest visible message or system notice, the time or date of latest activity, and an unread count badge whenever unread messages exist (`INV-3`, `INV-6`, `INV-8`).
3. **AC-2.3 (Cleared direct message hides old preview):** **Given** a user cleared a direct message and no new messages have been exchanged since, **When** the user checks that direct message in their sidebar, **Then** no cleared message text appears in its preview (`INV-3`, `INV-7`). *(Delivered end-to-end when `005-dm-hide-and-clear` lands; empty-preview rendering contract verified via integration seam in `004`.)*
4. **AC-2.4 (Read conversation hides the unread badge):** **Given** a conversation displays an unread count badge, **When** the user opens and views the unread messages, **Then** the unread count badge clears cleanly (`INV-2`, `INV-6`).

---

### User Story 3 - Filter conversations in the sidebar (Priority: P2)

*Source: `US-25` · 2 SP · Dependencies: `US-24`*

As a busy user, I want quick filters for All, Direct messages, Groups, and Unread above my conversation list, so that I can focus on exactly the conversations that need my attention.

**Why this priority**: Quick filters let users triage unread or categorized conversations rapidly once the unified sidebar is in place, while remaining cleanly decoupled from the live core.

**Independent Test**: With a mix of read and unread direct messages, switch among **All**, **Direct messages**, **Groups**, and **Unread**, confirming strictly matching rows appear in most-recent-activity order and **Groups** displays its honest friendly empty state in production (zero synthetic groups). Select **Unread** with zero unread conversations confirming the friendly all-caught-up empty state appears. While **Unread** is active, have another user send a message in a previously read DM confirming it appears live under **Unread**, then open and view it confirming it leaves **Unread** cleanly. Verify populated **Groups** filtering through the integration seam.

**Acceptance Scenarios**:

1. **AC-3.1 (Switching between All, Direct messages, Groups, and Unread):** **Given** a user has a mix of read and unread direct messages and groups, **When** they select **All**, **Direct messages**, **Groups**, or **Unread**, **Then** the sidebar displays strictly the conversations matching the chosen filter, still ordered by most recent activity (`INV-3`, `INV-4`, `INV-7`).
2. **AC-3.2 (Unread filter updates live as messages arrive or are read):** **Given** the user currently has the **Unread** filter selected, **When** a new message arrives in a previously read conversation, **Then** that conversation appears live under **Unread**, **And** once the user reads that conversation, it leaves the **Unread** filtered list cleanly (`INV-2`, `INV-4`, `INV-6`).
3. **AC-3.3 (Empty state when a filter has no matches):** **Given** a user has zero unread conversations, **When** they select the **Unread** filter, **Then** a friendly empty state tells them they are all caught up (`INV-4`).

---

### User Story 4 - Search existing conversations and registered users from the sidebar (Priority: P2)

*Source: `US-26` · 3 SP · Dependencies: `US-10` (`003-direct-messages-and-text-core`), `US-24`*

As a user, I want a single search bar in my sidebar that finds both my existing conversations and registered people, so that I can jump into an existing chat or start a new one without switching screens.

**Why this priority**: Combining existing conversation lookup and open directory discovery in one sidebar bar replaces the directory-only input from `003` with the unified navigation experience expected across desktop and mobile.

**Independent Test**: With an existing DM partner named `"Diana"` (and group `"Design Team"` via seam) plus another registered user `"Derek"` with no DM yet, type `"de"` or `"d"` into the sidebar search confirming matching existing conversations and matching directory users appear in clearly labeled sections with zero message-body matches. Verify a person who already has a visible DM appears strictly under existing conversations and is omitted from directory users (deduplicated). Activate the **Groups** filter, type a search phrase, and clear the search box confirming the **Groups** filtered list restores smoothly. Search an unmatched phrase confirming a friendly no-results empty state appears.

**Acceptance Scenarios**:

1. **AC-4.1 (Searching returns matching conversations and directory users):** **Given** a user has an existing group called `"Design Team"` and another registered user exists named `"Derek"`, **When** the user types `"de"` into the sidebar search, **Then** matching existing conversations and matching registered users are presented clearly in labeled sections (`INV-5`, `INV-7`). *(Group title matching verified via integration seam until `008-groups-creation-and-membership` lands.)*
2. **AC-4.2 (Clearing sidebar search restores the previous filtered list):** **Given** the user had the **Groups** filter active and typed a search phrase, **When** they clear the search box, **Then** the sidebar returns smoothly to the **Groups** filtered list (`INV-4`, `INV-5`).
3. **AC-4.3 (Friendly no-results message):** **Given** a user types a phrase matching neither any conversation nor any registered user, **When** the search completes, **Then** a clear empty state explains that no conversations or people matched the search (`INV-5`).

---

### User Story 5 - Navigate unread dividers and scroll history comfortably (Priority: P3)

*Source: `US-27` · 3 SP · Dependencies: `US-24`, `US-28` (`003-direct-messages-and-text-core`)*

As a user catching up on an active conversation, I want a clear marker showing where my unread messages start and steady scrolling when reading older history, so that I never lose my place.

**Why this priority**: Clear unread orientation and non-disruptive scroll behavior complete everyday reading comfort once live message delivery and unread tracking are already functional.

**Independent Test**: Have user A send 6 messages to user B while user B does not have that DM open. Open the DM as user B confirming a visible `"Unread messages"` divider appears directly above the first of those 6 unread messages, remains visible throughout the visit, and clears the sidebar unread badge once the unread messages are viewed; switch away or reload confirming the divider dismisses. With user B positioned near the bottom, send a new message confirming gentle auto-scroll and immediate read clearing. Scroll user B upward into older history and send two new messages confirming reading position stays stable without yanking, arriving messages remain unread, and a visible `"Jump to latest"` button appears; click `"Jump to latest"` confirming immediate scroll to the newest message, button dismissal, and unread clearing.

**Acceptance Scenarios**:

1. **AC-5.1 (Unread messages divider marks the first unread message):** **Given** a conversation has 6 unread messages waiting, **When** the user opens that conversation, **Then** a visible **"Unread messages"** divider appears directly above the first of those 6 unread messages, **And** the conversation's unread count badge clears once the unread messages are viewed (`INV-6`).
2. **AC-5.2 (Auto-scroll when already at the bottom):** **Given** a user is viewing the bottom (most recent end) of an open conversation, **When** a new message arrives, **Then** the new message scrolls gently into view automatically (`INV-6`).
3. **AC-5.3 (Reading position preserved when scrolled up):** **Given** a user has scrolled upward to read older messages in an open conversation, **When** one or more new messages arrive, **Then** the scroll position stays stable without yanking the user back to the bottom, **And** a visible **"Jump to latest"** button appears indicating new messages are waiting (`INV-6`).
4. **AC-5.4 (Clicking Jump to latest scrolls cleanly to the newest message):** **Given** the **"Jump to latest"** button is displayed because new messages arrived while scrolled up, **When** the user clicks or taps **"Jump to latest"**, **Then** the view scrolls immediately to the newest message at the bottom and hides the button (`INV-6`).

---

### Edge Cases

- **Incoming message at the bottom vs. scrolled upward reading older history:**
  - When the viewer is already near the bottom of an open DM, an incoming message scrolls gently into view automatically and is marked read immediately (`unread_count` stays `0`).
  - When the viewer has scrolled upward reading older history, one or more arriving messages keep the scroll position strictly stable without yanking the viewer downward, are **not** marked read yet (so unread count increments and reflects accurately), and display a visible `"Jump to latest"` button indicating new messages are waiting.
  - Clicking or tapping `"Jump to latest"` scrolls immediately to the newest message at the bottom, hides the button, and marks the newly viewed messages as read (clearing the unread badge live).
  - If the viewer scrolls back to the bottom manually while `"Jump to latest"` is visible, the button hides cleanly and the newly viewed messages are marked read.
  - If the viewer sends their own message while scrolled upward, any active `"Unread messages"` divider is dismissed and the view moves to the newly sent message at the bottom.
- **Same user signed into two simultaneous tabs or windows:** Sending a message from tab 1, or opening and viewing an unread DM in tab 1, updates the message feed (when open), unified sidebar ordering, preview, activity time/date, and unread count badge live in tab 2 without requiring a reload.
- **More unread messages than a single initial page (e.g., >50 unread messages):** When a user opens a conversation whose unread count exceeds a single initial history page, the `"Unread messages"` divider still marks the true first unread message accurately once that message is in view (without misplacing the divider at the top of the wrong page), and the unread badge clears consistently once the unread messages have been viewed rather than prematurely wiping unread status for unviewed messages.
- **Unread divider lifecycle during a visit:** Once rendered directly above the first unread message on conversation open, the `"Unread messages"` divider stays visible for the duration of that visit even as the unread count badge clears; it dismisses cleanly when switching to another conversation, returning to the mobile conversation list, reloading the page, or sending a message. Reopening a read conversation shows no `"Unread messages"` divider.
- **Combined sidebar search deduplication:**
  - If a registered user matches the search phrase and already has a **visible** DM with the signed-in user, that person appears **strictly** in the existing conversations section and is omitted from the directory users section (zero duplicate rows across sections).
  - If a registered user matches the search phrase and has **no visible** DM with the signed-in user (never chatted, or an empty 0-message DM opened solely by the other user per `003` `INV-3`), they appear in the directory users section.
  - Matching occurs strictly against conversation titles (DM partner `display_name` / `@username`, or group name via seam) and registered directory users—never against message bodies inside any conversation.
- **Sidebar search input boundaries (continuity with `003` `INV-2`):**
  - Empty (`""`), whitespace-only (`"   "`, `"\t"`), or lone `"@"` input exits search mode and restores the active quick filter list without dumping all registered users.
  - Single-character valid queries (e.g., `"m"` or `"@m"`) return matching existing conversations and deduplicated directory users up to the bounded cap.
  - Leading `"@"` matches usernames case-insensitively (for both existing DM partners' usernames and directory users) while preserving original stored casing.
  - Mixed casing matches conversation titles, `display_name`, and `username` case-insensitively.
  - Literal special characters (`%`, `_`, `\`, `*`, `.`, `+`, `?`, `[`, `(`, `^`, `$`) are treated strictly as literal characters rather than wildcards.
  - A query matching only the signed-in user excludes self and displays the combined no-results empty state.
  - A query matching neither any conversation nor any registered user displays a clear empty state explaining that no conversations or people matched the search.
  - A query matching only existing conversations (zero new directory users) or only directory users (zero existing conversations) displays only the populated section(s) cleanly without confusing empty duplicate sub-headers.
- **Clearing sidebar search restores the exact prior filter:** Clearing the search box—whether via a clear button, deleting characters back to empty/whitespace, or selecting a result—when **Direct messages**, **Groups**, or **Unread** was active restores that exact filtered list smoothly rather than resetting silently to **All**.
- **Empty newly opened DM continuity (`003` `INV-3`):**
  - When user A starts a brand-new DM with user B (`0` messages), the DM appears in user A's sidebar ordered by `created_at`, showing an empty preview, creation time/date, and zero unread badge; it remains absent from user B's sidebar until the first message is sent.
  - When user A sends the first message, the DM updates live in user A's sidebar (latest preview, latest activity timestamp, top position, unread count `0`) and appears live at the top of user B's sidebar (latest preview, latest activity timestamp, unread count `1`).
  - Under **Unread**, an empty DM (`0` unread) does not appear; under **Direct messages** and **All**, it does appear for user A.
- **Deterministic tie-breaking on identical activity timestamps:** When two conversations share the exact same `effective_activity_at` timestamp, ordering uses a deterministic tie-breaker so rows never flicker or reorder randomly across reloads or live refreshes.
- **Transient disconnect vs. revoked/expired session:**
  - On a brief transient disconnect of the live update channel, the application reconnects automatically in the background without requiring a manual reload (no offline banner or `"Not sent"` queue is shown in `004`; those belong to `012-offline-recovery`).
  - When a user's session is signed out, expired due to inactivity, or globally revoked by a password reset (`001` `INV-6`), active live delivery terminates immediately with zero subsequent messages, previews, unread counts, or conversation metadata delivered to that session, and protected views redirect to sign-in (`INV-1`).
- **Live arrival in a conversation with a non-participant / unauthorized access attempt:** Attempts to subscribe to live updates, retrieve sidebar entries, search, or mutate read state for a conversation the user does not participate in (or without an active session) are rejected authoritatively with zero leakage of messages, previews, unread counts, or conversation existence.
- **Display-name update propagation (`001` `US-04`):** Updating a user's `display_name` (preserving consecutive internal spaces, keeping immutable `@username` original casing) reflects consistently in unified sidebar rows, combined search results, and live-arriving messages (including sender labels in reusable group views).
- **Responsive layout, touch targets, and `Escape` guard (`002` `INV-2`/`INV-6`):**
  - On desktop split view and mobile single-pane view down to `320px` width, quick filter controls, sidebar search, clear button, conversation rows (with preview, timestamp, and unread badge), `"Unread messages"` divider, and `"Jump to latest"` button render with zero horizontal overflow, clean text truncation, and touch targets of at least `44x44px` on interactive controls.
  - Pressing `Escape` while keyboard focus is inside the sidebar search input or message composer never deselects the active conversation (`002` `INV-6`).
  - On mobile, opening a conversation from the filtered sidebar or combined search switches cleanly to the single-pane conversation view with focus moved to the title heading; activating `←` Back returns directly to the sidebar list preserving the active quick filter with focus restored.
- **Rate-limiting boundary (`001`/`003` continuity):** Rapid repeated bursts against combined sidebar search or read-state updates trigger temporary throttling with a clear, neutral retry-later notice where user-visible without exposing private data or breaking active reading position.
- **Cross-sprint seam cases (verified without synthetic production data):**
  - Cleared DM empty preview (`US-24` AC-3 / `005`): row displays title and timestamp with empty preview and zero cleared text until a new message arrives.
  - Group rows, **Groups** filter populated state, and group title search (`008`): groups appear unified alongside DMs, sort by latest message or system notice, show system-notice preview, and filter cleanly under **Groups**.
  - Live edit, deletion, and quoted-preview updates (`US-35` AC-2 / `007`): message body updates with `"Edited"` or `"This message was deleted"`, affected quoted previews update live, and sidebar preview updates if the affected message is the latest visible item.
  - Group governance, role changes, departures, and read-only transition (`US-35` AC-3 / `008`–`009`): header, member list, centered system notice, sidebar ordering/preview, and read-only composer state update live for everyone affected.

---

## Requirements *(mandatory)*

### Mathematical & Business Invariants

- **INV-1 (Authenticated Access, Participant Isolation & Session Termination on Live Delivery — continuity with `001` `INV-11`, `002` `INV-1`, `003` `INV-1`):** For any live update subscription, unified sidebar retrieval, combined sidebar search, or unread/read-state mutation request `r`, `has_active_session(r) == false => delivered_live_events(r) == ∅ ∧ exposed_sidebar_data(r) == ∅ ∧ exposed_search_data(r) == ∅ ∧ read_state_mutated(r) == false ∧ redirect(r) == sign_in`. For every authenticated user `u` and conversation `c`, `u` may receive live events, sidebar rows, previews, unread counts, search matches, or mutate read state for `c` **if and only if** `u` is an authorized participant of `c` (`existence_leakage == 0`). When a session is revoked or expires, live delivery for that session terminates immediately (`post_revocation_events == 0`).
- **INV-2 (Live Multi-Session Delivery & Basic Reconnection Boundary):** When a message is persisted (or a seam event such as edit, delete, quoted-preview update, or group governance change occurs) in conversation `c`, the event is delivered instantaneously without manual reload to **all** active, non-revoked sessions/tabs of every authorized participant of `c`—including multiple open tabs of the same user for new messages, sidebar reordering, previews, and unread-badge clearing (`active_sessions_notified == all_active_authorized_sessions`). On transient disconnects, the application performs transparent basic automatic reconnection without requiring a page reload. Visible offline banners, `"Not sent"`/`"Retry"` local queues, full offline cursor catch-up (`012`), and cross-feature multi-device hardening (`011`) are strictly out of scope for `004`.
- **INV-3 (Unified Activity-Sorted Sidebar, Row Summary & Empty-DM Continuity — continuity with `003` `INV-3`):** All visible conversations (DMs in production during `004`, plus groups via seam for `008`) appear in one unified list ordered strictly by descending `effective_activity_at = last_message_at ?? created_at` (server-recorded authoritative UTC), with a deterministic tie-breaker when timestamps match. Every row displays: (a) title (`display_name` of partner for DM, or group name), (b) concise preview of latest visible message or system notice (empty when `message_count == 0` or after a DM clear with no new messages via `005` seam), (c) activity time or date in consistent 24-hour local format derived from `effective_activity_at`, and (d) unread count badge iff `unread_count > 0`. Newly opened empty DMs (`message_count == 0`) remain visible strictly to the initiating user (`003` `INV-3`) ordered by `created_at` with empty preview, creation time/date, and `unread_count == 0`; upon the first message sent, `last_message_at` updates to that message's UTC `created_at`, preview and timestamp update, and the DM moves live to the top of both participants' sidebars (`unread_count == 0` for sender, `unread_count == 1` for recipient unless viewing the bottom live).
- **INV-4 (Live Quick Filters & Honest Empty States):** Let `F in {All, Direct messages, Groups, Unread}` denote the active quick filter over the viewer's visible unified list `L`. The displayed list `L_F` equals strictly `{c in L | matches(c, F)}`, preserving `INV-3` activity descending order:
  - `All`: every visible conversation.
  - `Direct messages`: strictly visible 1-on-1 DMs.
  - `Groups`: strictly visible groups (in production during `004`, `L_Groups == ∅` with an honest friendly empty state and zero synthetic groups).
  - `Unread`: strictly visible conversations with `unread_count > 0`, updating live as arriving messages raise `unread_count` from `0` to `>= 1` and as viewing unread messages resets `unread_count` to `0`.
  When `L_F == ∅`, a friendly English empty state tailored to `F` is displayed (including an all-caught-up state for `Unread`).
- **INV-5 (Combined Sidebar Search, Deduplication & Zero Global Message Search — continuity with `003` `INV-2`):** Let `q = trim(q_raw)` be the sidebar search input.
  - When `q` is empty, whitespace-only, or lone `"@"`, search mode is inactive and the sidebar displays `L_F` for the remembered active filter `F`.
  - When active (`q_match = q[1:]` if single leading `@`, else `q`; `code_point_count(q_match) >= 1`), matching is case-insensitive literal substring matching (pattern/wildcard characters treated literally) against:
    - **Existing conversations section:** visible conversations whose title (DM partner `display_name` or `username`, or group name via seam) matches `q_match` (`@` prefix matches partner `username` only).
    - **Directory users section:** registered users `u` excluding self (`u.id != viewer.id`) matching `q_match` per `003` `INV-2` **AND** satisfying `not has_visible_dm(viewer, u)` (strict deduplication: any person already represented by a visible DM appears solely in existing conversations and is omitted from directory users).
  - Global message-body search across conversations is strictly prohibited (`global_message_body_matches == 0`).
  - Both sections use bounded deterministic ordering. When both sections are empty, a single friendly English no-results empty state is shown. Clearing the search box restores `L_F` for the exact previously active filter `F`.
- **INV-6 (Unread Count, `"Unread messages"` Divider & Reading Stability):**
  - For every visible conversation `c` and viewer `v`, `unread_count(c, v) >= 0` and the viewer's own sent messages never increment `unread_count(c, v)`. Badge visibility is strictly `badge_visible(c, v) <=> unread_count(c, v) > 0`.
  - Opening a conversation `c` with `k = unread_count(c, v) > 0` places a single visible `"Unread messages"` divider directly above the first unread message (including when `k` exceeds a single initial history page). That divider stays visible for the duration of the visit and dismisses only when switching away, closing/returning to list, reloading, or sending a message. Once the unread messages are viewed, `unread_count(c, v)` transitions to `0` and the badge clears live across active tabs of `v`.
  - While `c` is open and a new message from another participant arrives:
    - If `viewer_near_bottom(c) == true`: the message scrolls gently into view automatically and is marked read (`unread_count(c, v) == 0`).
    - If `viewer_near_bottom(c) == false` (scrolled upward reading older history): `scroll_position_after == scroll_position_before` (no viewport yanking), the arriving message is **not** marked read yet (`unread_count` increments accurately), and a visible `"Jump to latest"` button appears indicating new messages are waiting.
    - Activating `"Jump to latest"` scrolls immediately to the newest message at the bottom, hides the button, and marks newly viewed messages read (`unread_count(c, v) == 0`).
- **INV-7 (Cross-Sprint Seam & Strict Text-Only Compliance — Constitution Principle I, `002` `INV-5`, `003` `INV-6`/`INV-7`):** End-to-end production behavior in `004` operates strictly on real persisted DMs. The live update event contract and unified sidebar/preview/filter/search seams MUST remain extensible and verifiable via clean integration seams (without synthetic production data) for: cleared-DM empty previews (`005`), live edits/deletions/quoted-preview updates (`007`), and group rows/governance updates/system notices/read-only transitions (`008`/`009`). Prohibited media and out-of-scope controls remain strictly absent (`prohibited_controls == 0 ∧ synthetic_production_groups == 0`).
- **INV-8 (Responsive Shell Continuity, Identity Propagation, WCAG 2.2 AA & Rate Limiting — `001` `INV-1`/`INV-2`, `002` `INV-2`/`INV-3`/`INV-6`, `003` `INV-8`/`INV-9`, Constitution Principle II):** Updated `display_name` values (preserving consecutive internal spaces, truncating cleanly) and original-casing immutable `@username` values propagate consistently to sidebar rows, combined search results, and live-arriving messages. Across desktop split view and mobile single-pane view down to `320px` width: `horizontal_overflow == 0`, `touch_target(primary_controls) >= 44x44px`, `text_contrast >= 4.5:1`, visible focus indicators, keyboard operability, `Escape` inside sidebar search or composer never deselects the active conversation, and `ui_language == English` preserving exact upstream literals (`"All"`, `"Direct messages"`, `"Groups"`, `"Unread"`, `"Unread messages"`, `"Jump to latest"`, `"Edited"`, `"This message was deleted"`). Combined sidebar search and read-state mutations enforce observable rate limiting with clear neutral retry-later notices (numeric thresholds deferred to `/speckit-plan`).

---

### Functional Requirements

#### Authentication, Isolation & Live Update Foundation (`US-35`)

- **FR-001**: The system MUST require an active, non-revoked authenticated session for live update delivery, unified sidebar retrieval, combined sidebar search, and unread/read-state mutations, exposing zero messages, previews, unread counts, search results, or conversation existence to unauthenticated, expired, revoked, or non-participant sessions. *(Covers AC-1.1, INV-1)*
- **FR-002**: When a session is signed out, expires due to inactivity, or is revoked (such as after a password reset), the system MUST immediately terminate live update delivery for that session with zero subsequent events delivered. *(Covers INV-1)*
- **FR-003**: When a participant sends a new message in a direct message (or shared group via seam), the system MUST deliver that message instantaneously without reload to all active sessions/tabs of every authorized participant—rendering it immediately inside any open view of that conversation and reordering that conversation to the top of every affected participant's sidebar. *(Covers AC-1.1, AC-2.1, INV-2, INV-3)*
- **FR-004**: The system MUST provide an extensible live update contract (verified via integration seam during `004` without synthetic production data or unbuilt UI controls) capable of delivering live message edits (`"Edited"` label), deletions (`"This message was deleted"` placeholder), and affected quoted-preview updates without reloading when `007-message-actions-and-search` lands. *(Covers AC-1.2, INV-2, INV-7)*
- **FR-005**: The system MUST provide an extensible live update contract (verified via integration seam during `004` without synthetic production groups) capable of delivering live group governance updates—rename, member addition, member removal, Admin promotion/demotion, and voluntary departure—updating the header, member list, centered system notice, sidebar ordering/preview, and read-only state for departing members when `008` and `009` land. *(Covers AC-1.3, INV-2, INV-7)*
- **FR-006**: On a transient disconnect of the live update channel, the system MUST perform transparent basic automatic reconnection without requiring a manual page reload, while deferring visible offline banners, `"Not sent"`/`"Retry"` local queues, and complex offline catch-up recovery to `012-offline-recovery`. *(Covers INV-2)*

#### Unified Live-Sorted Sidebar & Unread Tracking (`US-24`)

- **FR-007**: The system MUST display all visible conversations (real DMs in production during `004`, plus groups via seam for `008`) in one unified sidebar list ordered strictly by descending `effective_activity_at` (`last_message_at ?? created_at` in authoritative server UTC) with a deterministic tie-breaker when timestamps match. *(Covers AC-2.1, INV-3, INV-7)*
- **FR-008**: When a new message (or group system notice via seam) occurs in an older conversation, that conversation MUST move instantaneously to the top of the unified sidebar list without reloading, across all active tabs of each affected participant. *(Covers AC-1.1, AC-2.1, INV-2, INV-3)*
- **FR-009**: Each sidebar conversation row MUST display: (a) the conversation title (other participant's authoritative `display_name` for a DM, or group name), (b) a concise preview of the latest visible message or system notice (empty for a 0-message DM or cleared DM with no new messages), (c) the time or date of latest activity in consistent 24-hour local format derived from `effective_activity_at`, and (d) an unread count badge whenever `unread_count > 0` (hidden when `unread_count == 0`). *(Covers AC-2.2, AC-2.3, AC-2.4, INV-3, INV-6, INV-8)*
- **FR-010**: Newly opened empty direct messages (`0` messages, continuity with `003` `INV-3`) MUST appear only in the initiating user's sidebar ordered by `created_at`, displaying an empty preview, creation time/date, and zero unread badge; once the first message is sent, the row MUST update live with that message's preview and timestamp, move to the top of the sender's sidebar (unread count `0`), and appear live at the top of the recipient's sidebar (unread count `1` unless viewed live at the bottom). *(Covers AC-1.1, AC-2.1, AC-2.2, INV-3, INV-6)*
- **FR-011**: The unified sidebar preview seam MUST suppress cleared message text so that a cleared DM with no subsequent messages shows an empty preview (verified via integration seam in `004` and end-to-end when `005-dm-hide-and-clear` lands). *(Covers AC-2.3, INV-3, INV-7)*
- **FR-012**: Unread counts MUST never be negative and MUST never count the viewer's own sent messages. Opening and viewing a conversation's unread messages MUST clear its unread count badge cleanly and reflect that cleared badge live across all other active tabs of the same user. *(Covers AC-2.4, INV-2, INV-6)*

#### Live Quick Filters (`US-25`)

- **FR-013**: Above the unified conversation list, the sidebar MUST provide four interactive quick filters with the exact English labels: **All**, **Direct messages**, **Groups**, and **Unread**. *(Covers AC-3.1, INV-4, INV-8)*
- **FR-014**: Selecting **All**, **Direct messages**, **Groups**, or **Unread** MUST display strictly the visible conversations matching that filter, maintaining descending most-recent-activity order (`INV-3`). *(Covers AC-3.1, INV-3, INV-4)*
- **FR-015**: While **Unread** is selected, a previously read conversation receiving a new incoming message MUST appear live in the **Unread** list, and once the user opens and views its unread messages, it MUST leave the **Unread** list cleanly (including across other active tabs of the same user). *(Covers AC-3.2, INV-2, INV-4, INV-6)*
- **FR-016**: When any selected filter matches zero conversations, the sidebar MUST display a calm, friendly English empty state explaining the empty result—telling users they are all caught up when **Unread** has zero matches, and showing an honest empty state for **Groups** during `004` with zero synthetic groups. *(Covers AC-3.3, INV-4, INV-7)*

#### Combined Sidebar Search (`US-26`)

- **FR-017**: The sidebar MUST provide a single combined search bar replacing the directory-only search input from `003`, allowing users to find both existing visible conversations (by conversation title: DM partner `display_name` / `@username`, or group name via seam) and registered users from the open directory without leaving the main view. *(Covers AC-4.1, INV-5, INV-7)*
- **FR-018**: Sidebar search MUST perform case-insensitive literal substring matching (supporting an optional single leading `@` to search usernames specifically and treating special characters such as `%`, `_`, `\`, and `*` literally), MUST exclude the signed-in user from selectable directory targets, MUST cap results in deterministic order, and MUST strictly never search message bodies globally across conversations. *(Covers AC-4.1, INV-5)*
- **FR-019**: Active sidebar search results MUST be presented in clearly labeled sections distinguishing existing conversations from directory users (omitting an empty section when only one section has matches), and MUST deduplicate results so any registered user who already has a visible DM with the signed-in user appears strictly under existing conversations and is omitted from directory users. *(Covers AC-4.1, INV-5)*
- **FR-020**: When the sidebar search input is empty, whitespace-only, or contains only a lone `"@"`, the system MUST exit search mode without dumping all registered users and MUST restore the previously active quick filter list smoothly (for example, returning directly to **Groups**, **Direct messages**, or **Unread**). *(Covers AC-4.2, INV-4, INV-5)*
- **FR-021**: Selecting a conversation or directory user from sidebar search MUST clear the search box (restoring the previously active filter behind the scenes on the sidebar) and open that conversation cleanly. *(Covers AC-4.2, INV-5, INV-8)*
- **FR-022**: When a sidebar search matches neither any existing conversation nor any selectable registered user (including self-only matches), the sidebar MUST display a clear, friendly English empty state explaining that no conversations or people matched the search. *(Covers AC-4.3, INV-5)*

#### Unread Divider & Stable Scroll Navigation (`US-27`)

- **FR-023**: When a user opens a conversation that has one or more unread messages (including when the unread count exceeds a single initial history page), the conversation feed MUST display a visible **"Unread messages"** divider directly above the first unread message. *(Covers AC-5.1, INV-6)*
- **FR-024**: Once shown during a conversation visit, the **"Unread messages"** divider MUST remain visible for the duration of that visit even after the unread count badge clears once the unread messages are viewed, and MUST dismiss cleanly when switching to another conversation, returning to the list, reloading the page, or sending a message. *(Covers AC-5.1, INV-6)*
- **FR-025**: When a user is viewing near the bottom (most recent end) of an open conversation and a new message arrives, the feed MUST scroll the new message gently into view automatically and mark it read immediately so the unread badge remains hidden. *(Covers AC-5.2, INV-6)*
- **FR-026**: When a user has scrolled upward to read older messages in an open conversation and one or more new messages arrive, the feed MUST preserve the current scroll position stably without yanking the user back to the bottom, MUST NOT mark those arriving messages read yet (allowing unread counts to reflect them accurately), and MUST display a visible **"Jump to latest"** button indicating new messages are waiting. *(Covers AC-5.3, INV-6)*
- **FR-027**: When the user clicks or taps **"Jump to latest"** (or scrolls back to the bottom manually), the view MUST scroll immediately to the newest message at the bottom, hide the button, and mark the newly viewed messages as read (clearing the unread count badge live). *(Covers AC-5.4, INV-6)*
- **FR-028**: When the viewer sends their own message while scrolled upward reading older history, the system MUST dismiss any active **"Unread messages"** divider and bring the newly sent message into view at the bottom. *(Covers INV-6)*

#### Cross-Sprint Seam, Identity, Accessibility, Scope & Rate Limiting

- **FR-029**: Authoritative `display_name` updates (`001` `US-04`, preserving consecutive internal spaces and truncating cleanly) and original-casing immutable `@username` values MUST display consistently across unified sidebar rows, combined search results, and live-arriving messages (including sender labels in reusable group views). *(Covers AC-2.2, AC-4.1, INV-8)*
- **FR-030**: The sidebar, live update delivery, and conversation reading flows MUST integrate cleanly with `002-responsive-app-shell` (desktop split view, mobile single-pane view with focus moved to the title heading on open and restored on `←` Back, active filter preserved on mobile Back), and pressing `Escape` while focus is inside the sidebar search input or message composer MUST NOT deselect the active conversation (`002` `INV-6`). *(Covers INV-8)*
- **FR-031**: All new controls introduced by this specification (quick filters, sidebar search bar and clear control, conversation rows, unread badge, `"Unread messages"` divider, and `"Jump to latest"` button) MUST satisfy WCAG 2.2 AA standards—keyboard operability, visible focus indicators, contrast at least 4.5:1, touch targets at least 44x44px on primary interactive controls, semantic labels/live announcements where appropriate, zero horizontal overflow down to `320px` width—and MUST use 100% English copy preserving exact upstream literals (`"All"`, `"Direct messages"`, `"Groups"`, `"Unread"`, `"Unread messages"`, `"Jump to latest"`, `"Edited"`, `"This message was deleted"`). *(Covers INV-8)*
- **FR-032**: Combined sidebar search and read-state mutations MUST enforce observable rate limiting, returning a clear, neutral retry-later notice when throttled without leaking private data or disrupting the user's current reading position. *(Covers INV-8)*
- **FR-033**: Production screens MUST contain zero synthetic groups and zero prohibited or out-of-scope controls (Constitution Principle I); future-sprint live events, cleared-DM previews, and group sidebar/filter/search variants MUST remain cleanly verifiable through integration seams without altering production scope. *(Covers INV-7)*

---

### Key Entities *(conceptual only — no storage or implementation details)*

- **Conversation Summary**: Unified sidebar projection of a visible conversation (DM in production during `004`, or group via seam for `008`) for a specific viewer.
  - Attributes: unique conversation identifier, conversation type (`direct_message` or future `group`), display title (partner `display_name` for DM, or group name), optional partner `username` (for `@` matching on DMs), `created_at` (UTC), `last_message_at` (nullable UTC), `effective_activity_at` (`last_message_at ?? created_at` descending sort key), latest visible preview text (empty for 0-message or cleared DMs), `unread_count` (non-negative integer), visibility state for viewer.
  - Relationships: belongs to one viewer's unified sidebar; derived from **Direct Message Conversation** (`003`) or future group conversation (`008`).
- **Read Marker (Per-Viewer Reading Progress)**: Represents how far a specific participant has read inside a specific conversation.
  - Attributes: last-read message boundary / timestamp (authoritative UTC), derived `unread_count` (`>= 0`, never counting the viewer's own messages), visit-scoped `first_unread_message_id` (nullable anchor for the `"Unread messages"` divider during an active conversation visit).
  - Relationships: uniquely associated with one `(viewer, conversation)` pair; advances automatically when viewing near the bottom or activating `"Jump to latest"`, and propagates cleared unread badges live to all active tabs of that viewer.
- **Live Update Event**: Logical real-time notification pushed to authorized active sessions without reloading.
  - Categories: `message_created` (active end-to-end for DMs in `004`), plus extensible seam contracts for `message_edited`, `message_deleted` (updating referencing quoted previews and sidebar previews in `007`), `group_updated` / membership/governance/system-notice events (`008`/`009`), and `read_state_updated` (syncing unread-badge clearing across the viewer's active tabs).
  - Relationships: targeted exclusively to active, non-revoked sessions of authorized participants of the affected conversation.
- **Sidebar Filter State**: Represents the viewer's currently chosen quick filter in the sidebar.
  - Values: `All`, `Direct messages`, `Groups`, `Unread`.
  - Relationships: remembered while combined sidebar search is active and restored automatically once search is cleared.
- **Combined Sidebar Search Result**: Grouped search output returned for a non-empty sidebar query.
  - Sections: **Existing Conversations** (visible conversations matching title or DM partner username) and **Directory Users** (registered users excluding self and deduplicated against existing visible DMs).
  - Relationships: links each matching row to either opening the existing conversation or creating/reopening a DM (`003` `INV-3`).

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001 (Live message arrival & sidebar reordering):** 100% of new DM messages sent between active signed-in users appear instantaneously without reload inside the recipient's open conversation, reorder both participants' unified sidebars to the top live, and propagate across 100% of multiple simultaneous active tabs of the same user.
- **SC-002 (Session isolation & termination on live delivery):** 0% of live events, sidebar rows, previews, unread counts, or search results leak to unauthenticated, expired, revoked, or non-participant sessions; 100% of transient disconnects reconnect automatically without manual page reload.
- **SC-003 (Unified sidebar row accuracy & unread clearing):** 100% of sidebar rows appear in strict descending `effective_activity_at` order with deterministic tie-breaking, displaying accurate title, latest visible preview (empty for 0-message DMs and cleared DMs via seam), 24-hour activity time/date, and exact unread count badge (`0` hidden, `>0` shown) clearing cleanly across active tabs once unread messages are viewed.
- **SC-004 (Live quick filters & empty states):** 100% of **All**, **Direct messages**, **Groups**, and **Unread** selections display strictly matching conversations in most-recent-activity order, update **Unread** live when messages arrive or are viewed, and render friendly English empty states when zero matches exist (with 0 synthetic groups in production).
- **SC-005 (Combined sidebar search, deduplication & filter restoration):** 100% of non-empty sidebar searches return clearly labeled existing conversations and deduplicated directory users (0 duplicate rows for users with an existing visible DM, 0 global message-body matches, self excluded), display a friendly empty state on zero matches, and restore the exact previously active filter upon clearing.
- **SC-006 (Unread divider & scroll stability):** 100% of unread conversation opens place the visible `"Unread messages"` divider directly above the first unread message (including conversations with >50 unread messages), persist it for the duration of the visit until switching away, returning to list, reloading, or sending, and clear the unread badge once viewed; 100% of incoming messages while near the bottom auto-scroll gently and stay marked read; 100% of incoming messages while scrolled upward preserve reading position stably without yanking, keep arriving messages unread, display **"Jump to latest"**, and upon activation scroll immediately to the newest message while hiding the button and clearing unread.
- **SC-007 (Cross-sprint seams & scope purity):** 100% of extensible seam scenarios (cleared-DM empty preview for `005`, live edit/delete/quoted preview for `007`, and group rows/filter/search/governance/system notices for `008`/`009`) pass via integration seams with 0 synthetic production groups and 0 prohibited or out-of-scope controls.
- **SC-008 (Accessibility, responsiveness & language):** 0 horizontal overflow down to `320px` width, 100% WCAG 2.2 AA compliance (keyboard operability, visible focus, contrast >= 4.5:1, touch targets >= 44x44px, `Escape` inside sidebar search/composer never deselects active conversation, mobile single-pane focus movement/restoration), and 100% English UI copy preserving exact upstream literals (`"All"`, `"Direct messages"`, `"Groups"`, `"Unread"`, `"Unread messages"`, `"Jump to latest"`, `"Edited"`, `"This message was deleted"`).

---

## Assumptions

- **A-001 (Near-bottom scroll threshold deferred):** The exact distance threshold from the bottom of the conversation feed that qualifies as "already near the bottom" (for automatic gentle scrolling vs. preserving upward reading position) is deferred to `/speckit-plan`.
- **A-002 (Section heading microcopy in combined search):** Exact section heading labels inside combined sidebar search (for example, `"Conversations"` and `"People"`), exact friendly empty-state messages for each quick filter and zero-result search, and exact secondary wording accompanying **"Jump to latest"** (for example, showing a waiting-message count or `"New messages"` hint) may be refined during planning/implementation as long as they remain calm, clear, and 100% English.
- **A-003 (Sidebar preview formatting & truncation):** Multi-line message text in sidebar previews collapses line breaks into single spaces and truncates cleanly to fit one concise line without overflowing the row; exact character/width truncation is deferred to `/speckit-plan`.
- **A-004 (Reconnection backoff parameters deferred):** Exact reconnection delay, backoff intervals, and retry behavior for transient disconnects of the live update channel are deferred to `/speckit-plan`. Visible offline notices, `"Not sent"`/`"Retry"` local queues, and complex offline cursor catch-up belong to `012-offline-recovery`.
- **A-005 (Conversations with >50 unread messages):** When a conversation opens with more unread messages than fit on a single initial history page, the application preserves accurate unread divider placement and unread badge clearing without discarding unread status for unviewed messages; the exact initial page-loading strategy around the first unread anchor is deferred to `/speckit-plan`.
- **A-006 (Activity timestamp tie-breaking):** Exact secondary deterministic tie-breaker field used when two conversations share the identical `effective_activity_at` UTC timestamp is deferred to `/speckit-plan`.
- **A-007 (Sidebar search result caps & ordering):** Consistent with `003` `A-001`, exact numeric caps on matching existing conversations and directory users returned by combined sidebar search (and exact alphabetical tie-breaking fields) are deferred to `/speckit-plan`.
- **A-008 (Unread read-marking moment):** Opening a conversation whose unread messages fit within the visible bottom viewport marks those unread messages as read immediately once rendered/viewed. When unread messages extend above the initial viewport or arrive while the viewer is scrolled upward, messages are marked read only once viewed (or upon reaching the bottom / activating **"Jump to latest"**).
- **A-009 (Active filter behavior during combined search):** While the user has a non-empty sidebar search query, search spans all visible existing conversations (regardless of which quick filter was selected) plus deduplicated directory users, remembering the active quick filter so clearing the search bar restores that exact filter smoothly.
- **A-010 (Rate-limiting parameters deferred):** Consistent with `001` `A-008` and `003` `A-011`, exact numeric rate-limit thresholds and cooldown windows for combined sidebar search and read-state mutations are deferred to `/speckit-plan`.
- **A-011 (24-hour local time formatting continuity):** Consistent with `003` `A-002`, sidebar activity times/dates use consistent 24-hour format in the viewer's local timezone derived from authoritative UTC timestamps (for example, `14:05`, `"Yesterday"`, or `"21 December 2026"`).
- **A-012 (Exact live delivery wording):** "Instantaneously" means live push delivery without manual page refreshes or repeated user-triggered reloads under normal active network connectivity; exact measurable delivery-time thresholds are deferred to `/speckit-plan`.

---

## Out of Scope

The following capabilities are explicitly excluded from `004-realtime-sidebar-and-navigation`:

- **Per-user DM hiding and clearing actions** (`005-dm-hide-and-clear`; only the empty-preview sidebar seam is prepared in `004`).
- **Discreet blocking, blocked-users list management, unblocking, and blocked-DM isolation** (`006-blocking-and-privacy`).
- **15-minute message editing, 15-minute message deletion, quoted replies, and in-conversation search** (`007-message-actions-and-search`; only extensible live event readiness is prepared in `004`).
- **Real group creation, editing, membership management, roles, departures, read-only departed views, and persisted group system notices** (`008-groups-creation-and-membership` and `009-groups-governance-and-departures`; only the working **Groups** filter empty state and extensible unified sidebar/search/live-event seams exist in `004` with zero synthetic groups in production).
- **Online / `"Last seen"` presence, live typing indicators, and delivery/read receipts (`Sent` / `Delivered` / `Read` and group reader details)** (`010-presence-typing-and-receipts`).
- **Multi-device convergence hardening for future features (`005`–`010`)** (`011-persistence-and-multi-device-sync`).
- **Visible offline banner/notice, offline `"Not sent"` / `"Retry"` local message queue, and full offline cursor catch-up recovery** (`012-offline-recovery`).
- **All prohibited media and out-of-scope features from Constitution Principle I:** images, photos, graphics, files, documents, attachments, voice notes, audio clips, voice/video calls, stickers, animated GIFs, rich link previews (thumbnails, cards, titles, embedded players), emoji reactions, pinned messages, global message search across conversations, rich text formatting, self-chat, disappearing/self-destructing messages, reply threads, sub-channels, multi-channel communities, automated bots, polls, temporary status stories, and platform-wide administrative moderation, reporting, or analytics dashboards.
