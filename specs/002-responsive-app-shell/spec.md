# Feature Specification: Responsive App Shell

**Feature Branch**: `002-responsive-app-shell`  
**Created**: 2026-12-25  
**Status**: Implemented  
**Input**: User story `US-23` (3 SP) from `docs/user-stories/05-interface-navigation-and-sidebar.md` for RealTimeChat Sprint 1 (`002-responsive-app-shell`), governed by `.specify/memory/constitution.md` (v1.1.0) and continuing `specs/001-accounts-and-sessions/spec.md`.

---

## Clarifications

### Session 2026-12-25

- Note (repository evidence — display name spacing): Consistent with `001-accounts-and-sessions` (`INV-1`) and existing authenticated header behavior, the shell header visually preserves consecutive internal spaces inside `display_name` rather than collapsing them while still truncating cleanly without horizontal overflow.
- Note (repository evidence — session verification loading state): Consistent with `001-accounts-and-sessions` (`INV-11`) and existing protected-view guard behavior, while active session status is being verified on initial load, the application displays a neutral `"Checking your session..."` status with zero shell or conversation data before granting access or redirecting unauthenticated visitors to sign-in.
- Q: When a user switches from one open conversation to another and then activates Back (or enters a conversation directly via a link with no prior list entry), how should navigation history behave? → A: Option A — do not build a chat-to-chat history stack; switching from conversation A to B replaces the current navigation entry, both the mobile header back arrow (`←`) and the browser/phone Back button return directly to the unselected conversation list in one step, and on cold direct-link entries tapping `←` still returns to the unselected conversation list (never exiting RealTimeChat).
- Q: When a signed-in user is redirected away from an unknown, malformed, or unavailable conversation link (or when an active conversation becomes unavailable), should the unselected view show a brief neutral notice or redirect silently? → A: Option B — redirect to the unselected state (conversation list on mobile; sidebar plus unselected empty state on desktop) and display a brief, dismissible, neutral English notice (e.g., `"That conversation is not available."`) without leaking private details or whether the conversation ever existed.
- Q: When a user opens a conversation in the mobile single-pane view (which hides the conversation list item they activated), where should keyboard focus move automatically? → A: Option A — move keyboard focus automatically to the conversation title heading inside the active conversation header (with the `←` Back control immediately preceding it in reading and tab order); also clarify that mobile "full screen" means a WhatsApp-on-phone single-pane mobile viewport, never browser fullscreen mode.
- Q: When a user navigates to Account settings while a conversation is open and later clicks `"Back to app"`, should they return to the main shell's unselected view or back to the previously active conversation? → A: Option A — `"Back to app"` in the dedicated Account settings view (`001-accounts-and-sessions`) always returns to the main shell root (unselected state on desktop; conversation list on mobile), keeping Account settings consistent with `001`.
- Q: Should the zero-conversation empty state keep only calm explanatory text (relying on `"Account settings"` in the shell header) or retain a secondary working `"Manage display name"` shortcut button as seen in `001`'s landing view? → A: Option A — show calm explanatory text only in the zero-conversation empty state and keep `"Account settings"` strictly in the sidebar/conversation-list header (zero duplicate actions).

---

## User Scenarios & Testing *(mandatory)*

Stories are ordered by criticality (`P1` critical MVP layout and navigation, `P2` calm empty-state guidance). Together they decompose `US-23` into independently verifiable slices covering desktop split view, mobile list/detail navigation, and zero-conversation or unselected empty states.

### User Story 1 - Desktop split view displays sidebar and active conversation together (Priority: P1)

*Source: `US-23` Scenario 1 · Dependencies: `US-02` (`001-accounts-and-sessions`)*

As a signed-in user on a desktop-sized screen, I want the conversation sidebar on the left and the active conversation panel on the right displayed simultaneously, so that I can move between conversations smoothly without losing sight of my list.

**Why this priority**: Simultaneous sidebar and active conversation viewing is the core desktop layout of RealTimeChat and forms the structural container for all direct message and group experiences in Sprints 2–8.

**Independent Test**: Using the shell's conversation-data integration seam to supply sample conversations in automated verification (never shown to real production users), sign in on a desktop-sized viewport, select a conversation from the left sidebar, verify both panes render side by side without overlap or horizontal overflow, switch to a second conversation, re-select the active conversation idempotently, and press `Escape` outside a text input to deselect cleanly.

**Acceptance Scenarios**:

1. **AC-1.1 (Desktop split view displays sidebar and active conversation together):** **Given** a signed-in user opens RealTimeChat on a desktop-sized screen, **When** they select a conversation from the left sidebar, **Then** the conversation sidebar stays visible on the left and the active conversation fills the right panel simultaneously (`INV-2`).
2. **AC-1.2 (Switching conversations updates the right panel cleanly with no history stack):** **Given** a signed-in user is viewing an active conversation in the desktop split layout, **When** they select a different conversation from the left sidebar, **Then** the sidebar remains visible, the active selection indicator moves to the newly selected conversation, the right panel updates to show that conversation, and the current navigation entry is replaced so no chat-to-chat history stack accumulates (Back returns directly to the unselected state in one step); **And when** they re-select the already-active conversation, **Then** the view remains stable with no flicker or duplicate navigation history entry (`INV-3`).

---

### User Story 2 - Mobile layout switches naturally between conversation list and single-pane conversation with Back control (Priority: P1)

*Source: `US-23` Scenario 2 · Dependencies: `US-02` (`001-accounts-and-sessions`)*

As a signed-in user on a mobile-sized screen, I want to switch cleanly between the single-pane conversation list and a single-pane open conversation (WhatsApp-on-phone style, never browser fullscreen mode) with a clear Back arrow (`←`) in the header, so that I can read and navigate conversations comfortably on small screens without crowding.

**Why this priority**: RealTimeChat must remain equally usable on phones down to 320px width; without clean single-pane switching and one-step Back navigation, mobile users cannot navigate between conversations reliably.

**Independent Test**: Using the shell's conversation-data integration seam in automated verification, sign in on a mobile-sized viewport (including 320px width), confirm only the single-pane conversation list and account header are visible initially, tap a conversation to confirm it opens as a single-pane mobile view with only the minimal conversation header (containing a clearly labeled `←` Back control at least 44x44px immediately preceding the conversation title heading) and conversation panel visible, verify keyboard focus moves to the conversation title heading, return via the on-screen `←` Back control (confirming focus restoration), reopen, verify browser/phone Back returns straight to the list in one step, and confirm a cold direct-link entry returns to the list via `←` without exiting the app.

**Acceptance Scenarios**:

1. **AC-2.1 (Mobile initial view shows single-pane conversation list only):** **Given** a signed-in user opens RealTimeChat on a mobile-sized screen with no conversation selected, **When** the main screen loads, **Then** strictly the single-pane conversation list view is visible—displaying the user's identity, Account settings link, Sign out action, and conversation list area—with zero active conversation panel visible and zero horizontal overflow (`INV-2`, `INV-4`).
2. **AC-2.2 (Mobile layout switches naturally between list and conversation):** **Given** a signed-in user opens RealTimeChat on a mobile-sized screen, **When** they tap a conversation in the list, **Then** the conversation opens in a single-pane mobile view filling the mobile viewport (never browser fullscreen mode) with a clear `←` Back control in its minimal header to return to the conversation list, showing only the conversation header (with its `←` Back control immediately preceding the conversation title heading) and the active conversation panel while the conversation list is hidden, and moving keyboard focus automatically to the conversation title heading (`INV-2`, `INV-6`).
3. **AC-2.3 (On-screen Back arrow and browser Back return directly to the list with focus restoration):** **Given** a signed-in user is viewing a single-pane conversation on a mobile-sized screen, **When** they activate either the on-screen `←` Back control or the browser/phone Back button, **Then** the shell returns directly to the single-pane conversation list in one step with no chat-to-chat history stack or loops (including when entering via a cold direct link, where `←` returns to the conversation list rather than exiting RealTimeChat), and activating the on-screen `←` Back control restores keyboard focus to the conversation list or originating conversation item (`INV-3`, `INV-6`).

---

### User Story 3 - Calm, helpful empty states for zero conversations and unselected desktop views (Priority: P2)

*Source: `US-23` Scenario 3 · Dependencies: `US-02` (`001-accounts-and-sessions`)*

As a newly registered user with zero conversations, or a desktop user who has not yet selected a conversation, I want calm, clear empty states that explain how to search the directory for a person or create a new group, so that I understand what to do next without seeing fake demo chats or broken placeholder controls.

**Why this priority**: Every real signed-in user in Sprint 1 has zero conversations until Sprint 2 (`003-direct-messages-and-text-core`) delivers real messaging; authentic, calm empty states give first-time users a polished, honest landing experience aligned with `001-accounts-and-sessions` (`INV-10`) and Constitution Principle I.

**Independent Test**: Register a brand-new account and sign in on both desktop and mobile viewports (with zero conversations), verify authentic empty states appear with zero fabricated conversations and zero disabled/dead search, filter, or group-creation controls, then supply sample conversations through the integration seam on desktop with nothing selected and verify the right panel displays the calm unselected guidance while the sidebar lists the conversations.

**Acceptance Scenarios**:

1. **AC-3.1 (Desktop zero-conversation empty state preserves split layout without duplication):** **Given** a user has just registered with zero conversations on a desktop-sized screen, **When** they view the main screen, **Then** the split layout remains visible side by side: the left sidebar displays a concise `"No conversations yet"` empty state and the right panel displays a calm, clear empty state containing only explanatory text on how to search the directory for a person or create a new group, without repeating identical paragraphs in both panes, without duplicate `"Account settings"` or `"Manage display name"` shortcuts inside the empty state, without fabricated demo chats, and without non-functional placeholder controls (`INV-2`, `INV-5`).
2. **AC-3.2 (Mobile zero-conversation empty state provides calm guidance in single-pane view):** **Given** a user has just registered with zero conversations on a mobile-sized screen, **When** they view the main screen, **Then** the single-pane conversation list view displays the account header (with `"Account settings"` and `"Sign out"`) alongside `"No conversations yet"` and calm, clear explanatory text on how to search the directory for a person or create a new group, with zero duplicate settings shortcuts inside the empty state, zero fabricated demo chats, and zero non-functional placeholder controls (`INV-2`, `INV-5`).
3. **AC-3.3 (Desktop unselected state with existing conversations guides next steps):** **Given** a signed-in user has one or more conversations and has not selected a conversation on desktop, **When** they view the main screen, **Then** the left sidebar shows the conversation list and the right panel displays a calm, clear empty state explaining how to select a conversation, search the directory for a person, or create a new group, with zero non-functional placeholder controls (`INV-5`).

---

### Edge Cases

- **Dynamic desktop ↔ mobile viewport resize and orientation change:** Resizing the browser window or rotating a device between desktop and mobile proportions while a conversation is active preserves that exact active conversation (transitioning seamlessly between split view and WhatsApp-style single-pane mobile conversation view); resizing while no conversation is selected preserves the unselected state (transitioning cleanly between split view with right-panel empty state and single-pane conversation list).
- **Mobile browser Back vs. on-screen Back (`←`) and cold direct links:** Selecting a conversation from the list opens it cleanly; switching directly from conversation A to conversation B replaces the current navigation entry so no chat-to-chat history stack accumulates. Activating either the on-screen header back arrow (`←`) or the browser/phone Back button returns directly to the unselected conversation list in one step without history loops. If a user opens a conversation via a cold direct link with no prior list entry in the session history, activating the on-screen `←` Back control still navigates to the unselected conversation list rather than exiting RealTimeChat.
- **Direct navigation or full-page reload to an unknown, invalid, or unavailable conversation (or an active conversation becoming unavailable):** Opening or reloading a direct link pointing to a conversation that does not exist, is malformed, or is unavailable to the signed-in user—or losing access to an active conversation while open—redirects cleanly to the unselected state (conversation list on mobile; sidebar plus unselected empty state on desktop) and displays a brief, dismissible, neutral English notice (e.g., `"That conversation is not available."`) with zero cryptic errors, zero leakage of private data, and without revealing whether the conversation ever existed.
- **Desktop view with zero conversations:** Both the left sidebar and right panel remain visible side by side with zero overlap or horizontal overflow; the left sidebar shows `"No conversations yet"` and the right panel shows the calm guidance explaining how to search the directory for a person or create a new group without duplicating identical text across both panes.
- **Long display names and long conversation titles:** Display names up to the 50-Unicode-character maximum (`001-accounts-and-sessions` `INV-1`), including keyboard emojis or continuous unspaced strings, and long conversation titles truncate cleanly with visual ellipsis without overflowing their containers or pushing Account settings, Sign out, or mobile Back controls off-screen.
- **Re-selecting the already-active conversation:** Clicking, tapping, or activating the currently selected conversation row is idempotent—it produces no visual flicker, preserves scroll/focus context inside the active panel, and does not push a duplicate navigation history entry.
- **Signing out from the shell header or another open tab while a conversation is active:** Triggering Sign out from the shell header—or signing out in another browser tab sharing the same session—immediately clears the active conversation state and redirects to the sign-in screen; attempting browser Back or reopening the direct conversation link afterward exposes zero cached shell or conversation data.
- **Narrow mobile (320px) and wide desktop viewports:** At 320px mobile width and across standard desktop widths, horizontal overflow remains strictly zero, text stays legible without clipping controls, and primary interactive controls (including the mobile Back button) retain touch targets of at least 44x44px.
- **Account settings round trip:** Navigating from the shell header to the dedicated Account settings view (`001-accounts-and-sessions`), updating the display name, and clicking `"Back to app"` always returns to the main shell root (unselected state on desktop; conversation list on mobile), regardless of whether a conversation was open beforehand, displaying the updated `display_name` immediately in the header with `@username` unchanged (preserving its original letter casing).
- **Escape key handling:** Pressing `Escape` while a conversation is active and keyboard focus is not inside a text input deselects the active conversation (returning to the unselected desktop state or mobile conversation list); pressing `Escape` when focus is inside a text input is ignored by the shell so future composer and search interactions keep standard input ergonomics; pressing `Escape` when no conversation is already active is a safe no-op.
- **Unauthenticated direct access:** Visiting the main shell or a direct conversation link without an active session (or after session expiration/revocation) displays zero shell chrome or conversation data and redirects directly to sign-in; while session validity is still being checked on initial load, only a neutral `"Checking your session..."` status appears with zero shell or conversation data.

---

## Requirements *(mandatory)*

### Mathematical & Business Invariants

- **INV-1 (Authenticated Shell Access & Zero Data Leakage — continuity with `001` `INV-11`):** For any navigation request `r` targeting the main shell or any conversation view `c`, `has_active_session(r) == false => rendered_shell_data(r) == ∅ ∧ rendered_conversation_data(r) == ∅ ∧ redirect(r) == sign_in`. This holds for direct navigation, page reload, browser Back after sign-out, session inactivity expiration, global revocation after password reset, and multi-tab sign-out sharing the same session.
- **INV-2 (Viewport Layout Duality & Zero Horizontal Overflow):** For every viewport width `w >= 320px`, `horizontal_overflow(w) == 0`. Let `mode(w) in {desktop, mobile}` denote the layout mode:
  - When `mode(w) == desktop`: `visible(sidebar) == true ∧ visible(right_panel) == true ∧ overlap(sidebar, right_panel) == false ∧ visible(back_control) == false`, regardless of whether `conversation_count == 0` or `conversation_count > 0`. When `conversation_count == 0`, `copy(sidebar_empty) == "No conversations yet"` and `copy(right_panel_empty) != copy(sidebar_empty)`.
  - When `mode(w) == mobile`: strictly one WhatsApp-style single-pane view fills the mobile viewport (never browser fullscreen mode) at any moment—`selected_id == null => (visible(conversation_list) == true ∧ visible(active_conversation) == false)` and `selected_id != null => (visible(conversation_list) == false ∧ visible(active_conversation) == true ∧ visible(back_control) == true)`.
- **INV-3 (Active Selection Preservation Across Viewport Transitions & One-Step Back Navigation):** Let `selected_id in {null} ∪ available_conversation_ids` represent the active selection state.
  - Across any viewport resize or orientation change transitioning between `desktop` and `mobile`: `selected_id_after == selected_id_before`.
  - Zero chat-to-chat history stack: `location_selection == selected_id`. Selecting a conversation from `selected_id == null` moves cleanly to it; switching from conversation `A` to `B` replaces the current navigation entry (`chat_history_stack_depth <= 1`); re-selecting the current `selected_id` adds `0` new navigation history entries; and activating either the mobile header `←` Back control or browser/phone Back from `selected_id != null` returns directly to `selected_id = null` in `1` step with `0` history loops. On cold direct-link entries with no prior in-app list entry, activating mobile `←` Back navigates to `selected_id = null` without exiting RealTimeChat.
  - Invalid or unavailable target: for any direct navigation, reload, or open state targeting `requested_id not in available_conversation_ids`, `selected_id := null` via clean redirect (to the conversation list on mobile or sidebar + unselected empty state on desktop) showing a brief, dismissible, neutral English notice (e.g., `"That conversation is not available."`) with `cryptic_errors == 0`, `existence_leakage == 0`, and `leaked_private_data == 0`.
- **INV-4 (Live Identity Continuity & Dedicated Account Settings Seam — continuity with `001` `INV-1`, `INV-2`, `INV-10`):** Whenever the shell header is visible, it MUST render `header_display_name == account.display_name` (the authoritative persisted value from `001-accounts-and-sessions`, up to 50 Unicode code points, visually preserving consecutive internal spaces and truncating cleanly without layout breakage), `header_username == "@" + account.username` (immutable, original letter casing preserved), a link to the dedicated Account settings view, and a Sign out action. After updating `account.display_name` in Account settings and selecting `"Back to app"`, the returned view is always the main shell root (`selected_id = null`) and satisfies `header_display_name == updated_display_name` immediately with `header_username` unchanged.
- **INV-5 (Zero Fake Controls, Zero Demo Data & Strict Text-Only Scope — Constitution Principle I):** For every real signed-in production user in Sprint 1, `visible_conversations(user) == []` and `fabricated_demo_chats == 0`. Across the sidebar, header, empty states, and conversation panel: `disabled_search_inputs == 0`, `inactive_filter_chips == 0` (`All`, `Direct messages`, `Groups`, `Unread` belong to `004`), `dead_new_group_buttons == 0` (group creation belongs to `008`), `empty_state_duplicate_settings_actions == 0` (`"Account settings"` lives strictly in the sidebar/conversation-list header), and `prohibited_media_controls == 0`. Automated verification exercises populated selection and navigation exclusively through a clean conversation-data integration seam without exposing synthetic conversations to real users.
- **INV-6 (Keyboard Operability, Focus Placement/Restoration & WCAG 2.2 AA — Constitution Principle II):** All shell landmarks, controls, and copy satisfy: `ui_language == English`, `text_contrast >= 4.5:1`, `touch_target(back_control) >= 44x44px`, `touch_target(primary_controls) >= 44x44px`, visible keyboard focus indicators on all interactive elements, and semantic landmarks separating sidebar/list navigation from the main active conversation region. On mobile, opening a conversation moves keyboard focus automatically to the conversation title heading (with the `←` Back control immediately preceding it in reading and tab order), and activating on-screen `←` Back restores keyboard focus back to the conversation list or originating trigger. Pressing `Escape` satisfies: `(selected_id != null ∧ !focus_in_text_input) => selected_id := null`, while `(focus_in_text_input) => selected_id unchanged`.

---

### Functional Requirements

#### Authentication Guard & Session Termination

- **FR-001**: The system MUST restrict access to the main application shell and any active conversation view exclusively to users with an active, non-revoked session; while session validity is being checked on initial load, only a neutral `"Checking your session..."` status with zero shell or conversation data may be shown, and unauthenticated visitors MUST be redirected to the sign-in screen with zero shell chrome or conversation data rendered. *(Covers AC-1.1, AC-2.1, INV-1)*
- **FR-002**: When a user signs out from the shell header, when their session expires or is revoked, or when sign-out occurs in another open browser tab sharing the same session, the system MUST immediately clear any active conversation state and redirect to the sign-in screen so browser Back or direct conversation links reveal zero cached private views. *(Covers INV-1)*

#### Desktop Split Layout

- **FR-003**: On desktop-sized viewports, the system MUST render the left conversation sidebar and the right active conversation panel simultaneously side by side without overlap or horizontal overflow, both when conversations exist and when the user has zero conversations. *(Covers AC-1.1, AC-3.1, AC-3.3, INV-2)*
- **FR-004**: When a signed-in user selects a conversation from the left sidebar on desktop, the system MUST keep the sidebar visible on the left, visibly mark the selected conversation as active, and fill the right panel with the active conversation's header (showing its title) and conversation panel area. *(Covers AC-1.1, INV-2)*
- **FR-005**: When a signed-in user switches to another conversation on desktop, the system MUST update the right panel to the newly selected conversation while keeping the sidebar visible and MUST replace the current navigation entry so no chat-to-chat history stack accumulates; re-selecting the already-active conversation MUST be idempotent without flicker or duplicate navigation history entries. *(Covers AC-1.2, INV-3)*

#### Mobile Single-Pane Navigation

- **FR-006**: On mobile-sized viewports (down to 320px width), the system MUST display strictly one WhatsApp-style single-pane view at a time (filling the mobile viewport, never invoking browser fullscreen mode) with zero horizontal overflow: either the conversation list view (with the user's identity, Account settings link, and Sign out control) OR the active conversation view (showing only the minimal conversation header with its `←` Back control and title, and the active conversation panel). *(Covers AC-2.1, AC-2.2, INV-2)*
- **FR-007**: When a signed-in user taps or activates a conversation in the mobile list, the system MUST open that conversation in the single-pane mobile view with a clearly labeled `←` Back control (touch target at least 44x44px) immediately preceding the conversation title heading in reading and tab order. *(Covers AC-2.2, INV-2, INV-6)*
- **FR-008**: Activating either the on-screen mobile `←` Back control or the browser/phone Back button from an open conversation MUST return directly to the single-pane conversation list in one step without chat-to-chat history stacks or loops; on cold direct-link entries with no prior list entry in session history, activating the on-screen `←` Back control MUST still navigate to the unselected conversation list rather than exiting RealTimeChat. *(Covers AC-2.3, INV-3)*

#### Viewport Transitions, History Sync & Direct Navigation

- **FR-009**: The system MUST preserve the current active conversation selection (or unselected state) across dynamic desktop ↔ mobile viewport resizes and device orientation changes. *(Covers AC-1.1, AC-2.2, INV-3)*
- **FR-010**: The system MUST keep the active conversation selection synchronized with the browser navigation location and history so full-page reloads reflect the active state deterministically, switching conversations replaces the current entry without building a chat-to-chat history stack, and Back returns directly to the unselected state in one step without history loops. *(Covers AC-1.2, AC-2.3, INV-3)*
- **FR-011**: Direct navigation or full-page reload targeting an unknown, malformed, or unavailable conversation (or losing access to an active conversation while open) MUST redirect cleanly to the unselected state (conversation list on mobile; sidebar with unselected empty state on desktop) and display a brief, dismissible, neutral English notice (for example, `"That conversation is not available."`) with zero cryptic error messages, zero private data leakage, and without revealing whether the conversation ever existed. *(Covers INV-1, INV-3)*

#### Empty States & Authentic Scope Enforcement

- **FR-012**: When a signed-in user has zero conversations on a desktop-sized viewport, the left sidebar MUST display the concise empty state `"No conversations yet"` and the right panel MUST display a calm, clear empty state containing only explanatory text on how to search the directory for a person or create a new group, without repeating identical paragraphs across both panes and without duplicate `"Account settings"` or `"Manage display name"` shortcuts inside the empty state. *(Covers AC-3.1, INV-2, INV-5)*
- **FR-013**: When a signed-in user has zero conversations on a mobile-sized viewport, the single-pane conversation list view MUST display `"No conversations yet"` alongside calm, clear explanatory text on how to search the directory for a person or create a new group, without duplicate `"Account settings"` or `"Manage display name"` shortcuts inside the empty state. *(Covers AC-3.2, INV-2, INV-5)*
- **FR-014**: When a signed-in user has one or more conversations on a desktop-sized viewport and no conversation is selected, the right panel MUST display a calm, clear empty state explaining how to select a conversation, search the directory for a person, or create a new group. *(Covers AC-3.3, INV-5)*
- **FR-015**: The system MUST never display fabricated demo conversations to real signed-in users, and the sidebar, header, empty states, and conversation panel MUST NOT contain disabled or fake search inputs, inactive filter chips (`All`, `Direct messages`, `Groups`, `Unread`), dead `"New group"` buttons, duplicate `"Account settings"` / `"Manage display name"` actions inside the empty states, or any prohibited media or out-of-scope controls. *(Covers AC-3.1, AC-3.2, AC-3.3, INV-5)*
- **FR-016**: The shell MUST provide a clean conversation-data integration seam allowing automated verification to exercise populated desktop split selection, mobile single-pane conversation opening, Back navigation, and unknown-conversation redirects without exposing synthetic conversations to real users. *(Covers AC-1.1, AC-2.2, AC-2.3, INV-5)*

#### Identity Continuity & Account Settings Integration

- **FR-017**: The sidebar/conversation-list header MUST display the signed-in user's authoritative `display_name` (from `001-accounts-and-sessions`, visually preserving consecutive internal spaces without collapsing them), immutable `@username` preserving original letter casing, a navigation link to the dedicated Account settings view, and a Sign out action. *(Covers AC-1.1, AC-2.1, INV-4)*
- **FR-018**: Long `display_name` values (up to 50 Unicode characters, including emojis and unspaced strings) and long conversation titles MUST truncate cleanly without causing horizontal overflow or pushing controls off-screen at any supported viewport width down to 320px. *(Covers INV-2, INV-4)*
- **FR-019**: Navigating from the shell header to the dedicated Account settings view (`001-accounts-and-sessions`), saving a valid display name update, and activating `"Back to app"` MUST always return the user to the main shell root (unselected state on desktop; conversation list on mobile), displaying the updated `display_name` immediately while keeping `@username` unchanged. *(Covers INV-4)*

#### Accessibility, Keyboard Operability & Language

- **FR-020**: All shell regions and interactive controls MUST meet WCAG 2.2 AA standards, including semantic landmarks distinguishing the conversation sidebar/list from the active conversation region, visible focus indicators, minimum 4.5:1 text contrast, and minimum 44x44px touch targets on the mobile `←` Back control and primary interactive controls. *(Covers INV-6)*
- **FR-021**: When a conversation opens in the mobile single-pane view, the system MUST move keyboard focus automatically to the conversation title heading inside the active conversation header (with the `←` Back control immediately preceding it in reading and tab order); activating the mobile on-screen `←` Back control MUST restore keyboard focus cleanly to the conversation list or the originating conversation trigger when present. *(Covers AC-2.2, AC-2.3, INV-6)*
- **FR-022**: Pressing `Escape` while an active conversation is selected and keyboard focus is not inside a text input MUST deselect the active conversation (returning to the unselected desktop state or mobile conversation list); pressing `Escape` while focus is inside a text input MUST NOT alter the active conversation selection; pressing `Escape` when no conversation is selected MUST be a safe no-op. *(Covers INV-6)*
- **FR-023**: 100% of user-facing labels, headings, empty states, control names, and accessible descriptions introduced by this specification MUST be written in English. *(Covers AC-3.1, AC-3.2, AC-3.3, INV-6)*

---

### Key Entities *(conceptual only — no storage or implementation details)*

- **Signed-In Shell Context**: Represents the authenticated viewer's active shell session.
  - Attributes: authoritative `display_name` (from `001-accounts-and-sessions` `INV-1`, 1–50 Unicode characters, mutable), immutable `username` (original casing preserved, displayed with `@`), session validity state (`active` or terminated).
  - Relationships: drives header identity display, gates access to the shell and Account settings navigation, and exposes Sign out.
- **Conversation Summary (Integration Seam Item)**: Minimal read-only representation of a conversation entry supplied to the shell sidebar and mobile list (empty for real production users in Sprint 1; populated via the integration seam in automated verification and backed by real conversations starting in `003-direct-messages-and-text-core`).
  - Attributes: unique conversation identifier, `title` (display name of the conversation, truncating cleanly when long).
  - Relationships: belongs to the signed-in user's conversation list; at most one item may be the **Active Conversation Selection** at any time.
- **Shell Navigation State**: Tracks the user's current view state within the responsive shell.
  - Attributes: `selected_conversation_id` (nullable identifier synchronized with navigation history/location without building a chat-to-chat stack), `viewport_mode` (`desktop` or `mobile`), optional dismissible unavailable-conversation notice state.
  - Relationships: determines whether both split panels are shown (desktop) or strictly one WhatsApp-style single-pane panel is shown (mobile), and governs one-step Back navigation and empty-state display.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001 (Desktop split integrity):** 100% of desktop conversation selections keep the left sidebar visible alongside the right active conversation panel simultaneously without overlap or horizontal overflow.
- **SC-002 (Mobile single-pane & one-step Back navigation):** 100% of mobile conversation selections open in a WhatsApp-style single-pane mobile view (never browser fullscreen mode) with a clearly visible `←` Back control (at least 44x44px) immediately preceding the conversation title heading, move initial focus to the conversation title heading, and 100% of Back activations (on-screen `←` or browser/phone Back, including cold direct-link entries) return directly to the conversation list in one step without chat-to-chat history stacks or loops.
- **SC-003 (Authentic empty states & zero fake or duplicate controls):** 100% of zero-conversation accounts and unselected desktop views present calm, clear English guidance text on searching the directory or creating a new group, with 0 fake demo conversations, 0 duplicate `"Account settings"` / `"Manage display name"` shortcuts inside the empty states, and 0 non-functional placeholder controls.
- **SC-004 (Viewport transition preservation & safe invalid fallback):** 100% of desktop ↔ mobile viewport transitions preserve selection state, and 100% of unknown/invalid/unavailable conversation links redirect cleanly to the unselected state with a brief, dismissible, neutral English notice, 0 cryptic errors, and 0 existence or private data leakage.
- **SC-005 (Access protection & live identity continuity):** 100% of unauthenticated or post-sign-out accesses expose 0 shell or conversation data, and 100% of `"Back to app"` returns after display name updates in Account settings land on the main shell root reflecting the updated `display_name` immediately with `@username` unchanged.
- **SC-006 (Responsive overflow, accessibility & language compliance):** 0 horizontal overflow from 320px mobile to standard desktop viewports, 100% WCAG 2.2 AA compliance (keyboard navigation, mobile open focus placement and `←` Back focus restoration, `Escape` deselect, visible focus, contrast at least 4.5:1, semantic landmarks, primary touch targets at least 44x44px), and 100% English UI copy.

---

## Assumptions

- **A-001 (Desktop vs. mobile breakpoint deferred to planning):** Exact viewport width separating desktop split mode from mobile single-view mode is deferred to `/speckit-plan`; this specification requires only clean behavioral duality across desktop-sized and mobile-sized screens down to 320px width.
- **A-002 (Zero real conversations in Sprint 1):** Because direct messages and groups arrive in `003-direct-messages-and-text-core` and `008-groups-creation-and-membership`, every real signed-in production user has zero conversations during Sprint 1. Empty-state guidance explains searching the directory and creating a new group honestly without presenting disabled controls or implying those flows are already interactive inside the shell.
- **A-003 (Conversation panel content during Sprint 1):** When a conversation is selected via the integration seam in Sprint 1 verification, the active conversation panel displays the conversation header (title and, on mobile, `←` Back control) and an open panel container ready to receive real message feeds and composers starting in `003-direct-messages-and-text-core`, with zero fabricated messages or composer controls.
- **A-004 (Replaces minimal authenticated landing view from `001`):** This responsive shell fulfills and replaces the minimal authenticated main view seam defined in `001-accounts-and-sessions` (`INV-10`), preserving immediate access to `display_name`, `@username`, Account settings, and Sign out.
- **A-005 (Exact English microcopy flexibility):** Except for required literals referenced by this specification and upstream docs (`"No conversations yet"`, `"Back"`, `"Back to app"`, `"Account settings"`, `"Sign out"`, `"Checking your session..."`), exact supportive wording inside empty states and the brief dismissible neutral unavailable-conversation notice (e.g., `"That conversation is not available."`) may be refined during planning/implementation as long as it remains calm, clear, neutral, honest, and 100% in English.
- **A-006 (Multi-tab sign-out detection continuity):** Consistent with `001-accounts-and-sessions` (`A-009`), signing out in another browser tab sharing the same session clears access and redirects to sign-in upon reload, protected action, or active session-revocation sync without exposing cached shell or conversation data.

---

## Out of Scope

The following capabilities are explicitly excluded from `002-responsive-app-shell`:

- **Real conversation persistence, backend conversation/message APIs, open directory search execution, starting/reopening direct messages, and composing/sending/viewing real messages** (`003-direct-messages-and-text-core`).
- **Unified live-sorted sidebar previews, activity timestamps, unread badges, quick filters (`All`, `Direct messages`, `Groups`, `Unread`), combined sidebar search bar, `"Unread messages"` dividers, and `"Jump to latest"` scrolling** (`004-realtime-sidebar-and-navigation`).
- **Hiding and clearing direct messages** (`005-dm-hide-and-clear`).
- **Blocking, unblocking, and blocked-users list management** (`006-blocking-and-privacy`).
- **Message editing, message deletion, quoted replies, and in-conversation search** (`007-message-actions-and-search`).
- **Creating and managing group conversations, including `"New group"` flows, member additions, roles, departures, and read-only history** (`008-groups-creation-and-membership` and `009-groups-governance-and-departures`).
- **Online presence, `"Last seen"`, typing indicators, and delivery/read receipts** (`010-presence-typing-and-receipts`).
- **Full cross-device conversation synchronization and offline recovery queues** (`011-persistence-and-multi-device-sync` and `012-offline-recovery`).
- **Embedding Account settings inside the split panel:** Account settings remains the dedicated view established in `001-accounts-and-sessions`, accessed from the shell header with its `"Back to app"` control returning to the shell.
- **All prohibited media and out-of-scope features from Constitution Principle I:** images, photos, graphics, files, documents, attachments, voice notes, audio clips, voice/video calls, stickers, animated GIFs, rich link previews, emoji reactions, pinned messages, global message search, rich text formatting, self-chat, disappearing messages, reply threads, sub-channels, multi-channel communities, bots, polls, temporary status stories, and moderation/reporting/analytics dashboards.
