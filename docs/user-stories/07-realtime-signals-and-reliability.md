# Epic 7 — Real-time indicators, receipts, and everyday reliability

**Date:** 21 December 2026  
**Stories:** `US-35` to `US-40`

---

## US-35: Receive live updates without reloading

- **Epic:** Real-time indicators, receipts, and everyday reliability
- **Priority:** High
- **Story points:** 5
- **Target sprint:** Sprint 3 (`004-realtime-sidebar-and-navigation`)
- **Dependencies:** US-28, US-31, US-32, US-16

**Story:** As a user actively using RealTimeChat, I want messages, edits, deletions, group changes, and sidebar updates to appear immediately without refreshing, so that every conversation feels truly live.

### Acceptance criteria

#### Scenario 1: Instant message arrival and sidebar reordering
- **Given** user A and user B are signed in simultaneously
- **When** user A sends a new message to user B (in a direct message or shared group)
- **Then** the message appears instantaneously inside user B's open conversation and moves that conversation to the top of user B's sidebar without reloading

#### Scenario 2: Instant edits, deletions, and quoted-reply updates
- **Given** two participants are viewing the same conversation
- **When** an author edits or deletes a message within 15 minutes
- **Then** the updated text with the "Edited" label, or the "This message was deleted" placeholder (along with any affected quoted previews), updates live on the other participant's screen

#### Scenario 3: Instant group governance updates
- **Given** multiple active members have a group open
- **When** an Admin renames the group, adds a member, removes a member, promotes or demotes an Admin, or someone leaves
- **Then** the header, member list, centered system notice, and read-only status (for departing members) update instantaneously for everyone affected

---

## US-36: See live typing indicators in direct messages and groups

- **Epic:** Real-time indicators, receipts, and everyday reliability
- **Priority:** Medium
- **Story points:** 3
- **Target sprint:** Sprint 8 (`010-presence-typing-and-receipts`)
- **Dependencies:** US-11, US-15, US-06

**Story:** As a participant in a conversation, I want to see when someone else is actively typing a message, so that I know a reply is on the way.

### Acceptance criteria

#### Scenario 1: Typing indicator in a direct message
- **Given** user A and user B are in an unblocked direct message
- **When** user A begins typing in the composer
- **Then** user B sees "Alex is typing..." (using user A's display name) live in that direct message

#### Scenario 2: Typing indicator for one, two, or more people in a group
- **Given** multiple active members are viewing a group conversation
- **When** one member types
- **Then** others see "[Name] is typing..."
- **And** when two members type simultaneously, others see "[Name 1] and [Name 2] are typing..."
- **And** when three or more members type simultaneously, others see "Several people are typing..."

#### Scenario 3: Typing indicator clears promptly
- **Given** a typing indicator is currently displayed for user A
- **When** user A sends their message, clears their draft, or pauses typing
- **Then** the typing indicator disappears promptly

#### Scenario 4: Typing indicator hidden when blocked in a direct message
- **Given** user A has blocked user B
- **When** either user types in the blocked direct message area
- **Then** no typing indicator is shown to the other user

---

## US-37: Track delivery and read receipts in direct messages

- **Epic:** Real-time indicators, receipts, and everyday reliability
- **Priority:** High
- **Story points:** 3
- **Target sprint:** Sprint 8 (`010-presence-typing-and-receipts`)
- **Dependencies:** US-28, US-35

**Story:** As a sender in a direct message, I want to see whether my message is Sent, Delivered, or Read, so that I know it arrived safely and whether the other person has seen it.

### Acceptance criteria

#### Scenario 1: Full progression from Sent to Delivered to Read
- **Given** user A sends a direct message to user B while no block is active
- **When** the message is saved safely
- **Then** user A sees the status **Sent** on that message
- **And** once the message reaches user B's account/device, the status updates live to **Delivered**
- **And** once user B opens and views the conversation, the status updates live to **Read**

#### Scenario 2: Recipient offline holds message at Sent until reached
- **Given** user B is currently offline
- **When** user A sends a direct message to user B
- **Then** the message shows **Sent** until it reaches user B upon reconnection, at which point it updates to **Delivered** (and **Read** once viewed)

---

## US-38: Track delivery and read receipts with reader details in groups

- **Epic:** Real-time indicators, receipts, and everyday reliability
- **Priority:** High
- **Story points:** 5
- **Target sprint:** Sprint 8 (`010-presence-typing-and-receipts`)
- **Dependencies:** US-15, US-28, US-35

**Story:** As a sender in a group conversation, I want to see when my message is Sent, Delivered, or Read by all active members—and inspect exactly who read it and when—so that I know my group updates have been seen.

### Acceptance criteria

#### Scenario 1: Group message transitions to Read only after all active members view it
- **Given** user A sends a message to a group with active members user B and user C
- **When** only user B has viewed the conversation
- **Then** user A's message remains **Delivered** (not yet **Read**)
- **And** once user C also views the conversation, the status updates live to **Read**

#### Scenario 2: Departed or removed members are excluded from Read calculation
- **Given** user A sent a message to a group with active members user B and user C
- **And** user B has already read the message while user C has not
- **When** user C leaves or is removed from the group
- **Then** all remaining active members have now read the message, so its status transitions cleanly to **Read**

#### Scenario 3: Inspecting reader details for a group message
- **Given** user A sent a message inside a group
- **When** user A opens **message details** on that message
- **Then** they see which active members have read the message along with the exact date and time each person read it
- **And** which active members have not yet read it

---

## US-39: Preserve history across sessions and stay consistent across multiple devices

- **Epic:** Real-time indicators, receipts, and everyday reliability
- **Priority:** High
- **Story points:** 8
- **Target sprint:** Sprint 9 (`011-persistence-and-multi-device-sync`)
- **Dependencies:** US-02, US-28

**Story:** As a user switching between visits, windows, or devices, I want everything I do to stay permanently saved and consistent everywhere I am signed in, so that I never see outdated conversations or lose information.

### Acceptance criteria

#### Scenario 1: Full persistence across closing, signing out, and switching devices
- **Given** a user created groups, sent messages, blocked someone, updated their display name, and cleared a direct message
- **When** they close the app, sign out and back in later, or sign in from another device
- **Then** all accounts, settings, display name changes, blocked lists, group memberships, cleared boundaries, and visible message histories remain completely intact

#### Scenario 2: Simultaneous open windows or devices stay consistent
- **Given** a user is signed into the same account in two open windows or devices at once
- **When** they send a message, read an unread conversation, edit or delete a message, clear a direct message, or block someone in the first window
- **Then** the second window updates promptly to reflect the exact same state

---

## US-40: Handle temporary loss of internet connection and automatic reconnection

- **Epic:** Real-time indicators, receipts, and everyday reliability
- **Priority:** High
- **Story points:** 8
- **Target sprint:** Sprint 9 (`012-offline-recovery`)
- **Dependencies:** US-28, US-35

**Story:** As a user on an unstable connection, I want clear offline feedback, honest message failure handling with a Retry button, and automatic catch-up when reconnecting, so that no message is ever lost silently or falsely shown as sent.

### Acceptance criteria

#### Scenario 1: Visible offline notice when connectivity drops
- **Given** a user is using RealTimeChat with an active connection
- **When** their internet connection drops temporarily
- **Then** a clear, calm offline notice appears inside the interface letting them know they are disconnected

#### Scenario 2: Messages attempted while offline show Not sent with Retry
- **Given** the user is currently offline
- **When** they type a valid message and attempt to send it
- **Then** the message appears locally inside the conversation clearly marked **"Not sent"** with an explicit **Retry** option
- **And** it is never silently discarded and never falsely marked as **Sent**

#### Scenario 3: Automatic catch-up and manual retry upon reconnection
- **Given** the user was temporarily offline with one **"Not sent"** message while another participant sent two new messages
- **When** internet connectivity returns
- **Then** the offline notice clears automatically
- **And** the two missed incoming messages (plus any edits, deletions, or group changes) synchronize automatically without requiring a reload
- **And** clicking or tapping **Retry** on the **"Not sent"** message sends it cleanly and updates its status to **Sent**
