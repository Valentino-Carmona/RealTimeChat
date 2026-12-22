# Epic 4 — Group conversations and governance

**Date:** 21 December 2026  
**Stories:** `US-15` to `US-22`

---

## US-15: Create a new group conversation

- **Epic:** Group conversations and governance
- **Priority:** High
- **Story points:** 5
- **Target sprint:** Sprint 6 (`008-groups-creation-and-membership`)
- **Dependencies:** US-10

**Story:** As a signed-in user, I want to create a group with a name, an optional description, and selected participants, so that multiple people can talk together in one shared text conversation.

### Acceptance criteria

#### Scenario 1: Creating a valid group with minimum participants
- **Given** a signed-in user opens the create-group flow
- **When** they enter a group name of 1 to 100 characters, optionally enter a description up to 500 characters, select at least 1 other registered user (2 total participants including the creator), and confirm
- **Then** the group is created with the creator assigned as Admin and the selected user as Regular Member
- **And** a centered chronological system notice announces who created the group
- **And** the new group appears in every member's unified sidebar

#### Scenario 2: Rejecting invalid group name or description
- **Given** a user is creating a group
- **When** they submit an empty or whitespace-only group name, a group name longer than 100 characters, or a description longer than 500 characters
- **Then** group creation is rejected with a clear message explaining the valid length limits

#### Scenario 3: Enforcing minimum 2 and maximum 100 participants
- **Given** a user is selecting participants to create a group
- **When** they attempt to create the group with no other user selected (only themselves) or with more than 100 total members including themselves
- **Then** creation is prevented with a clear explanation that a group requires between 2 and 100 participants

#### Scenario 4: Respecting blocking when creating a group
- **Given** user A has blocked user B
- **When** user B tries to create a new group including user A
- **Then** user A cannot be added to the group and a clear refusal notice is displayed

---

## US-16: Edit group name and description

- **Epic:** Group conversations and governance
- **Priority:** Medium
- **Story points:** 2
- **Target sprint:** Sprint 6 (`008-groups-creation-and-membership`)
- **Dependencies:** US-15

**Story:** As a group Admin, I want to rename the group and update its description, so that the group stays accurately labeled as its purpose evolves.

### Acceptance criteria

#### Scenario 1: Admin renames the group successfully
- **Given** an Admin opens group settings for a group named "Study Group"
- **When** they change the name to "Algorithms Study" (1 to 100 characters) and save
- **Then** the new name appears live in the header and sidebar for all active members
- **And** a centered system notice announces who renamed the group and its new name

#### Scenario 2: Admin updates or clears the optional description
- **Given** an Admin opens group settings
- **When** they enter a description up to 500 characters or clear the existing description and save
- **Then** the updated description is visible to all active members in group details

#### Scenario 3: Regular Member cannot edit group details
- **Given** a user holds the Regular Member role in a group
- **When** they view group details
- **Then** controls to edit the group name or description are unavailable
- **And** any attempt to alter them is refused

#### Scenario 4: Invalid name or description rejected
- **Given** an Admin tries to save an empty or whitespace-only name, a name longer than 100 characters, or a description longer than 500 characters
- **When** they submit the change
- **Then** the change is rejected with a clear message and the previous values stay intact

---

## US-17: Add members to a group

- **Epic:** Group conversations and governance
- **Priority:** High
- **Story points:** 5
- **Target sprint:** Sprint 6 (`008-groups-creation-and-membership`)
- **Dependencies:** US-15, US-07

**Story:** As a group Admin, I want to add new registered users to my group, so that more people can join the ongoing conversation without seeing messages sent before they arrived.

### Acceptance criteria

#### Scenario 1: Admin adds a new member with WhatsApp-style history boundary
- **Given** a group already contains five messages and has fewer than 100 active members
- **When** an Admin adds a registered user who is not already an active member and has not blocked the Admin
- **Then** the new user joins immediately as a Regular Member
- **And** a centered system notice announces who added whom
- **And** the newly added member sees only messages sent from the moment they joined onward—none of the five earlier messages

#### Scenario 2: Maximum 100 active members enforced
- **Given** a group currently has 100 active members
- **When** an Admin attempts to add another user
- **Then** the addition is prevented with a clear message stating that the group has reached its 100-member limit

#### Scenario 3: Duplicate active members prevented
- **Given** a user is already an active member of a group
- **When** an Admin opens the add-members selector
- **Then** that user cannot be added a second time

#### Scenario 4: Blocking prevents adding someone who blocked the Admin
- **Given** user A has blocked user B, and user B is a group Admin
- **When** user B tries to add user A to the group
- **Then** the addition is prevented with a clear refusal notice

#### Scenario 5: Regular Member cannot add new members
- **Given** a user is a Regular Member of a group
- **When** they open group details
- **Then** the option to add members is unavailable and any attempt to add someone is refused

---

## US-18: Remove members from a group

- **Epic:** Group conversations and governance
- **Priority:** High
- **Story points:** 3
- **Target sprint:** Sprint 7 (`009-groups-governance-and-departures`)
- **Dependencies:** US-15, US-17

**Story:** As a group Admin, I want to remove any other member—including another Admin—from the group, so that I can keep the group's membership accurate and safe.

### Acceptance criteria

#### Scenario 1: Admin removes a Regular Member or another Admin
- **Given** a group has an Admin and at least one other member (either a Regular Member or a second Admin)
- **When** the Admin chooses to remove that other member and confirms
- **Then** the removed member is removed immediately from active members
- **And** a centered system notice announces who removed whom
- **And** the removed member stops receiving new messages and loses the ability to send, edit, or delete messages immediately
- **And** the removed member retains read-only access to the history they saw prior to removal, with an option to remove the group from their sidebar

#### Scenario 2: Regular Member cannot remove anyone
- **Given** a user holds the Regular Member role
- **When** they view the group member list
- **Then** no remove option is available and any attempt to remove another member is refused

#### Scenario 3: Removing the second-to-last member leaves a valid 1-member group
- **Given** a group has 2 active members (1 Admin and 1 Regular Member)
- **When** the Admin removes the Regular Member
- **Then** the group remains open with the sole Admin as its only active member
- **And** that Admin can continue holding the group, add new members later, or leave

---

## US-19: Promote and demote group Admins

- **Epic:** Group conversations and governance
- **Priority:** Medium
- **Story points:** 3
- **Target sprint:** Sprint 7 (`009-groups-governance-and-departures`)
- **Dependencies:** US-15, US-17

**Story:** As a group Admin, I want to promote Regular Members to Admin and demote other Admins when needed, so that leadership can be shared and adjusted flexibly.

### Acceptance criteria

#### Scenario 1: Promoting a Regular Member to Admin
- **Given** a group has an Admin and a Regular Member
- **When** the Admin promotes the Regular Member to Admin
- **Then** both hold the Admin role simultaneously
- **And** a centered system notice announces who promoted whom to Admin
- **And** the newly promoted Admin immediately gains Admin controls

#### Scenario 2: Demoting another Admin to Regular Member
- **Given** a group has two Admins, user A and user B
- **When** user A demotes user B to Regular Member
- **Then** user B becomes a Regular Member immediately and loses Admin controls
- **And** a centered system notice announces who removed whom as Admin

#### Scenario 3: Last remaining Admin cannot demote themselves
- **Given** user A is the only remaining Admin in a group
- **When** user A tries to demote themselves to Regular Member
- **Then** the action is prevented with a clear explanation that the group must have at least one Admin (unless leaving)

#### Scenario 4: Regular Member cannot change roles
- **Given** a user holds the Regular Member role
- **When** they inspect the member list
- **Then** no promote or demote controls are available and any role-change attempt is refused

---

## US-20: Leave a group voluntarily and transfer Admin automatically

- **Epic:** Group conversations and governance
- **Priority:** High
- **Story points:** 5
- **Target sprint:** Sprint 7 (`009-groups-governance-and-departures`)
- **Dependencies:** US-15, US-19

**Story:** As any active group member, I want to leave a group whenever I choose—with Admin leadership transferring automatically if I was the last Admin—so that groups never become stuck without an Admin.

### Acceptance criteria

#### Scenario 1: Regular Member leaves voluntarily
- **Given** a Regular Member is active in a group
- **When** they choose to leave the group and confirm
- **Then** a centered system notice announces that they left
- **And** their view switches immediately to read-only mode showing only the history they saw up to departure, with an option to remove the group from their sidebar
- **And** they stop receiving new messages from that group

#### Scenario 2: Last remaining Admin leaves while other members remain
- **Given** user A is the sole Admin in a group that also contains user B (joined earlier) and user C (joined later)
- **When** user A leaves the group
- **Then** a centered system notice announces that user A left
- **And** the Admin role transfers automatically to user B, the longest-standing active member
- **And** a centered system notice reflects user B's promotion to Admin
- **And** user B immediately receives Admin controls

#### Scenario 3: Group drops to 1 remaining member and stays open
- **Given** a group has 2 active members, user A (Admin) and user B (Regular Member)
- **When** user A leaves the group
- **Then** user B automatically becomes the sole Admin
- **And** the group remains open so user B can keep it, add new members, or leave later

#### Scenario 4: One of multiple Admins leaves without unnecessary transfer
- **Given** a group has two Admins (user A and user B) and a Regular Member (user C)
- **When** user A leaves the group
- **Then** user B simply remains Admin and user C stays a Regular Member

---

## US-21: View a departed group in read-only mode and handle re-addition

- **Epic:** Group conversations and governance
- **Priority:** Medium
- **Story points:** 5
- **Target sprint:** Sprint 7 (`009-groups-governance-and-departures`)
- **Dependencies:** US-18, US-20

**Story:** As a former group member, I want to read the history I already had and remove the group from my list if I choose—with clear, predictable visibility if I am ever added back—so that my past conversations never confuse me or expose messages I missed.

### Acceptance criteria

#### Scenario 1: Departed group is read-only and removable from the sidebar
- **Given** a user left or was removed from a group
- **When** they open that group from their sidebar
- **Then** they can read messages from when they were an active member
- **And** the message composer is disabled with a brief note explaining they are no longer a member
- **And** edit, delete, and reply actions are unavailable
- **And** a clear option lets them remove the group from their sidebar

#### Scenario 2: Re-added after keeping the departed group in the sidebar
- **Given** a user left a group, kept the read-only group visible in their sidebar, and missed five messages sent while they were away
- **When** an Admin later adds them back to the group
- **Then** the user regains active Regular Member access and can send new messages
- **And** they still see their pre-departure history and all messages from the moment they re-joined onward
- **And** none of the five messages sent during their absence are ever visible or searchable

#### Scenario 3: Re-added after removing the departed group from the sidebar
- **Given** a user left or was removed from a group and then removed that group from their sidebar
- **When** an Admin later adds them back to the group
- **Then** the group reappears in their sidebar as an active conversation
- **And** they start fresh seeing only messages sent from the moment they re-joined onward
- **And** neither the discarded pre-departure history nor the messages sent during their absence appear

---

## US-22: Inspect group details and member list

- **Epic:** Group conversations and governance
- **Priority:** Medium
- **Story points:** 2
- **Target sprint:** Sprint 6 (`008-groups-creation-and-membership`)
- **Dependencies:** US-15

**Story:** As a group member, I want to view the group's name, description, active member count, and full member list with roles, so that I always know who is participating and who manages the group.

### Acceptance criteria

#### Scenario 1: Active member views full group details
- **Given** a user is an active member of a group
- **When** they open the group details panel
- **Then** they see the group name, its description (or a neutral note if none is set), the count of active members out of 100, and the member list displaying each member's display name, unique username, and role badge (Admin or Regular Member)

#### Scenario 2: Member details reflect live changes for active members
- **Given** an active member has the group details panel open
- **When** an Admin adds a member, removes a member, promotes or demotes someone, or renames the group
- **Then** the panel updates live without requiring a reload

#### Scenario 3: Former member does not receive live updates after departure
- **Given** a user has left or been removed from a group
- **When** active members later join, leave, or change the group name
- **Then** the former member's read-only view stops receiving those new post-departure updates
