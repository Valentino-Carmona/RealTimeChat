# Feature Specification: Presence, Typing Indicators, and Delivery/Read Receipts

**Feature Branch**: `010-presence-typing-and-receipts`  
**Created**: 2026-12-30  
**Status**: Draft  
**Input**: User stories `US-14`, `US-36`, `US-37`, and `US-38` (14 SP) from `docs/user-stories/03-discovery-and-direct-messages.md` and `docs/user-stories/07-realtime-signals-and-reliability.md` for RealTimeChat Sprint 8 (`010-presence-typing-and-receipts`), governed by `.specify/memory/constitution.md` (v1.1.0) and continuing `specs/001-accounts-and-sessions/spec.md` through `specs/009-groups-governance-and-departures/spec.md`.

---

## Clarifications

### Session 2026-12-30

- Note (repository evidence — 24-hour date/time formatting, single read cursor, and shared-group block continuity): Existing `003`–`009` conventions already establish 24-hour local date/time formatting (`HH:MM`, `"Today"`, `"Yesterday"`, `"21 December 2026, 14:05"`), the single chronological read cursor per `(conversation, viewer)` (`004` `INV-6`), and shared-group continuity under an active block (`008` `INV-7`: inside already-shared groups, typing indicators, delivery/read receipts, and group **Message details** continue operating normally between blocked users; bidirectional presence and typing suppression applies strictly to direct messages per `US-14` S4 and `US-36` S4).
- Q: How should a group message sender open **Message details** (including after the 15-minute edit/delete window has passed), and how should the panel be presented? → A: Option A — Add a permanent `"Message details"` item to the sender's message action menu (three-dots button on desktop / long-press on touch, available on own non-deleted group messages regardless of the 15-minute window), opening a slide-over drawer/sheet anchored to the right on desktop and full-width on mobile (matching the group details drawer).
- Q: Where inside the open conversation panel should the live typing indicator be displayed? → A: Dual placement simultaneously — (1) temporarily replace the conversation header subtitle (`"Online"` in DMs or `"N members"` in groups) with the live typing text (`"[Name] is typing..."`, `"[Name 1] and [Name 2] are typing..."`, `"Several people are typing..."`) while typing is active, AND (2) simultaneously render an ephemeral typing bubble at the bottom of the scrollable message feed (visible only when the user is at the bottom of the feed, never yanking scroll when reading older history). Stopping without sending restores the header subtitle and removes the ephemeral bubble; sending restores the header subtitle and replaces the ephemeral bubble in place with the sent message.
- Q: How should the `Sent`, `Delivered`, and `Read` receipt states be rendered visually on the sender's own message bubbles? → A: Option A — Render WhatsApp-style check icons (single check for `Sent`, muted double check for `Delivered`, accent-highlighted double check for `Read`) paired with an explicit accessible label and tooltip reading `"Sent"`, `"Delivered"`, or `"Read"`.
- Q: Since the partner profile popover already shows `@username` on header-title click while `US-14` Scenario 1 explicitly requires the DM header itself to show both the display name and unique username alongside `"Online"`, how should we resolve this discrepancy? → A: Option B — Keep `@username` visibly rendered in the DM header stacked as 3 visible lines (Line 1 `display_name`, Line 2 `"Online"` / `"Last seen ..."` — temporarily replaced by `"[Name] is typing..."` while typing and collapsing cleanly when blocked — and Line 3 `@username`), while also keeping `@username` shown inside the partner profile popover on header-title click, preserving 100% verbatim compliance with `US-14` Scenario 1 and existing `003`/`006` header expectations.
- Q: What should be displayed visually inside the ephemeral typing bubble at the bottom of the scrollable message feed (in both direct messages and groups)? → A: Option A — Render a compact left-aligned bubble with animated typing dots (`•••`) and accessible text `"[Name] is typing..."` in direct messages, and in groups show the compact typing text (`"[Name] is typing..."`, `"[Name 1] and [Name 2] are typing..."`, or `"Several people are typing..."`) alongside or above the animated typing dots.

---

## User Scenarios & Testing *(mandatory)*

Stories are ordered by criticality (`P1` critical MVP delivery and read receipts in direct messages and groups with per-member reader details, `P2` important live Online/Last seen presence in direct message headers, `P3` complementary live typing indicators in direct messages and groups). Each story preserves its upstream scope verbatim and can be verified independently.

### User Story 1 - Track delivery and read receipts in direct messages (Priority: P1)

*Source: `US-37` · 3 SP · Priority: High · Dependencies: `US-28` (`003-direct-messages-and-text-core`), `US-35` (`004-realtime-sidebar-and-navigation`)*

As a sender in a direct message, I want to see whether my message is Sent, Delivered, or Read, so that I know it arrived safely and whether the other person has seen it.

**Why this priority**: Progressive delivery and read feedback is the foundational trust signal in 1-on-1 messaging, confirming that messages are saved durably, reached the recipient's account, and were viewed—while also closing the `006-blocking-and-privacy` invariant that blocked sends stay fixed at `Sent`.

**Independent Test**: Sign in as user A and user B in an unblocked direct message. First, with user B offline (all sessions closed or signed out), send a message from user A verifying it displays `Sent` and holds at `Sent` while user B remains offline. Sign user B in (without opening the DM) verifying the message updates live on user A's screen to `Delivered` without reload. Have user B open and view the DM verifying the message updates live on user A's screen to `Read` without reload and never regresses backward. Next, have user A block user B (`US-06`) and have user B attempt to send a DM verifying it stays fixed at `Sent` forever (never becoming `Delivered` or `Read`, even after user A later unblocks user B).

**Acceptance Scenarios**:

1. **AC-1.1 (Full progression from Sent to Delivered to Read — `US-37` S1):** **Given** user A sends a direct message to user B while no block is active, **When** the message is saved safely, **Then** user A sees the status **Sent** on that message, **And** once the message reaches user B's account/device, the status updates live to **Delivered**, **And** once user B opens and views the conversation, the status updates live to **Read** (`INV-1`, `INV-6`, `INV-9`).
2. **AC-1.2 (Recipient offline holds message at Sent until reached — `US-37` S2):** **Given** user B is currently offline, **When** user A sends a direct message to user B, **Then** the message shows **Sent** until it reaches user B upon reconnection, at which point it updates to **Delivered** (and **Read** once viewed) (`INV-1`, `INV-6`, `INV-9`).

---

### User Story 2 - Track delivery and read receipts with reader details in groups (Priority: P1)

*Source: `US-38` · 5 SP · Priority: High · Dependencies: `US-15` (`008-groups-creation-and-membership`), `US-28` (`003-direct-messages-and-text-core`), `US-35` (`004-realtime-sidebar-and-navigation`)*

As a sender in a group conversation, I want to see when my message is Sent, Delivered, or Read by all active members—and inspect exactly who read it and when—so that I know my group updates have been seen.

**Why this priority**: Group delivery and read receipts complete the symmetric receipt model across multi-person conversations, enforcing strict active-member eligibility, live departure/removal recalculation (`009-groups-governance-and-departures`), and per-member reader auditability via **message details**.

**Independent Test**: In a group with active members user A, user B, and user C, send a message from user A while user B and user C are online (not viewing the group) verifying it progresses from `Sent` to `Delivered`. Have only user B open and view the group verifying user A's message remains `Delivered` (not yet `Read`). Open **message details** on user A's message verifying user B is listed as having read the message with the exact local 24-hour date and time while user C is listed under active members who have not yet read it. Next, test both paths to `Read`: (a) have user C view the conversation verifying the message updates live to `Read` and **message details** moves user C into the readers list with exact date/time; and (b) on a second message read by user B but not user C, have user C leave or be removed (`009`) verifying the status immediately recalculates live to `Read` and user C is excluded from **message details**. Also verify that a new member user D added after the message was sent is excluded from its receipt calculation and unread list, and that a message sent in a 1-member group (0 other eligible active members) remains at `Sent`.

**Acceptance Scenarios**:

1. **AC-2.1 (Group message transitions to Read only after all active members view it — `US-38` S1):** **Given** user A sends a message to a group with active members user B and user C, **When** only user B has viewed the conversation, **Then** user A's message remains **Delivered** (not yet **Read**), **And** once user C also views the conversation, the status updates live to **Read** (`INV-1`, `INV-6`, `INV-7`, `INV-9`).
2. **AC-2.2 (Departed or removed members are excluded from Read calculation — `US-38` S2):** **Given** user A sent a message to a group with active members user B and user C, **And** user B has already read the message while user C has not, **When** user C leaves or is removed from the group, **Then** all remaining active members have now read the message, so its status transitions cleanly to **Read** (`INV-7`, `INV-9`).
3. **AC-2.3 (Inspecting reader details for a group message — `US-38` S3):** **Given** user A sent a message inside a group, **When** user A opens **message details** on that message, **Then** they see which active members have read the message along with the exact date and time each person read it, **And** which active members have not yet read it (`INV-1`, `INV-7`, `INV-8`, `INV-9`).

---

### User Story 3 - View direct message header and participant presence (Priority: P2)

*Source: `US-14` · 3 SP · Priority: Medium · Dependencies: `US-11` (`003-direct-messages-and-text-core`), `US-06` (`006-blocking-and-privacy`)*

As a user in a direct message, I want to see the other person's name and whether they are currently online or when they were last seen, so that I know whether they might respond right away.

**Why this priority**: Live presence in direct message headers gives participants immediate awareness of availability without cluttering groups or the sidebar, and closes the `US-06` Scenario 3 privacy checkpoint for bidirectional hiding under a block.

**Independent Test**: With no block between user A and user B, sign user B in across two active sessions and open the DM as user A verifying the DM header shows user B's authoritative display name, immutable `@username`, and `"Online"`. Close one of user B's sessions verifying user A still sees `"Online"`. Close or sign out user B's last active session verifying user A's DM header updates promptly without reload to `"Last seen"` followed by user B's last-activity date and time in 24-hour local format. Sign user B back in verifying the header updates live back to `"Online"`. Finally, have user A block user B (`US-06`) verifying neither user A nor user B sees `"Online"` or `"Last seen"` in their DM header (updating live when blocked while open, and restoring live upon unblock when no reverse block exists).

**Acceptance Scenarios**:

1. **AC-3.1 (Showing Online status while the other person is active — `US-14` S1):** **Given** no block exists between user A and user B, **And** user B is currently signed in and active on RealTimeChat, **When** user A opens their direct message with user B, **Then** the conversation header shows user B's display name and unique username, **And** displays `"Online"` (`INV-1`, `INV-2`, `INV-3`, `INV-9`).
2. **AC-3.2 (Showing Last seen date and time when offline — `US-14` S2):** **Given** no block exists between user A and user B, **And** user B is currently offline, **When** user A opens their direct message with user B, **Then** the conversation header displays `"Last seen"` followed by the date and time of user B's last activity (`INV-1`, `INV-2`, `INV-3`, `INV-9`).
3. **AC-3.3 (Live transition between Online and Last seen — `US-14` S3):** **Given** user A is viewing their direct message with user B while user B is online, **When** user B goes offline or signs out, **Then** the header status updates promptly to show `"Last seen"` without requiring user A to reload (`INV-2`, `INV-9`).
4. **AC-3.4 (Presence hidden whenever a block exists — `US-14` S4):** **Given** either user A has blocked user B or user B has blocked user A, **When** either user views the direct message header, **Then** neither `"Online"` nor `"Last seen"` is displayed (`INV-3`).

---

### User Story 4 - See live typing indicators in direct messages and groups (Priority: P3)

*Source: `US-36` · 3 SP · Priority: Medium · Dependencies: `US-11` (`003-direct-messages-and-text-core`), `US-15` (`008-groups-creation-and-membership`), `US-06` (`006-blocking-and-privacy`)*

As a participant in a conversation, I want to see when someone else is actively typing a message, so that I know a reply is on the way.

**Why this priority**: Live typing indicators provide lightweight conversational flow feedback in both direct messages and groups, complement presence and receipts, and complete the `US-06` Scenario 3 bidirectional block-hiding checkpoint.

**Independent Test**: First, in an unblocked DM between Alex (user A) and user B, have Alex begin typing verifying user B sees `"Alex is typing..."` live inside the DM (while Alex does not see their own typing indicator) and that it disappears promptly when Alex sends the message, clears the draft, or pauses typing. Have user A block user B verifying typing by either user in the blocked DM shows zero typing indicator to the other user. Second, inside an active group with 4 members, have 1 member type verifying others see `"[Name] is typing..."`, have 2 members type simultaneously verifying others see `"[Name 1] and [Name 2] are typing..."`, and have 3 members type simultaneously verifying others see `"Several people are typing..."`. Have an actively typing member leave or be removed from the group verifying their typing indicator disappears immediately for remaining members.

**Acceptance Scenarios**:

1. **AC-4.1 (Typing indicator in a direct message — `US-36` S1):** **Given** user A and user B are in an unblocked direct message, **When** user A begins typing in the composer, **Then** user B sees `"Alex is typing..."` (using user A's display name) live in that direct message (`INV-1`, `INV-3`, `INV-5`, `INV-9`).
2. **AC-4.2 (Typing indicator for one, two, or more people in a group — `US-36` S2):** **Given** multiple active members are viewing a group conversation, **When** one member types, **Then** others see `"[Name] is typing..."`, **And** when two members type simultaneously, others see `"[Name 1] and [Name 2] are typing..."`, **And** when three or more members type simultaneously, others see `"Several people are typing..."` (`INV-1`, `INV-5`, `INV-9`).
3. **AC-4.3 (Typing indicator clears promptly — `US-36` S3):** **Given** a typing indicator is currently displayed for user A, **When** user A sends their message, clears their draft, or pauses typing, **Then** the typing indicator disappears promptly (`INV-5`, `INV-9`).
4. **AC-4.4 (Typing indicator hidden when blocked in a direct message — `US-36` S4):** **Given** user A has blocked user B, **When** either user types in the blocked direct message area, **Then** no typing indicator is shown to the other user (`INV-3`, `INV-5`).

---

### Edge Cases

- **Multi-session user presence and reading:**
  - When user B is signed in on two open tabs or devices simultaneously, user B remains `"Online"` for unblocked DM viewers when Session 1 closes or signs out while Session 2 remains active. `"Last seen"` is recorded and shown only when user B's last active session disconnects or signs out.
  - When user B opens and views an unread conversation in Session 1 (advancing user B's read cursor per `004` `INV-6`), the sender's receipt updates live to `Read` immediately regardless of whether user B has the conversation open in Session 2.
- **Live block and unblock while a DM is open:**
  - User A and user B both have `DM(A, B)` open while user B is `"Online"` (or actively typing). User A blocks user B (`US-06`). Promptly and without manual reload, `"Online"`, `"Last seen"`, and any active typing indicator disappear from both users' DM headers/views—while emitting zero block notifications or errors to user B (`006` `INV-2`).
  - When user A later unblocks user B (`US-09`) while no reverse block exists (`blocks(B, A) == false`), presence (`"Online"` or `"Last seen"`) and eligibility for live typing indicators restore promptly without manual reload. If user B still independently blocks user A (`blocks(B, A) == true`), presence and typing indicators remain hidden bidirectionally without revealing user B's block.
- **Blocked sender messages stay fixed at `Sent`:**
  - Any DM message sent by user B while user A blocks user B (`006` `INV-3`) displays `Sent` on user B's screen and NEVER transitions to `Delivered` or `Read`—even if user A is online, opens `DM(A, B)`, or later unblocks user B.
- **Active typing member leaves or is removed from a group:**
  - User C is actively typing in group G (so others see `"User C is typing..."`, or a 2-person / `"Several people are typing..."` summary including user C) when user C leaves voluntarily or is removed by an `Admin` (`009`). User C's typing state clears immediately for all remaining active members (recalculating the displayed label cleanly—for example, dropping from 3 typers to 2 typers `"[Name 1] and [Name 2] are typing..."`, or hiding the indicator if user C was the only typer).
  - Departed or removed members viewing a read-only group can neither emit typing indicators nor see live typing indicators or receipt updates from post-departure activity.
- **Typing indicator auto-expiration and edge transitions:**
  - When a typing user sends their message, deletes all text so the composer draft is empty, switches away from the conversation, disconnects, or pauses typing past the short inactivity timeout, their typing indicator disappears promptly for other viewers.
  - A user never sees their own name in a typing indicator (including across their own simultaneous open tabs).
  - If a typing user updates their account `display_name` (`US-04`), subsequent typing indicators reflect the updated display name consistently.
- **Offline recipient reconnection catch-up:**
  - User B is offline when user A sends three direct messages (or group messages where user B is an active member). All three messages hold at `Sent` while user B is offline. When user B signs back in or reconnects, all three messages transition promptly to `Delivered` upon reaching user B's active session, and transition to `Read` once user B opens and views the conversation (advancing user B's read cursor past them).
  - If user B opens the DM with more unread messages than fit on the initial history page (`004` `INV-6` single chronological read cursor), messages only transition to `Read` once user B's read cursor advances past them (after scrolling up to load and view the first unread message).
- **Deleted messages and receipts / message details:**
  - Once a sender deletes their own message within the 15-minute window (`007` `US-32`), it becomes a terminal `"This message was deleted"` placeholder. Deleted messages no longer display `Sent`, `Delivered`, or `Read` receipt indicators and do not offer group **message details** reader inspection. If the sender currently has **message details** open for a message when they delete it (for example, in another tab), the panel closes cleanly or states that the message was deleted.
  - Group system notices (`008`/`009`) are non-user events and never display `Sent`/`Delivered`/`Read` receipts or **message details**.
- **Group member added after a message was sent (or re-added after an absence gap):**
  - User D is added to group G after message `m` was sent (`joined_at_utc(G, D) > m.created_at_utc`). Because user D cannot see `m` (`008` `INV-5`), user D is strictly excluded from `m`'s `Delivered` and `Read` calculation and MUST NOT appear in `m`'s **message details** (neither in the readers list nor in the unread list).
  - Similarly, if a former member left before `m` was sent and is later re-added after `m` was sent (`009` `INV-7`), `m` lies in their absence gap so they remain permanently excluded from `m`'s receipt calculation and **message details**.
- **Solo-member group and all-other-members-departed boundary:**
  - When a sole remaining `Admin` sends a message in a 1-member group (`009` `INV-5`), there are `0` other eligible active members; the message stays at `Sent` (never falsely transitioning to `Read` with zero readers), and opening **message details** shows an honest empty state indicating no other active members are eligible to read the message.
  - If user A sends a message in a 2-member group with user B, and user B leaves or is removed before reading it (leaving `0` remaining eligible active members), the message NEVER falsely transitions to `Read` with zero readers.
  - If user A sends a message in a 3-member group with user B (who read it) and user C (who has not read it), and user C leaves or is removed, user B remains an eligible active member who has read it (`|E'(m)| == 1`, all read), so the message immediately transitions live to `Read`.
- **Non-sender or departed member attempting to open group message details:**
  - Per `US-38`, per-member **message details** reader inspection is scoped to the sender's own non-deleted messages in a group where the sender is an active member. Other group members, non-members, and departed members viewing a read-only group cannot inspect another sender's per-member reader list or receive post-departure reader updates (any direct server request is rejected authoritatively with zero data leakage).
- **Group `Delivered` vs. `Read` with mixed online/offline members:**
  - In a group with active members A (sender), B (online), and C (offline), a message sent by A stays `Sent` until it also reaches C upon reconnection (at which point it becomes `Delivered`), UNLESS C leaves or is removed while offline (in which case only B remains in `E(m)`, immediately transitioning to `Delivered` or `Read` according to B's status). If B reads the message while C is still offline, **message details** already shows B with B's exact read date/time and C under unread, while the aggregate receipt status waits until C is reached (or departs).
- **Brand-new user with no prior disconnect (`Last seen` fallback):**
  - If user B has never disconnected yet because they are currently active, user A sees `"Online"`. As soon as user B disconnects or signs out, `last_seen_at_utc` is recorded authoritatively. If a registered account has never had a recorded disconnect timestamp yet and is offline, the header shows a calm neutral offline fallback or omits a fabricated date/time (never displaying an invented timestamp).
- **Responsive layout, accessibility, and `Escape` continuity (`002`–`009`):**
  - On desktop split view and mobile single-pane view down to `320px` width, the DM header presence line, typing indicator bar, message bubble receipt indicators, and group **message details** panel/drawer render with zero horizontal overflow, contrast at least `4.5:1`, primary interactive touch targets at least `44x44px`, screen-reader accessible labels for `Sent`/`Delivered`/`Read` states, polite live announcements where appropriate, and `Escape` closing the **message details** panel without deselecting the active conversation (`002` `INV-6`).

---

## Requirements *(mandatory)*

### Mathematical & Business Invariants

- **INV-1 (Authenticated Access, Participant Authorization & Zero Leakage — continuity with `001`–`009`):** For any presence lookup, typing event emission/subscription, receipt update, or group **message details** request `r`, `has_active_session(r) == false => mutated(r) == false ∧ exposed_signal_data(r) == ∅ ∧ redirect(r) == sign_in`. Every presence, typing, and receipt event for conversation `c` is authorized strictly for active participants of `c`: non-participants receive zero presence, typing, or receipt data (`existence_leakage == 0`), and departed/removed group members (`009` `INV-6`) neither emit typing events nor receive post-departure typing, receipt, or reader-detail updates (`post_departure_signal_leakage == 0`).
- **INV-2 (Multi-Session Presence & Authoritative `Last seen` Invariant — `US-14`):** Let `active_sessions(u)` be the count of currently connected, non-revoked active sessions for user `u`.
  - Online condition: `is_online(u) <=> active_sessions(u) >= 1`.
  - Last-seen recording: `last_seen_at_utc(u)` is recorded authoritatively in server UTC when `active_sessions(u)` transitions from `>= 1` to `0` (last active session disconnects or signs out). Closing one session while another session of `u` remains active MUST NOT transition `u` to offline (`active_sessions(u) >= 1 => is_online(u) == true`).
  - Scope boundary: `"Online"` and `"Last seen"` presence are displayed strictly inside direct message headers (never in group headers, group member lists, or conversation sidebar rows).
  - *Example:* User B has two open tabs; closing Tab 1 leaves `active_sessions(B) == 1`, so unblocked DM partner A still sees `"Online"`. Signing out or closing Tab 2 drops `active_sessions(B)` to `0`, immediately updating A's open DM header to `"Last seen <date/time>"` without reload.
- **INV-3 (Bidirectional Block Privacy Invariant — `US-14` S4, `US-36` S4, `US-06` S3, `US-09` S1):** Define `is_blocked_between(A, B) := blocks(A, B) OR blocks(B, A)` (authoritative block state from `006-blocking-and-privacy` `INV-7`).
  - Whenever `is_blocked_between(A, B) == true`: `visible_online(A, B) == false ∧ visible_last_seen(A, B) == false ∧ visible_typing(A, B) == false` AND `visible_online(B, A) == false ∧ visible_last_seen(B, A) == false ∧ visible_typing(B, A) == false`.
  - Live transition: when a block is created while `DM(A, B)` is open, presence and typing indicators hide promptly for both users without reload and with zero block disclosure to the blocked user (`006` `INV-2`). When `is_blocked_between(A, B)` transitions back to `false` (unblocked with no reverse block), presence and typing visibility restore promptly without reload.
- **INV-4 (Blocked Sender Message Isolation Invariant — `006` `INV-3`):** For any direct message `m` sent by user `B` in `DM(A, B)` while `blocks(A, B) == true`, `receipt_state(m) == Sent` permanently (`receipt_state(m) != Delivered ∧ receipt_state(m) != Read` both while blocked and forever after `A` unblocks `B`).
- **INV-5 (Live Ephemeral Typing Indicator & Formatting Invariant — `US-36`):** Let `T(c, v)` be the set of other active participants currently typing in conversation `c` as observed by active viewer `v` (strictly excluding `v` themselves, strictly empty when `c` is a blocked DM per `INV-3`, and strictly empty when `v` is departed from group `c`).
  - Rendered text inside the open conversation `c`:
    - `|T(c, v)| == 0`: no typing indicator displayed.
    - `|T(c, v)| == 1` (`T = {u_1}`): `"[u_1.display_name] is typing..."`.
    - `|T(c, v)| == 2` (`T = {u_1, u_2}`, in a group): `"[u_1.display_name] and [u_2.display_name] are typing..."`.
    - `|T(c, v)| >= 3` (in a group): `"Several people are typing..."`.
  - Prompt clearing: `u` is removed from `T(c, *)` immediately when `u` sends a message in `c`, clears their composer draft to empty, leaves or is removed from group `c`, disconnects their active session, or pauses typing past the short inactivity timeout.
  - Scope boundary: typing indicators are strictly ephemeral and appear only inside the open conversation (never in sidebar rows), using dual simultaneous placement: (a) temporarily replacing the conversation header subtitle (`"Online"` on Line 2 in DMs or `"N members"` in groups) with the active typing text while typing is in progress, and (b) rendering a compact left-aligned ephemeral typing bubble at the bottom of the scrollable message feed (animated typing dots `•••` with accessible text `"[Name] is typing..."` in DMs; compact typing text `"[Name] is typing..."`, `"[Name 1] and [Name 2] are typing..."`, or `"Several people are typing..."` alongside or above animated typing dots in groups), visible only when the viewer is at the bottom of the feed and never yanking scroll when reading older history. When typing stops without sending, the header subtitle reverts to normal and the ephemeral bubble disappears; when the typer sends their message, the header subtitle reverts to normal and the ephemeral bubble is replaced in place by the sent message.
- **INV-6 (Receipt Monotonicity & DM Progression Invariant — `US-37`):** Let the ordered receipt lattice be `Sent < Delivered < Read`. For every non-deleted user message `m` sent by author `A`:
  - Monotonicity: for any two timestamps `t_1 < t_2`, `receipt_state(m, t_1) <= receipt_state(m, t_2)` (receipt state strictly progresses forward `Sent -> Delivered -> Read` and NEVER regresses backward).
  - Direct message rules (unblocked `DM(A, B)`):
    - `Sent`: once `m` is persisted safely on the server; holds at `Sent` while `B` is offline (`active_sessions(B) == 0`).
    - `Delivered`: once `m` reaches at least one active session of `B` (immediately if `B` is online, or upon `B`'s reconnection).
    - `Read`: once `B` opens and views the conversation (advancing `B`'s read cursor past `m` in any active session).
  - Non-applicable items: deleted messages (`"This message was deleted"`) and group system notices MUST NOT display `Sent`/`Delivered`/`Read` receipt indicators.
- **INV-7 (Group Receipt Eligibility, Departure Recalculation & Solo-Member Boundary Invariant — `US-38`):** For every non-deleted user message `m` sent by author `A` at authoritative server UTC `t_m` in group `G`:
  - Define eligible active recipients: `E(m) = { u in ActiveMembers(G) | u != A AND can_see(u, m) }`. Members who joined strictly after `t_m` (`008` `INV-5`), members for whom `t_m` fell in an absence gap (`009` `INV-7`), and departed or removed members (`009` `INV-6`) are strictly excluded from `E(m)`.
  - Solo-member / zero-eligible boundary:
    - If `|E(m)| == 0` when `m` is sent (for example, `A` is the sole member of a 1-member group), `receipt_state(m) == Sent`.
    - If `|E(m)|` later drops to `0` because all remaining unread eligible members departed or were removed before anyone read `m`, `receipt_state(m)` MUST NEVER transition to `Read` with zero readers (it remains at its current non-Read state, e.g., `Sent` if undelivered).
  - Active-recipient progression (`|E(m)| >= 1`):
    - `Delivered` is reached when `forall u in E(m): delivered_to(m, u) == true` (and `receipt_state(m) < Delivered`).
    - `Read` is reached when `forall u in E(m): read_by(m, u) == true` (and `receipt_state(m) < Read`).
  - Departure/removal recalculation: whenever an active member `u in E(m)` leaves or is removed from `G`, `E(m)` immediately recalculates to `E'(m) = E(m) \ {u}`. If `|E'(m)| >= 1` and `forall v in E'(m): read_by(m, v) == true`, `receipt_state(m)` transitions immediately live to `Read` without reload. Similarly, if `|E'(m)| >= 1`, `receipt_state(m) == Sent`, and `forall v in E'(m): delivered_to(m, v) == true`, `receipt_state(m)` transitions immediately live to `Delivered`.
  - *Example:* A sends `m` to group `{A, B, C}`. B reads `m`; C has not. `E(m) = {B, C}` -> `m` stays `Delivered`. When C leaves or is removed, `E'(m) = {B}` (`|E'(m)| == 1`, all read) -> `m` transitions immediately live to `Read`.
- **INV-8 (Group Message Details Exact Partition & Sender Scope Invariant — `US-38` S3):** For any non-deleted user message `m` sent by active member `A` in group `G`:
  - Access: opening **message details** on `m` is available strictly to sender `A` while `A` is an active member of `G` (unavailable on deleted messages, system notices, other members' messages, and direct messages).
  - Exact partition: let `ReadBy(m) = { (u, read_at_utc(m, u)) | u in E(m) AND read_by(m, u) == true }` and `UnreadBy(m) = { u | u in E(m) AND read_by(m, u) == false }`. At all times, `users(ReadBy(m)) ∩ UnreadBy(m) == ∅` and `users(ReadBy(m)) ∪ UnreadBy(m) == E(m)`.
  - Each entry in `ReadBy(m)` displays `u`'s live authoritative `display_name`, immutable `@username`, and exact local 24-hour date and time derived from authoritative server UTC `read_at_utc(m, u)`. Each entry in `UnreadBy(m)` displays `u`'s live authoritative `display_name` and immutable `@username`.
  - Open **message details** panels update live without reload as eligible active members read `m` or depart/are removed from `G`.
- **INV-9 (Durability, Bounded Real-Time Latency, WCAG 2.2 AA & Strict Text-Only Compliance — Constitution Principles I, II, IV, VII):**
  - Persistence boundary: `last_seen_at_utc`, delivery receipts, read receipts, and per-member group `read_at_utc` timestamps persist durably across reloads, sign-outs, and device switches. Live `Online` status and typing indicators remain ephemeral.
  - Real-time latency: live transitions for presence (`Online` <-> `Last seen`), typing indicators, and receipt states (`Sent -> Delivered -> Read`) propagate to active viewers without manual reload in under 2 seconds under normal network conditions.
  - Accessibility & text-only scope: all introduced UI surfaces (DM header presence line, typing indicator area, receipt indicators on own bubbles, group **message details** panel) satisfy WCAG 2.2 AA (`horizontal_overflow == 0` down to `320px`, `text_contrast >= 4.5:1`, `touch_target(primary_controls) >= 44x44px`, keyboard operability, accessible names/labels for receipt states, `Escape` closing message details without unintended conversation deselection), `ui_language == English` preserving exact upstream literals (`"Online"`, `"Last seen"`, `"[Name] is typing..."`, `"[Name 1] and [Name 2] are typing..."`, `"Several people are typing..."`, `"Sent"`, `"Delivered"`, `"Read"`, `"Message details"`), and `prohibited_controls == 0`.

---

### Functional Requirements

#### Authentication & Signal Isolation

- **FR-001**: The system MUST require an active, non-revoked authenticated session for all presence lookups, typing indicator emissions and subscriptions, delivery/read receipt updates, and group **message details** queries, exposing zero signal data to unauthenticated, expired, revoked, or non-participant sessions and stopping all live signal delivery to departed or removed group members immediately upon departure. *(Covers AC-1.1, AC-2.1, AC-3.1, AC-4.1, INV-1)*

#### Direct Message Delivery and Read Receipts (`US-37`)

- **FR-002**: When a user sends a direct message and it is persisted safely on the server, the sender's message bubble MUST display the status **Sent** using a WhatsApp-style single-check icon paired with an explicit accessible label and tooltip reading `"Sent"` (progressing to a muted double-check icon labeled `"Delivered"` and an accent-highlighted double-check icon labeled `"Read"`). *(Covers US-37 S1, AC-1.1, INV-6, INV-9)*
- **FR-003**: In an unblocked direct message, once a persisted message reaches at least one active session/device of the recipient (either immediately if the recipient is online or upon reconnection after being offline), the sender's message status MUST transition live without reload from **Sent** to **Delivered**. *(Covers US-37 S1, US-37 S2, AC-1.1, AC-1.2, INV-6, INV-9)*
- **FR-004**: In an unblocked direct message, while the recipient has zero active sessions (offline), any new message sent to them MUST remain at **Sent** until it reaches the recipient upon reconnection. *(Covers US-37 S2, AC-1.2, INV-6)*
- **FR-005**: In an unblocked direct message, once the recipient opens and views the conversation (advancing their read cursor past the message in any active session), the sender's message status MUST transition live without reload to **Read** and MUST NEVER regress backward to **Delivered** or **Sent**. *(Covers US-37 S1, US-37 S2, AC-1.1, AC-1.2, INV-6, INV-9)*
- **FR-006**: When a blocked user attempts to send a direct message while the recipient has blocked them (`006` `INV-3`), the message MUST remain strictly at **Sent** forever—never transitioning to **Delivered** or **Read**, neither while the block is active nor after the recipient later unblocks them. *(Covers US-06 continuity, INV-4)*

#### Group Delivery and Read Receipts with Reader Details (`US-38`)

- **FR-007**: When an active member sends a message in a group, the sender's message bubble MUST display **Sent** once persisted safely, MUST transition live to **Delivered** once all current eligible active members (excluding the sender, departed/removed members, and members who cannot see the message due to joining later or an absence gap) have received it, and MUST transition live to **Read** only once all current eligible active members have viewed it, strictly preserving monotonic forward progression (`Sent -> Delivered -> Read`). *(Covers US-38 S1, AC-2.1, INV-6, INV-7, INV-9)*
- **FR-008**: When a group message has been read by only a subset of current eligible active members, the sender's message MUST remain at **Delivered** (or **Sent** if another eligible active member is still offline and has not received it) and MUST NOT transition to **Read** until every remaining eligible active member has viewed it. *(Covers US-38 S1, AC-2.1, INV-7)*
- **FR-009**: Whenever an unread eligible active member leaves voluntarily or is removed from a group (`009`), the system MUST immediately recalculate the group receipt state for all affected messages excluding the departed/removed member; if at least one eligible active member remains and all remaining eligible active members have now read a message, its status MUST transition cleanly live to **Read** without reload (and if all remaining eligible active members have received an undelivered message, it MUST transition live to **Delivered**). *(Covers US-38 S2, AC-2.2, INV-7, INV-9)*
- **FR-010**: If a group message has zero other eligible active members (such as a message sent in a 1-member group, or a message whose only unread eligible recipients departed before anyone read it), the message MUST NOT falsely transition to **Read** with zero readers (a message sent in a 1-member group remains at **Sent**). *(Covers INV-7)*
- **FR-011**: For any non-deleted user message sent by an active member inside a group, the system MUST expose a permanent `"Message details"` item in the sender's message action menu (three-dots button on desktop / long-press on touch, remaining available even after the 15-minute edit/delete window has expired) that opens a slide-over drawer/sheet anchored to the right on desktop and full-width on mobile (matching the group details drawer), displaying: (a) all current eligible active members who have read the message alongside each person's live authoritative `display_name`, immutable `@username`, and exact local 24-hour date and time they read it, and (b) all current eligible active members who have not yet read the message alongside their live authoritative `display_name` and immutable `@username`. *(Covers US-38 S3, AC-2.3, INV-7, INV-8, INV-9)*
- **FR-012**: Group **message details** MUST strictly exclude departed or removed members and members who joined after the message was sent (or missed it during an absence gap), MUST update live without reload while open as eligible active members read the message or leave/are removed, and MUST be restricted authoritatively on the server to the message's sender while active in the group. *(Covers US-38 S2, US-38 S3, AC-2.2, AC-2.3, INV-1, INV-7, INV-8, INV-9)*
- **FR-013**: Deleted messages (`"This message was deleted"`) and group system notices MUST NOT display `Sent`, `Delivered`, or `Read` receipt indicators and MUST NOT offer group **message details** reader inspection; if a sender deletes a message while its **message details** panel is open, the panel MUST close cleanly or indicate that the message was deleted. *(Covers INV-6, INV-8)*

#### Direct Message Header Presence (`US-14`)

- **FR-014**: Inside an unblocked direct message, the conversation header MUST display three stacked lines: Line 1 with the other participant's live authoritative `display_name` (clickable trigger for the partner profile popover, which also shows `@username` and `Block`/`Unblock`), Line 2 with live presence status—`"Online"` whenever the other participant has at least one active, non-revoked session, or `"Last seen"` followed by the date and time of their last activity (in consistent 24-hour local format derived from authoritative server UTC) when they have zero active sessions (temporarily replaced by `"[Name] is typing..."` while the partner is typing)—and Line 3 with their immutable `@username`. *(Covers US-14 S1, US-14 S2, AC-3.1, AC-3.2, INV-2, INV-9)*
- **FR-015**: When the other participant in an unblocked direct message goes offline (closing or signing out their last active session) or comes back online, the open direct message header MUST update live without manual reload between `"Online"` and `"Last seen"` (while keeping `"Online"` as long as at least one session of that user remains active). *(Covers US-14 S3, AC-3.3, INV-2, INV-9)*
- **FR-016**: Whenever a block exists in either direction between user A and user B (`is_blocked_between(A, B) == true`), the system MUST hide both `"Online"` and `"Last seen"` from the direct message header for both users—collapsing Line 2 cleanly while keeping Line 1 (`display_name`) and `@username` visible (and refusing presence exposure server-side)—hiding them promptly without reload if a block occurs while the direct message is open and restoring Line 2 promptly without reload if the block is lifted with no reverse block active. *(Covers US-14 S4, US-06 S3, US-09 S1, AC-3.4, INV-3, INV-9)*
- **FR-017**: Presence (`"Online"` / `"Last seen"`) MUST be displayed strictly inside direct message headers and MUST NOT appear in group headers, group member lists, or conversation sidebar rows. *(Covers INV-2)*

#### Live Typing Indicators (`US-36`)

- **FR-018**: When a participant begins typing in an unblocked direct message, the other participant MUST see `"[Name] is typing..."` (using the typer's live authoritative `display_name`) live inside that open direct message without reloading, while the typing user MUST NOT see their own typing indicator. *(Covers US-36 S1, AC-4.1, INV-5, INV-9)*
- **FR-019**: When active members type inside an open group conversation, other active viewers MUST see: `"[Name] is typing..."` when 1 other member is typing, `"[Name 1] and [Name 2] are typing..."` when 2 other members are typing simultaneously, and `"Several people are typing..."` when 3 or more other members are typing simultaneously, using each typer's live authoritative `display_name` and excluding the viewer themselves. *(Covers US-36 S2, AC-4.2, INV-5, INV-9)*
- **FR-020**: A user's typing indicator MUST disappear promptly for other viewers whenever that user sends their message, clears their composer draft to empty, pauses typing past a short inactivity timeout, switches away or disconnects, or leaves/is removed from a group. *(Covers US-36 S3, AC-4.3, INV-5, INV-9)*
- **FR-021**: Whenever a block exists in either direction between user A and user B (`is_blocked_between(A, B) == true`), typing in the blocked direct message MUST NOT broadcast or display any typing indicator to the other user (hiding any active typing indicator immediately if blocked mid-typing, with zero block disclosure to the blocked user). *(Covers US-36 S4, US-06 S3, AC-4.4, INV-3, INV-5)*
- **FR-022**: Typing indicators MUST appear strictly inside the open conversation view (never in conversation sidebar rows) using dual simultaneous placement—temporarily replacing the conversation header subtitle (`"Online"` on Line 2 in DMs or `"N members"` in groups) while simultaneously rendering a compact left-aligned ephemeral typing bubble at the bottom of the scrollable message feed (animated typing dots `•••` with accessible text `"[Name] is typing..."` in DMs; compact typing text alongside or above animated typing dots in groups; visible when at the bottom without yanking scroll when reading older history; disappearing on pause/clear and replaced in place by the arriving message on send)—and MUST be disabled for departed or removed members viewing a read-only group. *(Covers INV-1, INV-5)*

#### Durability, Performance, Accessibility & Text-Only Continuity

- **FR-023**: `last_seen_at_utc` timestamps, delivery receipts, read receipts, and per-member group `read_at_utc` timestamps MUST persist durably across page reloads, sign-out/sign-in cycles, and device switches, while live `"Online"` presence and typing indicators remain ephemeral. *(Covers AC-1.1, AC-1.2, AC-2.1, AC-2.3, AC-3.2, INV-9)*
- **FR-024**: All new UI controls and surfaces introduced by this specification (DM header presence line, typing indicator area, message bubble receipt indicators, and group **message details** panel/drawer) MUST integrate cleanly with `001`–`009`, meet WCAG 2.2 AA standards (zero horizontal overflow down to `320px`, contrast at least `4.5:1`, primary interactive touch targets at least `44x44px`, keyboard operability, focus trapping/restoration and `Escape` dismissal for **message details** without unintended conversation deselection, and accessible labels for receipt states), use 100% English copy preserving exact upstream literals, enforce observable rate limiting on typing signals and message-details queries where appropriate, and introduce zero prohibited media or out-of-scope controls. *(Covers INV-9)*

---

### Key Entities *(conceptual only — no storage or implementation details)*

- **User Presence State**: Live availability and last-activity state of a registered user.
  - Attributes: `user_id`, `active_session_count` (ephemeral count of currently connected, non-revoked sessions; `is_online := active_session_count >= 1`), `last_seen_at_utc` (persisted authoritative server UTC timestamp recorded when the last active session disconnects or signs out).
  - Relationships: belongs 1-to-1 to a **User Account**; exposed strictly inside unblocked **Direct Message** headers (suppressed bidirectionally whenever a **User Block Relationship** exists between the two participants).
- **Typing Activity Signal**: Ephemeral real-time indicator representing that an active participant is currently composing a message in a specific conversation.
  - Attributes: `conversation_id`, `user_id`, `started_at_utc`, `expires_at_utc` (short inactivity auto-expiration).
  - Relationships: scoped to one **Conversation** and one active **User Account**; broadcast strictly to other active viewers of that conversation (suppressed bidirectionally in blocked DMs and disallowed in departed read-only groups).
- **Message Delivery & Read Receipt**: Per-recipient durable receipt record tracking when an eligible recipient received and viewed a specific user message.
  - Attributes: `message_id`, `recipient_user_id`, `delivered_at_utc` (authoritative server UTC timestamp when the message reached at least one active session of the recipient, nullable while undelivered), `read_at_utc` (authoritative server UTC timestamp when the recipient viewed the conversation past `message_id`, nullable while unread).
  - Relationships: belongs to one non-deleted **User Message** and one eligible recipient **User Account**; aggregates deterministically into the sender-facing receipt status (`Sent`, `Delivered`, `Read`) over the current eligible active recipient set `E(m)`.
- **Group Message Details View**: Read-only sender-scoped inspection projection for a non-deleted group user message.
  - Attributes: `message_id`, `aggregate_receipt_status` (`Sent`, `Delivered`, `Read`), `read_by` (list of eligible active members who have read the message, each with live `display_name`, immutable `@username`, and `read_at_utc`), `unread_by` (list of eligible active members who have not yet read the message, each with live `display_name` and immutable `@username`).
  - Relationships: scoped strictly to the message sender while active in the **Group Conversation**; excludes departed/removed members and members who cannot see the message due to post-send join or absence gaps.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001 (Bounded real-time propagation latency):** 95%+ of live presence transitions (`Online` <-> `Last seen`), live typing indicator appearances/clearances, and delivery/read receipt transitions (`Sent -> Delivered -> Read`) propagate to active viewers without manual page reload in under 2 seconds under normal network conditions.
- **SC-002 (100% bidirectional block privacy enforcement):** 100% of blocked direct messages (in either direction or mutually blocked) expose 0 `"Online"` indicators, 0 `"Last seen"` timestamps, and 0 typing indicators to either participant, and 100% of blocked-period messages sent by a blocked user remain strictly at `Sent` forever (0% false `Delivered` or `Read` transitions during or after unblock).
- **SC-003 (100% receipt monotonicity and DM offline hold accuracy):** 100% of direct and group messages transition strictly forward (`Sent -> Delivered -> Read`) with 0 backward regressions; 100% of direct messages sent to an offline recipient hold at `Sent` until reconnection and update cleanly to `Delivered` upon reaching the recipient and `Read` once viewed.
- **SC-004 (100% group Read recalculation and message details accuracy):** 100% of group messages transition to `Read` only when every current eligible active member has viewed them; 100% of unread-member departures or removals trigger immediate live recalculation to `Read` when all remaining eligible active members have read the message (and 0% false `Read` transitions when 0 eligible active members remain); and 100% of group **message details** views display an exact partition of eligible active readers (with exact local 24-hour date/time) and remaining unread eligible active members, excluding departed members and post-send joiners.
- **SC-005 (100% exact UI string compliance):** 100% of presence, typing, and receipt surfaces match the exact upstream English UI literals: `"Online"`, `"Last seen"`, `"[Name] is typing..."`, `"[Name 1] and [Name 2] are typing..."`, `"Several people are typing..."`, `"Sent"`, `"Delivered"`, `"Read"`, and `"Message details"`.
- **SC-006 (Durability, accessibility & strict text-only compliance):** 100% of persisted `Last seen` timestamps and delivery/read receipts survive page reloads, sign-outs, and device switches; 0 horizontal overflow down to `320px` width; 100% WCAG 2.2 AA compliance (contrast at least `4.5:1`, primary touch targets at least `44x44px`, accessible receipt labels, `Escape` closing message details without unintended deselection); 100% English UI copy; and 0 prohibited media or out-of-scope controls.

---

## Assumptions

- **A-001 (Typing inactivity timeout):** Exact typing inactivity auto-expiration duration (for example, 3 to 5 seconds after the last keystroke without a new typing heartbeat) is deferred to `/speckit-plan`, provided it clears promptly upon pause, draft clear, or message send (`US-36` S3).
- **A-002 (Local 24-hour date/time formatting continuity):** Consistent with `003`–`009`, `"Last seen"` timestamps in DM headers and per-member read timestamps in group **message details** use consistent 24-hour format in the viewer's local timezone derived from authoritative server UTC timestamps (for example, `Today, 14:05`, `Yesterday, 19:30`, or `21 December 2026, 14:05`).
- **A-003 (Group typing indicator name ordering):** When two active members type simultaneously in a group (`"[Name 1] and [Name 2] are typing..."`), exact ordering of the two names (for example, earliest typing start first or alphabetical) is deferred to `/speckit-plan` provided it is deterministic and avoids rapid visual flickering.
- **A-004 (Group message details reader list ordering):** Exact sort order within the "Read by" section (for example, most recent read first or earliest read first) and "Not yet read" section (for example, alphabetical by display name) inside group **message details** is deferred to `/speckit-plan` provided it is deterministic and stable across live updates.
- **A-005 (Receipt indicator visual presentation):** Resolved in Clarifications (Session 2026-12-30): own message bubbles render WhatsApp-style check icons (single check for `Sent`, muted double check for `Delivered`, accent-highlighted double check for `Read`) paired with explicit accessible labels and tooltips reading `"Sent"`, `"Delivered"`, and `"Read"`, ensuring WCAG 2.2 AA contrast and non-color-only distinguishability.
- **A-006 (Deleted messages and receipts):** Once a user message is deleted (`"This message was deleted"` per `007` `US-32`), it is terminal and stops displaying `Sent`/`Delivered`/`Read` receipt indicators and stops offering group **message details** reader inspection.
- **A-007 (Rate-limiting thresholds):** Exact rate-limiting/throttling thresholds for typing indicator emissions and group **message details** queries are deferred to `/speckit-plan`.

---

## Out of Scope

The following items are explicitly excluded from `010-presence-typing-and-receipts`:

- **Per-user privacy toggles:** Global or per-contact settings to hide one's own `"Last seen"` status or disable read receipts are not part of RealTimeChat.
- **Presence outside direct message headers:** Displaying `"Online"` or `"Last seen"` inside group headers, group member lists, directory search results, or conversation sidebar rows (`US-14` applies strictly to direct message headers).
- **Typing indicators in the sidebar:** Displaying typing indicators inside conversation sidebar rows (`US-36` applies strictly inside the open conversation view).
- **Direct message reader-details panel:** Opening a per-member **message details** read-timestamp panel inside 1-on-1 direct messages (`US-38` specifies **message details** for groups; direct messages display `Sent`/`Delivered`/`Read` status on bubbles and retain `003`'s send-time inspection).
- **Full cross-session persistence hardening, simultaneous multi-device full-state convergence, and offline recovery:** Comprehensive cross-feature multi-device sync verification (`US-39`) and visible offline notices, `"Not sent"` / `"Retry"` local queues, and full missed-event catch-up (`US-40`) are deferred to Sprint 9 (`011-persistence-and-multi-device-sync` and `012-offline-recovery`).
- **Global constitutional exclusions (Constitution Principle I):** Images, photos, graphics, files, documents, attachments, voice notes, audio clips, voice/video calls, stickers, animated GIFs, rich link previews, emoji reactions, pinned messages, global message search, rich text formatting, self-chat, disappearing messages, reply threads, sub-channels, multi-channel communities, bots, polls, temporary status stories, and moderation/reporting/analytics dashboards.
