# Epic 5 — Interface layout, navigation, and unified sidebar

**Date:** 21 December 2026  
**Stories:** `US-23` to `US-27`

---

## US-23: Navigate the split layout on desktop and mobile screens

- **Epic:** Interface layout, navigation, and unified sidebar
- **Priority:** High
- **Story points:** 3
- **Target sprint:** Sprint 1 (`002-responsive-app-shell`)
- **Dependencies:** US-02

**Story:** As a signed-in user, I want a clear split layout that adapts comfortably to both desktop and mobile screens, so that I can move between conversations smoothly regardless of the device I use.

### Acceptance criteria

#### Scenario 1: Desktop split view displays sidebar and active conversation together
- **Given** a signed-in user opens RealTimeChat on a desktop-sized screen
- **When** they select a conversation from the left sidebar
- **Then** the conversation sidebar stays visible on the left and the active conversation fills the right panel simultaneously

#### Scenario 2: Mobile layout switches naturally between list and conversation
- **Given** a signed-in user opens RealTimeChat on a mobile-sized screen
- **When** they tap a conversation in the list
- **Then** the conversation opens full screen with a clear Back control to return to the conversation list

#### Scenario 3: Helpful empty states when nothing is selected or no conversations exist
- **Given** a user has just registered with zero conversations, or has not selected a conversation on desktop
- **When** they view the main screen
- **Then** a calm, clear empty state explains how to search the directory for a person or create a new group

---

## US-24: View and track conversations in the unified live-sorted sidebar

- **Epic:** Interface layout, navigation, and unified sidebar
- **Priority:** High
- **Story points:** 3
- **Target sprint:** Sprint 3 (`004-realtime-sidebar-and-navigation`)
- **Dependencies:** US-11, US-15, US-28

**Story:** As a user with several ongoing direct messages and groups, I want them ordered together by most recent activity with clear previews and unread badges, so that I can spot new messages at a glance.

### Acceptance criteria

#### Scenario 1: Unified list reorders live by most recent activity
- **Given** a user has both direct messages and groups in their sidebar
- **When** a new message or group system notice occurs in an older conversation
- **Then** that conversation moves instantaneously to the top of the unified list without requiring a reload

#### Scenario 2: Sidebar row displays essential summary information
- **Given** a conversation appears in the unified sidebar
- **When** the user scans the list
- **Then** each row displays the conversation title (other person's display name for a DM, or group name), a short preview of the latest visible message or system notice, the time or date of latest activity, and an unread count badge whenever unread messages exist

#### Scenario 3: Cleared direct message hides old preview
- **Given** a user cleared a direct message and no new messages have been exchanged since
- **When** the user checks that direct message in their sidebar
- **Then** no cleared message text appears in its preview

#### Scenario 4: Read conversation hides the unread badge
- **Given** a conversation displays an unread count badge
- **When** the user opens and views the unread messages
- **Then** the unread count badge clears cleanly

---

## US-25: Filter conversations in the sidebar

- **Epic:** Interface layout, navigation, and unified sidebar
- **Priority:** Medium
- **Story points:** 2
- **Target sprint:** Sprint 3 (`004-realtime-sidebar-and-navigation`)
- **Dependencies:** US-24

**Story:** As a busy user, I want quick filters for All, Direct messages, Groups, and Unread above my conversation list, so that I can focus on exactly the conversations that need my attention.

### Acceptance criteria

#### Scenario 1: Switching between All, Direct messages, Groups, and Unread
- **Given** a user has a mix of read and unread direct messages and groups
- **When** they select **All**, **Direct messages**, **Groups**, or **Unread**
- **Then** the sidebar displays strictly the conversations matching the chosen filter, still ordered by most recent activity

#### Scenario 2: Unread filter updates live as messages arrive or are read
- **Given** the user currently has the **Unread** filter selected
- **When** a new message arrives in a previously read conversation
- **Then** that conversation appears live under **Unread**
- **And** once the user reads that conversation, it leaves the **Unread** filtered list cleanly

#### Scenario 3: Empty state when a filter has no matches
- **Given** a user has zero unread conversations
- **When** they select the **Unread** filter
- **Then** a friendly empty state tells them they are all caught up

---

## US-26: Search existing conversations and registered users from the sidebar

- **Epic:** Interface layout, navigation, and unified sidebar
- **Priority:** Medium
- **Story points:** 3
- **Target sprint:** Sprint 3 (`004-realtime-sidebar-and-navigation`)
- **Dependencies:** US-10, US-24

**Story:** As a user, I want a single search bar in my sidebar that finds both my existing conversations and registered people, so that I can jump into an existing chat or start a new one without switching screens.

### Acceptance criteria

#### Scenario 1: Searching returns matching conversations and directory users
- **Given** a user has an existing group called "Design Team" and another registered user exists named "Derek"
- **When** the user types "de" into the sidebar search
- **Then** matching existing conversations and matching registered users are presented clearly in labeled sections

#### Scenario 2: Clearing sidebar search restores the previous filtered list
- **Given** the user had the **Groups** filter active and typed a search phrase
- **When** they clear the search box
- **Then** the sidebar returns smoothly to the **Groups** filtered list

#### Scenario 3: Friendly no-results message
- **Given** a user types a phrase matching neither any conversation nor any registered user
- **When** the search completes
- **Then** a clear empty state explains that no conversations or people matched the search

---

## US-27: Navigate unread dividers and scroll history comfortably

- **Epic:** Interface layout, navigation, and unified sidebar
- **Priority:** Medium
- **Story points:** 3
- **Target sprint:** Sprint 3 (`004-realtime-sidebar-and-navigation`)
- **Dependencies:** US-24, US-28

**Story:** As a user catching up on an active conversation, I want a clear marker showing where my unread messages start and steady scrolling when reading older history, so that I never lose my place.

### Acceptance criteria

#### Scenario 1: Unread messages divider marks the first unread message
- **Given** a conversation has 6 unread messages waiting
- **When** the user opens that conversation
- **Then** a visible **"Unread messages"** divider appears directly above the first of those 6 unread messages
- **And** the conversation's unread count badge clears once the unread messages are viewed

#### Scenario 2: Auto-scroll when already at the bottom
- **Given** a user is viewing the bottom (most recent end) of an open conversation
- **When** a new message arrives
- **Then** the new message scrolls gently into view automatically

#### Scenario 3: Reading position preserved when scrolled up
- **Given** a user has scrolled upward to read older messages in an open conversation
- **When** one or more new messages arrive
- **Then** the scroll position stays stable without yanking the user back to the bottom
- **And** a visible **"Jump to latest"** button appears indicating new messages are waiting

#### Scenario 4: Clicking Jump to latest scrolls cleanly to the newest message
- **Given** the **"Jump to latest"** button is displayed because new messages arrived while scrolled up
- **When** the user clicks or taps **"Jump to latest"**
- **Then** the view scrolls immediately to the newest message at the bottom and hides the button
