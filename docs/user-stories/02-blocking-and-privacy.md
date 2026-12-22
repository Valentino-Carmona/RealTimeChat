# Epic 2 — Blocking and privacy

**Date:** 21 December 2026  
**Stories:** `US-06` to `US-09`

---

## US-06: Block another user discreetly

- **Epic:** Blocking and privacy
- **Priority:** High
- **Story points:** 5
- **Target sprint:** Sprint 4 (`006-blocking-and-privacy`)
- **Dependencies:** US-02, US-11, US-28

**Story:** As a user, I want to block another user discreetly, so that they cannot contact me via direct message, see my online presence, or add me to groups without being alerted.

### Acceptance criteria

#### Scenario 1: Discreet block stops direct messaging in both directions
- **Given** user A and user B have an existing direct message conversation
- **When** user A blocks user B from user B's profile or the direct message menu
- **Then** user B receives no notification announcing the block
- **And** user A's direct message composer is replaced or accompanied by a clear notice stating that user B is blocked, with an option to unblock to resume chatting
- **And** neither user A nor user B can send new direct messages to each other
- **And** any message user B attempts to send in that direct message is not delivered to user A

#### Scenario 2: Past direct message history remains visible
- **Given** user A and user B exchanged messages before user A blocked user B
- **When** either user opens their direct message conversation while the block is active
- **Then** all messages sent prior to the block remain visible to both (unless either user clears the conversation on their own side)

#### Scenario 3: Presence and typing indicators hidden between both users
- **Given** user A has blocked user B
- **When** either user opens their direct message conversation while the other is online or typing
- **Then** neither user sees the other's "Online" status, "Last seen" date and time, or typing indicator

#### Scenario 4: Editing and deleting prior direct message messages disabled while blocked
- **Given** user A sent a direct message to user B 3 minutes ago (within the 15-minute window)
- **And** user A subsequently blocks user B
- **When** user A or user B attempts to edit or delete their own previous message inside that blocked direct message
- **Then** the edit and delete actions are unavailable and refused while the block remains active

---

## US-07: Enforce blocking rules in groups

- **Epic:** Blocking and privacy
- **Priority:** High
- **Story points:** 2
- **Target sprint:** Sprint 6 (`008-groups-creation-and-membership`)
- **Dependencies:** US-06, US-15, US-17

**Story:** As a user who blocked someone, I want to prevent them from pulling me into new or existing groups while keeping my already shared groups usable, so that blocking follows the familiar WhatsApp behavior.

### Acceptance criteria

#### Scenario 1: Blocked user cannot add the blocker to a new group
- **Given** user A has blocked user B
- **When** user B attempts to create a new group that includes user A
- **Then** the application prevents adding user A and displays a clear refusal notice

#### Scenario 2: Blocked user cannot add the blocker to an existing group
- **Given** user A has blocked user B
- **And** user B is an Admin of an existing group where user A is not a member
- **When** user B tries to add user A to that group
- **Then** the addition is prevented with a clear refusal notice

#### Scenario 3: Existing shared groups stay completely normal for both
- **Given** user A and user B are already members of the same group before user A blocks user B
- **When** user A blocks user B and either participant sends messages inside that shared group
- **Then** both continue seeing all messages, edits, deletions, and system notices normally inside the shared group
- **And** both remain able to participate in that shared group as usual

---

## US-08: View and manage the blocked users list

- **Epic:** Blocking and privacy
- **Priority:** Medium
- **Story points:** 2
- **Target sprint:** Sprint 4 (`006-blocking-and-privacy`)
- **Dependencies:** US-06

**Story:** As a user, I want to see a dedicated list of everyone I have blocked, so that I can review my privacy choices and unblock people easily whenever I decide to.

### Acceptance criteria

#### Scenario 1: Viewing currently blocked users
- **Given** a user has blocked two people
- **When** they open the blocked users section in account settings
- **Then** both blocked users appear with their display name, unique username, and an Unblock action

#### Scenario 2: Empty blocked list state
- **Given** a user has not blocked anyone
- **When** they open the blocked users section in account settings
- **Then** a clear, friendly empty state explains that no users are currently blocked

#### Scenario 3: Updated display name reflected in blocked list
- **Given** user A blocked user B when user B's display name was "Sam"
- **When** user B changes their display name to "Samantha"
- **Then** user A's blocked users list displays "Samantha" alongside user B's unchanged unique username

---

## US-09: Unblock a previously blocked user

- **Epic:** Blocking and privacy
- **Priority:** High
- **Story points:** 3
- **Target sprint:** Sprint 4 (`006-blocking-and-privacy`)
- **Dependencies:** US-06, US-08

**Story:** As a user, I want to unblock someone I previously blocked, so that we can resume normal messaging, presence visibility, and group interactions going forward.

### Acceptance criteria

#### Scenario 1: Unblocking restores direct messaging and indicators
- **Given** user A has blocked user B
- **When** user A unblocks user B from either the blocked users list or the direct message header/notice
- **Then** user B is removed from user A's blocked users list
- **And** both users can send new direct messages to each other again
- **And** online status, "Last seen", typing indicators, and adding each other to groups work normally again

#### Scenario 2: Messages attempted while blocked are never delivered retroactively
- **Given** user B tried to send messages to user A during the period the block was active
- **When** user A later unblocks user B
- **Then** none of those blocked message attempts appear in user A's conversation or arrive retroactively

#### Scenario 3: Pre-block history remains intact after unblocking
- **Given** user A and user B shared direct messages before the block
- **When** user A unblocks user B
- **Then** their pre-block direct message history remains visible to both (unless previously cleared by either side)
