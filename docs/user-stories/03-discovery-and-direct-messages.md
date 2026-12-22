# Epic 3 — Directory discovery and direct messages

**Date:** 21 December 2026  
**Stories:** `US-10` to `US-14`

---

## US-10: Search the open user directory

- **Epic:** Directory discovery and direct messages
- **Priority:** High
- **Story points:** 2
- **Target sprint:** Sprint 2 (`003-direct-messages-and-text-core`)
- **Dependencies:** US-02

**Story:** As a signed-in user, I want to search any registered user by display name or unique username without needing friend requests, so that I can start conversations quickly with anyone on RealTimeChat.

### Acceptance criteria

#### Scenario 1: Finding registered users by display name or username
- **Given** registered users "Marco Diaz" (username "marco_d") and "Maria Lopez" (username "mlopez") exist
- **When** a signed-in user searches "mar" in the user directory
- **Then** both matching users appear showing their display name and unique username
- **And** no friend request or approval step is required to select them

#### Scenario 2: Case-insensitive partial matching
- **Given** a registered user exists with username "Sofia_2026"
- **When** another user searches "sofia"
- **Then** "Sofia_2026" appears in the search results

#### Scenario 3: No matching users found
- **Given** no registered user matches the entered search phrase
- **When** the search completes
- **Then** a friendly empty state indicates that no users were found

#### Scenario 4: Current user cannot start a chat with themselves from the directory
- **Given** a signed-in user searches their own display name or username
- **When** results are shown
- **Then** their own account is excluded from selectable direct message targets

---

## US-11: Start or reopen a one-on-one direct message

- **Epic:** Directory discovery and direct messages
- **Priority:** High
- **Story points:** 3
- **Target sprint:** Sprint 2 (`003-direct-messages-and-text-core`)
- **Dependencies:** US-10

**Story:** As a signed-in user, I want to start a direct message with another person or reopen our existing one automatically, so that our one-on-one history always lives in a single place.

### Acceptance criteria

#### Scenario 1: Starting a brand-new direct message
- **Given** user A and user B have never exchanged direct messages
- **When** user A selects user B from the directory to start a direct message
- **Then** a new one-on-one conversation opens with a helpful empty prompt inviting them to send the first text message

#### Scenario 2: Reopening an existing direct message never creates duplicates
- **Given** user A and user B already have a direct message conversation
- **When** user A searches for user B in the directory and opens a direct message with them
- **Then** the existing direct message opens with all visible history intact
- **And** no second duplicate conversation is created

#### Scenario 3: Self-chat is strictly disallowed
- **Given** user A is signed in
- **When** they attempt in any way to open a direct message with their own account
- **Then** the action is prevented and no self-chat conversation is created

---

## US-12: Hide a direct message from the sidebar

- **Epic:** Directory discovery and direct messages
- **Priority:** Medium
- **Story points:** 2
- **Target sprint:** Sprint 4 (`005-dm-hide-and-clear`)
- **Dependencies:** US-11, US-24

**Story:** As a user, I want to hide a direct message from my conversation list without deleting it for the other person, so that I can keep my sidebar tidy while staying reachable.

### Acceptance criteria

#### Scenario 1: Hiding affects only the current user's sidebar
- **Given** user A and user B have an active direct message conversation in both sidebars
- **When** user A chooses to hide the direct message from their list
- **Then** the conversation disappears from user A's sidebar immediately
- **And** user B's sidebar and conversation history remain completely unaffected

#### Scenario 2: Reopening a hidden direct message via search preserves history
- **Given** user A hid their direct message with user B without clearing it
- **When** user A searches for user B and opens the direct message again
- **Then** the conversation reopens with all previous messages intact
- **And** it reappears in user A's sidebar

#### Scenario 3: New incoming message brings the hidden conversation back automatically
- **Given** user A hid their direct message with user B
- **When** user B sends a new message in that direct message
- **Then** the conversation automatically reappears at the top of user A's sidebar
- **And** it displays the new message preview and unread count badge

---

## US-13: Clear a direct message on one's own side

- **Epic:** Directory discovery and direct messages
- **Priority:** High
- **Story points:** 5
- **Target sprint:** Sprint 4 (`005-dm-hide-and-clear`)
- **Dependencies:** US-11, US-28, US-34

**Story:** As a user, I want to clear a direct message strictly on my own side, so that I can start from a completely blank slate with that person without wiping their copy of our conversation.

### Acceptance criteria

#### Scenario 1: Clearing empties history strictly for the user who cleared it
- **Given** user A and user B have exchanged 10 messages in their direct message
- **When** user A chooses to clear the conversation and confirms the action
- **Then** user A's conversation view immediately becomes empty, with no old messages or day separators visible
- **And** the conversation preview in user A's sidebar shows no previous message text
- **And** all 10 messages remain completely intact and visible in user B's conversation view

#### Scenario 2: Cleared messages disappear from in-conversation search
- **Given** user A cleared their direct message with user B
- **When** user A searches inside that conversation for a word that appeared in one of the cleared messages
- **Then** zero results are returned

#### Scenario 3: Next message behaves like a fresh start for the clearing user only
- **Given** user A cleared their direct message with user B
- **When** user A or user B sends a new message
- **Then** that message appears as the very first message on user A's side
- **And** it continues the full existing conversation thread on user B's side

#### Scenario 4: Canceling the clear confirmation leaves history untouched
- **Given** user A selects the option to clear a direct message
- **When** they cancel the confirmation prompt
- **Then** no messages are removed and the conversation remains unchanged

---

## US-14: View direct message header and participant presence

- **Epic:** Directory discovery and direct messages
- **Priority:** Medium
- **Story points:** 3
- **Target sprint:** Sprint 8 (`010-presence-typing-and-receipts`)
- **Dependencies:** US-11, US-06

**Story:** As a user in a direct message, I want to see the other person's name and whether they are currently online or when they were last seen, so that I know whether they might respond right away.

### Acceptance criteria

#### Scenario 1: Showing Online status while the other person is active
- **Given** no block exists between user A and user B
- **And** user B is currently signed in and active on RealTimeChat
- **When** user A opens their direct message with user B
- **Then** the conversation header shows user B's display name and unique username
- **And** displays "Online"

#### Scenario 2: Showing Last seen date and time when offline
- **Given** no block exists between user A and user B
- **And** user B is currently offline
- **When** user A opens their direct message with user B
- **Then** the conversation header displays "Last seen" followed by the date and time of user B's last activity

#### Scenario 3: Live transition between Online and Last seen
- **Given** user A is viewing their direct message with user B while user B is online
- **When** user B goes offline or signs out
- **Then** the header status updates promptly to show "Last seen" without requiring user A to reload

#### Scenario 4: Presence hidden whenever a block exists
- **Given** either user A has blocked user B or user B has blocked user A
- **When** either user views the direct message header
- **Then** neither "Online" nor "Last seen" is displayed
