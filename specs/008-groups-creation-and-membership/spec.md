# Feature Specification: Groups Creation and Membership

**Feature Branch**: `008-groups-creation-and-membership`  
**Created**: 2026-12-28  
**Status**: Draft  
**Input**: User stories `US-15`, `US-16`, `US-17`, `US-22`, and `US-07` (16 SP) from `docs/user-stories/04-group-conversations.md` and `docs/user-stories/02-blocking-and-privacy.md` for RealTimeChat Sprint 6 (`008-groups-creation-and-membership`), governed by `.specify/memory/constitution.md` (v1.1.0) and continuing `specs/001-accounts-and-sessions/spec.md`, `specs/002-responsive-app-shell/spec.md`, `specs/003-direct-messages-and-text-core/spec.md`, `specs/004-realtime-sidebar-and-navigation/spec.md`, `specs/005-dm-hide-and-clear/spec.md`, `specs/006-blocking-and-privacy/spec.md`, and `specs/007-message-actions-and-search/spec.md`.

---

## User Scenarios & Testing *(mandatory)*

Stories are ordered by criticality (`P1` critical MVP group creation, member additions with WhatsApp-style post-join history boundaries, and group blocking enforcement; `P2` important group name/description editing and live group details inspection). Each story preserves its upstream scope verbatim and can be verified independently.

### User Story 1 - Create a new group conversation (Priority: P1)

*Source: `US-15` · 5 SP · Priority: High · Dependencies: `US-10` (`003-direct-messages-and-text-core`)*

As a signed-in user, I want to create a group with a name, an optional description, and selected participants, so that multiple people can talk together in one shared text conversation.

**Why this priority**: Group creation is the entry point for all multi-person messaging in RealTimeChat; without creating valid groups with initial role assignment, participant bounds, system notices, and sidebar integration, no subsequent group editing, member addition, inspection, or messaging can occur.

**Independent Test**: Sign in as user A and open the create-group flow. Attempt to submit an empty or whitespace-only name, a 101-character name, a 501-character description, 0 selected other users (self-only), and 100 selected other users (101 total) confirming each invalid submission is rejected with clear length/capacity feedback and creates zero groups. Attempt to create a group including user C who has blocked user A confirming atomic rejection with a discreet neutral refusal notice and zero groups created. Submit a valid group named `"Study Group"` with an optional description up to 500 characters and user B selected (2 total participants) confirming the group is created immediately with user A as `Admin` and user B as `Regular Member`, a centered chronological system notice announces who created the group, the group appears live in both users' unified sidebars and `Groups` filter, and both can exchange plain-text messages showing sender display names on others' left-aligned bubbles only.

**Acceptance Scenarios**:

1. **AC-1.1 (Creating a valid group with minimum participants — `US-15` S1):** **Given** a signed-in user opens the create-group flow, **When** they enter a group name of 1 to 100 characters, optionally enter a description up to 500 characters, select at least 1 other registered user (2 total participants including the creator), and confirm, **Then** the group is created with the creator assigned as `Admin` and the selected user as `Regular Member`, **And** a centered chronological system notice announces who created the group, **And** the new group appears in every member's unified sidebar (`INV-2`, `INV-3`, `INV-4`, `INV-8`, `INV-9`).
2. **AC-1.2 (Rejecting invalid group name or description — `US-15` S2):** **Given** a user is creating a group, **When** they submit an empty or whitespace-only group name, a group name longer than 100 characters, or a description longer than 500 characters, **Then** group creation is rejected with a clear message explaining the valid length limits (`INV-2`).
3. **AC-1.3 (Enforcing minimum 2 and maximum 100 participants — `US-15` S3):** **Given** a user is selecting participants to create a group, **When** they attempt to create the group with no other user selected (only themselves) or with more than 100 total members including themselves, **Then** creation is prevented with a clear explanation that a group requires between 2 and 100 participants (`INV-3`).
4. **AC-1.4 (Respecting blocking when creating a group — `US-15` S4):** **Given** user A has blocked user B, **When** user B tries to create a new group including user A, **Then** user A cannot be added to the group and a clear refusal notice is displayed (`INV-6`).

---

### User Story 2 - Add members to a group (Priority: P1)

*Source: `US-17` · 5 SP · Priority: High · Dependencies: `US-15`, `US-07`*

As a group Admin, I want to add new registered users to my group, so that more people can join the ongoing conversation without seeing messages sent before they arrived.

**Why this priority**: Adding members establishes the core WhatsApp-style post-join visibility boundary (enforced identically in the message feed and in-conversation search), the 100-member capacity invariant, duplicate prevention, Admin-only authorization, and blocking enforcement on existing groups.

**Independent Test**: In a group created by Admin user A with Regular Member user B containing five messages, verify user B cannot see or invoke add-members controls (and direct requests by user B are refused server-side). As Admin user A, open the add-members selector verifying existing active members cannot be added a second time. Attempt to add user D who has blocked user A confirming atomic rejection with a discreet neutral refusal notice. Add user C (who has not blocked user A) confirming user C joins immediately as `Regular Member`, a centered chronological system notice announces who added whom, the group appears live in user C's unified sidebar, and user C sees zero of the five pre-join messages in both the message feed and in-conversation search (`US-34`), seeing only messages and notices from join time onward. Verify attempting to add a 101st active member to a 100-member group is rejected cleanly with a clear 100-member limit message.

**Acceptance Scenarios**:

1. **AC-2.1 (Admin adds a new member with WhatsApp-style history boundary — `US-17` S1):** **Given** a group already contains five messages and has fewer than 100 active members, **When** an `Admin` adds a registered user who is not already an active member and has not blocked the `Admin`, **Then** the new user joins immediately as a `Regular Member`, **And** a centered system notice announces who added whom, **And** the newly added member sees only messages sent from the moment they joined onward—none of the five earlier messages (`INV-3`, `INV-4`, `INV-5`, `INV-8`, `INV-9`).
2. **AC-2.2 (Maximum 100 active members enforced — `US-17` S2):** **Given** a group currently has 100 active members, **When** an `Admin` attempts to add another user, **Then** the addition is prevented with a clear message stating that the group has reached its 100-member limit (`INV-3`).
3. **AC-2.3 (Duplicate active members prevented — `US-17` S3):** **Given** a user is already an active member of a group, **When** an `Admin` opens the add-members selector, **Then** that user cannot be added a second time (`INV-3`).
4. **AC-2.4 (Blocking prevents adding someone who blocked the Admin — `US-17` S4):** **Given** user A has blocked user B, and user B is a group `Admin`, **When** user B tries to add user A to the group, **Then** the addition is prevented with a clear refusal notice (`INV-6`).
5. **AC-2.5 (Regular Member cannot add new members — `US-17` S5):** **Given** a user is a `Regular Member` of a group, **When** they open group details, **Then** the option to add members is unavailable and any attempt to add someone is refused (`INV-4`).

---

### User Story 3 - Enforce blocking rules in groups (Priority: P1)

*Source: `US-07` · 2 SP · Priority: High · Dependencies: `US-06` (`006-blocking-and-privacy`), `US-15`, `US-17`*

As a user who blocked someone, I want to prevent them from pulling me into new or existing groups while keeping my already shared groups usable, so that blocking follows the familiar WhatsApp behavior.

**Why this priority**: Enforcing WhatsApp-style blocking rules in groups closes the group-privacy handoff from `006-blocking-and-privacy` and guarantees that discreet blocking protects users from unsolicited group additions without breaking already-shared group conversations.

**Independent Test**: Have user A block user B (`US-06`). Verify: (1) when user B attempts to create a new group including user A (alone or alongside unblocked user C), creation is rejected atomically with a clear, discreet neutral refusal notice that does not explicitly reveal the block, creating zero groups; (2) when user B is an `Admin` of an existing group where user A is not a member and attempts to add user A (alone or alongside unblocked user C), the addition is rejected atomically with the same discreet neutral refusal notice, adding nobody; (3) inside a group where user A and user B were already active members before the block, both continue sending, receiving, editing (within 15 min), deleting (within 15 min), quoting, and viewing all messages and system notices normally without interruption; and (4) after user A unblocks user B (`US-09`), user B can add user A to new or existing groups again.

**Acceptance Scenarios**:

1. **AC-3.1 (Blocked user cannot add the blocker to a new group — `US-07` S1):** **Given** user A has blocked user B, **When** user B attempts to create a new group that includes user A, **Then** the application prevents adding user A and displays a clear refusal notice (`INV-6`).
2. **AC-3.2 (Blocked user cannot add the blocker to an existing group — `US-07` S2):** **Given** user A has blocked user B, **And** user B is an `Admin` of an existing group where user A is not a member, **When** user B tries to add user A to that group, **Then** the addition is prevented with a clear refusal notice (`INV-6`).
3. **AC-3.3 (Existing shared groups stay completely normal for both — `US-07` S3):** **Given** user A and user B are already members of the same group before user A blocks user B, **When** user A blocks user B and either participant sends messages inside that shared group, **Then** both continue seeing all messages, edits, deletions, and system notices normally inside the shared group, **And** both remain able to participate in that shared group as usual (`INV-7`).

---

### User Story 4 - Edit group name and description (Priority: P2)

*Source: `US-16` · 2 SP · Priority: Medium · Dependencies: `US-15`*

As a group Admin, I want to rename the group and update its description, so that the group stays accurately labeled as its purpose evolves.

**Why this priority**: Group metadata editing lets Admins maintain accurate group identity and context over time while reinforcing Admin-only authorization and live multi-member synchronization.

**Independent Test**: In a group named `"Study Group"` with Admin user A and Regular Member user B, verify user B sees no controls to edit the group name or description and any direct edit attempt by user B is refused server-side. As Admin user A, attempt to save an empty/whitespace-only name, a 101-character name, and a 501-character description confirming each is rejected with a clear message while prior values remain intact. Rename the group to `"Algorithms Study"` confirming the new name appears live without reload in the header, unified sidebar, and open group details panel for all active members alongside a centered chronological system notice announcing who renamed the group and its new name. Update the description to valid text up to 500 characters, then clear it to empty, confirming active members see the updated description and then a neutral empty-description note live in group details.

**Acceptance Scenarios**:

1. **AC-4.1 (Admin renames the group successfully — `US-16` S1):** **Given** an `Admin` opens group settings for a group named `"Study Group"`, **When** they change the name to `"Algorithms Study"` (1 to 100 characters) and save, **Then** the new name appears live in the header and sidebar for all active members, **And** a centered system notice announces who renamed the group and its new name (`INV-2`, `INV-4`, `INV-8`, `INV-9`).
2. **AC-4.2 (Admin updates or clears the optional description — `US-16` S2):** **Given** an `Admin` opens group settings, **When** they enter a description up to 500 characters or clear the existing description and save, **Then** the updated description is visible to all active members in group details (`INV-2`, `INV-4`, `INV-9`).
3. **AC-4.3 (Regular Member cannot edit group details — `US-16` S3):** **Given** a user holds the `Regular Member` role in a group, **When** they view group details, **Then** controls to edit the group name or description are unavailable, **And** any attempt to alter them is refused (`INV-4`).
4. **AC-4.4 (Invalid name or description rejected — `US-16` S4):** **Given** an `Admin` tries to save an empty or whitespace-only name, a name longer than 100 characters, or a description longer than 500 characters, **When** they submit the change, **Then** the change is rejected with a clear message and the previous values stay intact (`INV-2`).

---

### User Story 5 - Inspect group details and member list (Priority: P2)

*Source: `US-22` · 2 SP · Priority: Medium · Dependencies: `US-15`*

As a group member, I want to view the group's name, description, active member count, and full member list with roles, so that I always know who is participating and who manages the group.

**Why this priority**: The group details panel provides the primary visibility and management surface where active members inspect group metadata, active member counts, and role badges, and where Admins access group editing and member addition controls.

**Independent Test**: Open a group as an active member and open the group details panel confirming it displays the group name, its description (or a calm neutral note when no description is set), the active member count out of 100 (e.g., `"2 / 100 members"`), and the full active member list showing each member's live authoritative `display_name`, immutable `@username`, and role badge (`Admin` or `Regular Member`). Keep the group details panel open on member B's screen while Admin A renames the group, updates/clears the description, and adds member C confirming the panel updates live without reload. Confirm that when a member updates their account display name (`US-04`), the group details member list reflects the updated name consistently alongside their unchanged `@username`.

**Acceptance Scenarios**:

1. **AC-5.1 (Active member views full group details — `US-22` S1):** **Given** a user is an active member of a group, **When** they open the group details panel, **Then** they see the group name, its description (or a neutral note if none is set), the count of active members out of 100, and the member list displaying each member's display name, unique username, and role badge (`Admin` or `Regular Member`) (`INV-1`, `INV-4`, `INV-9`).
2. **AC-5.2 (Member details reflect live changes for active members — `US-22` S2):** **Given** an active member has the group details panel open, **When** an `Admin` adds a member, removes a member, promotes or demotes someone, or renames the group, **Then** the panel updates live without requiring a reload (`INV-9`). *(In Sprint 6 `008`, live panel updates cover group renaming, description updates, and member additions; member removal and Admin promotion/demotion live updates extend cleanly onto the same contract in Sprint 7 `009-groups-governance-and-departures`.)*
3. **AC-5.3 (Former member does not receive live updates after departure — `US-22` S3):** **Given** a user has left or been removed from a group, **When** active members later join, leave, or change the group name, **Then** the former member's read-only view stops receiving those new post-departure updates (`INV-1`, `INV-9`). *(Membership state and active-member-scoped live delivery are modeled in `008` so former members are excluded automatically; voluntary departure, removal, and read-only departed-view end-to-end verification close in Sprint 7 `009-groups-governance-and-departures`.)*

---

### Edge Cases

- **Group name and description boundary lengths:**
  - Empty (`""`), space-only (`"   "`), or newline/tab-only (`"\n\t"`) group names are rejected on both creation and editing with a clear length-limit explanation; on editing, the previous group name remains intact.
  - Exact trimmed name lengths of `1` Unicode code point and `100` Unicode code points succeed; `101` Unicode code points is rejected cleanly.
  - Optional description lengths of `0` (omitted, empty, or whitespace-only cleared) and `500` Unicode code points succeed; `501` Unicode code points is rejected cleanly leaving any previous description intact.
  - Clearing an existing description to empty succeeds and displays a calm neutral note in the group details panel indicating that no description is set.
  - Submitting an edit where the trimmed group name is unchanged from the current name does not emit a duplicate rename system notice; if only the description changed, the updated description synchronizes live across active members without emitting a rename system notice.
- **Participant count boundaries, self-selection, and duplicates at creation:**
  - Attempting to create a group with `0` other users selected (creator only = `1` total participant) is prevented with a clear explanation that a group requires between 2 and 100 participants.
  - Selecting `1` other distinct registered user (`2` total participants including creator) succeeds.
  - Selecting `99` other distinct registered users (`100` total participants including creator) succeeds.
  - Selecting `100` or more other distinct registered users (`>= 101` total participants including creator) is prevented with a clear explanation that a group requires between 2 and 100 participants.
  - The signed-in creator cannot select themselves in the participant picker, and duplicate selections of the same user (whether via UI or direct server submission) are prevented/deduplicated so a user never holds more than one active membership and cannot inflate participant count to bypass the 2-participant minimum.
- **100-member cap and concurrent member-addition races:**
  - When a group already has `100` active members, the add-members action is blocked with a clear message stating that the group has reached its 100-member limit.
  - When a group has `98` active members and an `Admin` attempts to add `3` users in one operation (`98 + 3 = 101 > 100`), the operation is rejected atomically with a clear 100-member limit message and adds `0` users.
  - If two `Admin`s concurrently attempt to add different users when the group is at `99` active members (or when the combined concurrent additions would exceed `100`), authoritative server-side concurrency enforcement ensures the final active member count never exceeds `100`, rejecting the overflow request cleanly with the 100-member limit message.
- **Duplicate active member addition attempts:**
  - Users who are already active members of the group are unavailable/excluded from the add-members selector.
  - Direct server-side attempts to add an already-active member (including concurrent attempts by two Admins adding the same user) are rejected cleanly without creating duplicate membership records or duplicate system notices.
- **Multi-user atomic blocking on creation and member addition:**
  - If user B selects both unblocked user C and user A (who blocked user B) when creating a new group, the entire creation is rejected atomically with a clear, discreet neutral refusal notice (for example, `"Some selected users cannot be added to this group."`) that does NOT explicitly name or disclose that user A blocked user B; zero groups are created and user C is not placed into a partial group.
  - If Admin user B selects both unblocked user C and user A (who blocked user B) when adding members to an existing group, the entire addition is rejected atomically with a clear, discreet neutral refusal notice; neither user A nor user C is added, and zero system notices are generated.
  - If user A blocked user B and later unblocks user B (`US-09`), user B is immediately able to include user A in new groups or add user A to existing groups again.
- **Shared-group continuity when a block is active (`US-07` S3):**
  - User A and user B are already active members of group G, and then user A blocks user B. Inside G, both continue seeing each other's messages (with sender display names above others' bubbles), edits (within 15 min), deletions (within 15 min), quoted replies, and system notices normally, and both remain able to send messages and participate in G as usual.
- **Post-join history boundary across feed, pagination, quotes, and in-conversation search (`US-17` S1, `US-34` S2):**
  - A newly added member opening the group immediately after being added sees zero messages sent prior to their `joined_at_utc`—not in the initial newest page, not when attempting to load older pages, and not in in-conversation search (`US-34` returns `0` matches for words appearing strictly in pre-join messages).
  - The newly added member sees the centered system notice announcing their addition and all subsequent messages and notices from `joined_at_utc` onward.
  - If an active member later replies quoting a pre-join message (that the older member can see), the newly added member clicking that quoted preview MUST NOT load or expose the pre-join original message (`007` `INV-7`).
- **Role-gated mutations via stale UI or direct requests (`US-16` S3, `US-17` S5):**
  - A `Regular Member` never sees edit-group-details or add-members controls in the group details panel.
  - Any direct server-side attempt by a `Regular Member` (or a non-member) to rename the group, update/clear its description, or add members is rejected authoritatively on the server leaving all group metadata and membership intact.
- **Live synchronization across open views (`US-15`, `US-16`, `US-17`, `US-22` S2, `US-35` S3):**
  - Creating a group adds it live to every initial member's unified sidebar (and `Groups` filter) without reload.
  - Renaming a group updates the conversation header, unified sidebar row, sidebar search matching (`US-26`), and open group details panel live for all active members, and appends the centered rename system notice to the feed (updating the sidebar preview and ordering).
  - Updating or clearing the group description updates the open group details panel live for all active members without reload.
  - Adding a new member updates the active member count and member list live in open group details panels for existing active members, appends the centered addition system notice to the feed, and makes the group appear live in the newly added member's unified sidebar.
- **Non-existent user, non-member access, and unauthenticated attempts:**
  - Attempting to create a group or add members with a non-existent user identifier fails cleanly with a neutral error and creates zero partial state.
  - A signed-in user who is not a member of a group attempting to view its messages, details, member list, search history, or send messages receives the same neutral unavailable outcome (`"That conversation is not available."`) as a non-existent conversation (`existence_leakage == 0`).
- **Account display-name updates (`US-04` continuity):**
  - When any group member updates their display name (`1..50` code points, preserving internal spaces), their updated `display_name` reflects consistently in the group details member list, above their left-aligned group message bubbles, and in sender references while their immutable `@username` preserves its original casing.
- **Offline/network failures, rate limiting, and responsive accessibility (`002`–`007` continuity):**
  - Transient network or server failures on group creation, metadata edit, or member addition display a clear, neutral English error notice, never falsely report success, and keep form inputs/state intact for retry.
  - Rapid repeated bursts on group creation, metadata editing, or member addition enforce observable rate limiting with a clear, neutral retry-later notice.
  - On desktop split view and mobile single-pane view down to `320px` width, the create-group modal/drawer, group header, group details panel, edit-group form, add-members selector, member rows with role badges, and centered system notices render with zero horizontal overflow, primary touch targets of at least `44x44px`, focus trapping and restoration in modals/drawers, and `Escape` closing only the active modal/drawer/panel without unintended conversation deselection (`002` `INV-6`).

---

## Requirements *(mandatory)*

### Mathematical & Business Invariants

- **INV-1 (Authenticated Access, Active Membership Authorization & Zero Existence Leakage — continuity with `001`–`007`):** For any group creation, group detail inspection, member list retrieval, group metadata edit, member addition, group message read/send/search, or live group event subscription request `r`, `has_active_session(r) == false => mutated(r) == false ∧ exposed_group_data(r) == ∅ ∧ redirect(r) == sign_in`. For every authenticated user `u` and group `G`, `u` may read `G`'s details, member list, or messages (or send/search messages in `G`) **if and only if** `u` is an authorized member of `G` (strictly active member in `008`; read-only departed history extends in `009`). Non-member attempts are rejected authoritatively with the same neutral unavailable outcome (`"That conversation is not available."`) as a non-existent conversation (`existence_leakage == 0`).
- **INV-2 (Group Name & Optional Description Validation):** Let `name_raw` and `desc_raw` be submitted group name and optional description inputs:
  - Name normalization and bounds: `name = trim(name_raw)` MUST satisfy `1 <= code_point_count(name) <= 100` (non-empty after trimming leading/trailing whitespace; plain text only with no rich formatting).
  - Description normalization and bounds: `desc = trim(desc_raw)` is optional; when provided, `0 <= code_point_count(desc) <= 500` (an empty or whitespace-only description clears it to unset/empty; plain text only).
  - Atomic rejection: any creation or edit violating `1 <= code_point_count(name) <= 100` or `code_point_count(desc) > 500` MUST be rejected authoritatively with a clear explanation of the valid length limits, creating zero groups on creation and keeping prior values completely intact on edit (`name_after == name_before ∧ desc_after == desc_before`). *Example:* `"   "` (length 0) or a 101-character name is rejected; `"Algorithms Study"` (length 16) and a 500-character description succeed; clearing description to `""` succeeds and displays a neutral unset note in group details.
- **INV-3 (Group Participant Capacity, Active Uniqueness & Self-Exclusion):** Let `N_active(G)` denote the count of distinct active members in group `G`:
  - At creation: let `P = {creator} ∪ S` where `S` is the set of distinct registered target users excluding `creator` (`creator not in S`). Creation MUST enforce `2 <= |P| <= 100` (at least 1 other registered user and at most 99 other registered users). Self-selection and duplicate target IDs cannot satisfy or bypass the count bounds.
  - On member addition: let `A_new` be the set of distinct registered target users to add. Every `u in A_new` MUST NOT already be an active member of `G` (`A_new ∩ ActiveMembers(G) == ∅`), and the post-addition count MUST satisfy `N_active(G) + |A_new| <= 100`, enforced atomically on the server including under concurrent additions by multiple Admins.
  - Active membership uniqueness: for every `(G, u)`, `count(active_memberships(G, u)) <= 1` at all times. *Example:* a group with 100 active members rejects adding a 101st member; a group with 98 active members rejects adding 3 members atomically; attempting to add an already-active member is blocked in the selector and rejected on the server.
- **INV-4 (Initial Role Assignment & Admin-Only Mutations):** Every active member of group `G` holds exactly one role `role in {Admin, Regular Member}`:
  - At creation: `role(creator) == Admin` and `forall u in S: role(u) == Regular Member`.
  - On member addition: `forall u in A_new: role(u) == Regular Member`.
  - Role-gated mutations: renaming `G`, updating or clearing `G`'s description, and adding members to `G` are permitted **if and only if** `u in ActiveMembers(G) ∧ role(u) == Admin`. For any `Regular Member`, edit-group and add-members UI controls MUST be unavailable, and any direct server-side attempt MUST be refused authoritatively with zero state mutation.
- **INV-5 (Post-Join Visibility Boundary — WhatsApp-Style):** For every active member `u` of group `G` with authoritative server-recorded UTC `joined_at_utc(G, u)`:
  - Message feed & pagination visibility: `u` sees strictly messages and system notices `e` in `G` satisfying `e.created_at_utc >= joined_at_utc(G, u)` (including the addition system notice created at `joined_at_utc`). All earlier messages (`e.created_at_utc < joined_at_utc(G, u)`) are strictly hidden (`pre_join_visible_messages == 0`).
  - In-conversation search visibility (`007` `INV-5` closure): `SearchResults(u, G, q)` evaluates strictly over visible non-deleted user messages satisfying `m.created_at_utc >= joined_at_utc(G, u)` (`pre_join_search_matches == 0`).
  - Quoted-reply jump safety (`007` `INV-7`): clicking a quoted preview whose original message has `created_at_utc < joined_at_utc(G, u)` MUST NOT load or expose the pre-join original. *Example:* G has 5 messages at `10:00Z`–`10:04Z`; Admin adds Lucia at `10:05Z` -> Lucia sees the `"Admin added Lucia"` notice at `10:05Z` and messages from `10:05Z` onward, and sees 0 of the 5 earlier messages in both the feed and in-conversation search.
- **INV-6 (Discreet Atomic Blocking on Group Creation & Member Additions — `US-07`, `006` `INV-2`/`INV-7`, Constitution Principle III):** Let `blocks(x, y) in {true, false}` denote the authoritative block state from `006-blocking-and-privacy` (`x` has blocked `y`).
  - When user `actor` attempts to create a group with target set `S` or add target set `A_new` to an existing group `G`: if `exists t in target_set: blocks(t, actor) == true`, the **entire** operation MUST be rejected atomically (`created_groups == 0`, `added_members == 0`, `system_notices_created == 0`).
  - Discretion: the rejection MUST display a clear, discreet neutral refusal notice (for example, stating that one or more selected users could not be added to the group) that NEVER explicitly discloses that a specific user blocked `actor` (`explicit_block_disclosure == 0`).
  - Restoration on unblock (`US-09`): once `t` unblocks `actor` (`blocks(t, actor) == false`), `actor` can include `t` in new groups or add `t` to existing groups normally. *Example:* User A blocks user B; user B tries to create a group with `{A, C}` or add `{A, C}` to an existing group -> entire operation fails atomically with a discreet neutral refusal notice and neither A nor C is added.
- **INV-7 (Shared-Group Continuity Under Active Block — `US-07` S3):** If users `A` and `B` are both active members of group `G` (`A in ActiveMembers(G) ∧ B in ActiveMembers(G)`), an active block `blocks(A, B) == true` (or mutual block) MUST NOT restrict, hide, isolate, or disable any interaction inside `G`: both `A` and `B` continue sending, receiving, editing (within 15 min), deleting (within 15 min), quoting, searching, and viewing all messages and system notices inside `G` normally (`shared_group_degradation == 0`).
- **INV-8 (Pure WhatsApp Group Anatomy & Centered System Notices — `US-29`, `003` `INV-5`, Constitution Principle II):**
  - Inside every group conversation `G`: other participants' left-aligned user messages MUST display the sender's live authoritative `display_name` above the message text; the viewer's own right-aligned messages MUST omit the sender name inside the bubble.
  - Centered, visually distinct chronological system notices MUST be persisted with authoritative server UTC timestamps and rendered in chronological order for: (a) group creation (announcing who created the group), (b) group rename (announcing who renamed the group and its new name, whenever the trimmed name actually changes), and (c) member addition (announcing who added whom). Updating or clearing the group description alone does NOT emit a system notice.
  - System notices are non-user events: they cannot be edited, deleted, or quoted as reply targets, and are excluded from in-conversation user-message search.
- **INV-9 (Live Synchronization, Unified Sidebar Integration & Sprint 7 Departure Readiness — `US-22`, `US-24`, `US-25`, `US-26`, `US-35` S3, Constitution Principle VII):**
  - Every group creation, rename, description update/clear, member addition, group message send/edit/delete, and centered system notice MUST persist durably across reloads, sign-outs, and device switches and MUST synchronize live without reload across all active, non-revoked sessions/tabs of every affected active member (updating conversation headers, unified sidebar ordering/previews/timestamps/unread badges, `Groups` filter, sidebar search matching on group names, message feeds, and open group details panels).
  - Live `display_name` updates (`US-04`) propagate consistently to group member lists, group sender labels, and system notices while `@username` stays immutable with original casing.
  - Live group event delivery is scoped strictly to active members of `G`, keeping the membership and live-update model ready for Sprint 7 (`009-groups-governance-and-departures`) to halt post-departure live updates for former members (`US-22` S3).
- **INV-10 (Honest Failure Handling, Observable Rate Limiting, Responsive Shell Continuity, WCAG 2.2 AA & Strict Text-Only Scope — Constitution Principles I, II, VII; `002`–`007`):** Failed group creation, metadata edit, or member addition requests MUST display a clear, neutral English error notice without falsely reporting success or corrupting form/local state. Group creation, metadata editing, and member addition MUST enforce observable rate limiting returning a clear, neutral retry-later notice when throttled (numeric thresholds deferred to `/speckit-plan`). All introduced UI surfaces satisfy: `horizontal_overflow == 0` down to `320px` width, `text_contrast >= 4.5:1`, `touch_target(primary_controls) >= 44x44px`, full keyboard operability (focus trapping and restoration in modals/drawers, `Escape` closing only the active modal/drawer/panel without unintended conversation deselection), `ui_language == English` preserving exact upstream literals (`"Groups"`, `"Admin"`, `"Regular Member"`), and `prohibited_controls == 0` (zero group photos/avatars, media attachments, polls, bots, sub-channels, reactions, or pinned messages).

---

### Functional Requirements

#### Authentication & Membership Authorization

- **FR-001**: The system MUST require an active, non-revoked authenticated session for all group creation, group inspection, metadata editing, member addition, group messaging, and live group update operations, and MUST restrict reading or interacting with any existing group strictly to its authorized members, returning the same neutral unavailable outcome (`"That conversation is not available."`) for non-members as for non-existent conversations. *(Covers AC-5.1, AC-5.3, INV-1)*

#### Create a New Group Conversation (`US-15`)

- **FR-002**: The system MUST provide an accessible create-group entry point in the application shell allowing any signed-in user to enter a mandatory group name, an optional group description, and search/select registered users from the open directory (`US-10`, excluding themselves and preventing duplicate selections) before confirming group creation. *(Covers US-15 S1, AC-1.1, INV-2, INV-3, INV-10)*
- **FR-003**: On group creation, the system MUST trim leading and trailing whitespace from the group name and enforce `1 <= code_point_count(trim(name)) <= 100` and optional description `code_point_count(trim(description)) <= 500`, rejecting empty/whitespace-only names, names exceeding 100 characters, or descriptions exceeding 500 characters with a clear English message explaining the valid length limits and creating zero groups. *(Covers US-15 S2, AC-1.2, INV-2)*
- **FR-004**: On group creation, the system MUST enforce a minimum of 2 total participants (creator plus at least 1 other distinct registered user) and a maximum of 100 total participants (creator plus at most 99 other distinct registered users), preventing self-selection or duplicate target inflation and rejecting out-of-range submissions with a clear explanation that a group requires between 2 and 100 participants. *(Covers US-15 S3, AC-1.3, INV-3)*
- **FR-005**: When valid group creation is confirmed, the system MUST create the group assigning the creator as `Admin` and every selected participant as `Regular Member`, record and display a centered chronological system notice announcing who created the group, open the newly created group for the creator, and add the group live to every initial member's unified sidebar (and `Groups` filter) without requiring a reload. *(Covers US-15 S1, AC-1.1, INV-4, INV-8, INV-9)*

#### Edit Group Name and Description (`US-16`)

- **FR-006**: Inside the group details/settings panel, the system MUST provide edit controls for the group name and optional description strictly to active `Admin` members; for `Regular Member` users, those edit controls MUST be unavailable, and any direct server-side attempt by a `Regular Member` to alter the group name or description MUST be refused authoritatively leaving existing values intact. *(Covers US-16 S3, AC-4.3, INV-4)*
- **FR-007**: When an `Admin` submits a valid group name change (`1..100` trimmed Unicode code points differing from the current trimmed name), the system MUST save the new name, propagate it live without reload to the conversation header, unified sidebar, sidebar search matching, and open group details panels of all active members, and append a centered chronological system notice announcing who renamed the group and its new name (updating sidebar preview and activity ordering). Submitting an identical trimmed name MUST NOT emit a duplicate rename system notice. *(Covers US-16 S1, AC-4.1, INV-2, INV-4, INV-8, INV-9)*
- **FR-008**: When an `Admin` saves a valid optional description (up to 500 trimmed Unicode code points) or clears the existing description to empty, the system MUST persist the change and reflect the updated description (or calm neutral empty-description note when cleared) live in the group details panel for all active members without emitting a rename system notice. *(Covers US-16 S2, AC-4.2, INV-2, INV-4, INV-8, INV-9)*
- **FR-009**: When an `Admin` attempts to save an empty/whitespace-only group name, a name longer than 100 characters, or a description longer than 500 characters, the system MUST reject the change with a clear English message explaining the valid length limits and MUST keep the previous group name and description completely intact. *(Covers US-16 S4, AC-4.4, INV-2)*

#### Add Members to a Group (`US-17`)

- **FR-010**: Inside the group details panel, the system MUST provide an add-members control strictly to active `Admin` members allowing them to search and select registered users from the open directory (`US-10`) who are not already active members; for `Regular Member` users, the add-members control MUST be unavailable, and any direct server-side attempt by a `Regular Member` to add members MUST be refused authoritatively. *(Covers US-17 S3, US-17 S5, AC-2.3, AC-2.5, INV-3, INV-4)*
- **FR-011**: The add-members selector MUST prevent selecting any user who is already an active member of the group, and the server MUST authoritatively reject duplicate active membership additions so no user can ever hold more than one active membership in the same group. *(Covers US-17 S3, AC-2.3, INV-3)*
- **FR-012**: The system MUST enforce the 100 active members maximum atomically on the server (including under multi-user batch additions and concurrent additions by multiple Admins); when a group already has 100 active members or an addition would exceed 100 active members, the system MUST reject the entire addition with a clear message stating that the group has reached its 100-member limit and add zero users. *(Covers US-17 S2, AC-2.2, INV-3)*
- **FR-013**: When an `Admin` validly adds one or more eligible registered users, each added user MUST join immediately as a `Regular Member` with an authoritative server UTC `joined_at_utc` timestamp, a centered chronological system notice MUST announce who added whom, the group MUST appear live in each newly added member's unified sidebar, and open group details panels of active members MUST update live with the new member(s) and updated active member count. *(Covers US-17 S1, US-22 S2, AC-2.1, AC-5.2, INV-4, INV-5, INV-8, INV-9)*
- **FR-014**: The system MUST enforce the WhatsApp-style post-join history boundary authoritatively on the server for every newly added member: they MUST see strictly messages and system notices with `created_at_utc >= joined_at_utc` (zero pre-join messages in the initial feed, older-history pagination, or jump-to-quoted-original navigation), and in-conversation search (`US-34`) MUST return zero matches from messages sent prior to `joined_at_utc`. *(Covers US-17 S1, US-34 S2, AC-2.1, INV-5)*

#### Group Blocking Rules (`US-07`)

- **FR-015**: Whenever user A has blocked user B (`blocks(A, B) == true` from `006-blocking-and-privacy`), any attempt by user B to create a new group including user A or (as a group `Admin`) to add user A to an existing group MUST be rejected atomically on the server—creating zero groups and adding zero members even if other unblocked users were selected in the same operation—and MUST display a clear, discreet neutral refusal notice that does NOT explicitly reveal that user A blocked user B. Once user A unblocks user B (`US-09`), user B MUST be able to add user A to new or existing groups again. *(Covers US-15 S4, US-17 S4, US-07 S1, US-07 S2, AC-1.4, AC-2.4, AC-3.1, AC-3.2, INV-6)*
- **FR-016**: Inside any existing group where user A and user B are already active members prior to user A blocking user B, both participants MUST continue sending, receiving, editing (within 15 min), deleting (within 15 min), quoting, searching, and viewing all group messages and centered system notices completely normally with zero block-induced degradation. *(Covers US-07 S3, AC-3.3, INV-7)*

#### Group Details & Live Member List (`US-22`)

- **FR-017**: Inside every open group conversation, any active member MUST be able to open a group details panel displaying: (a) the group name, (b) the group description (or a calm neutral note if no description is set), (c) the active member count out of 100 (e.g., `"X / 100 members"`), and (d) the full active member list showing each member's live authoritative `display_name` (preserving consecutive internal spaces and truncating cleanly), immutable `@username` (original letter casing preserved), and role badge (`Admin` or `Regular Member`). *(Covers US-22 S1, AC-5.1, INV-1, INV-4, INV-9)*
- **FR-018**: While an active member has the group details panel open, live updates for group renaming, description changes, and member additions (and prepared on the same live contract for Sprint 7's member removals and Admin promotions/demotions) MUST update the panel instantaneously without requiring a page reload. *(Covers US-22 S2, AC-5.2, INV-9)*
- **FR-019**: Live group update delivery MUST be scoped strictly to current active members of the group so that former members who leave or are removed in Sprint 7 (`009-groups-governance-and-departures`) automatically stop receiving post-departure group detail, rename, membership, and message updates. *(Covers US-22 S3, AC-5.3, INV-1, INV-9)*

#### Group Messaging Anatomy, Sidebar & Cross-Sprint Integration (`US-24`, `US-25`, `US-26`, `US-28`, `US-29`, `US-31`–`US-35`)

- **FR-020**: Active group members MUST be able to compose and send plain-text messages (`US-28`), enforce text-only media rejection (`US-30`), edit and delete their own messages within 15 minutes (`US-31`, `US-32`), send quoted replies (`US-33`), and run visibility-bounded in-conversation search (`US-34`) inside groups using the established contracts from `003`–`007`. *(Covers INV-5, INV-7, INV-8, INV-10)*
- **FR-021**: Inside group message feeds, other participants' left-aligned user messages MUST display the sender's live authoritative `display_name` directly above the message text, own right-aligned messages MUST omit the sender name inside the bubble, and centered, visually distinct chronological system notices MUST render for group creation, group renaming, and member additions (never editable, deletable, quotable, or matched by user-message search). *(Covers US-15 S1, US-16 S1, US-17 S1, US-29 S3, AC-1.1, AC-2.1, AC-4.1, INV-8)*
- **FR-022**: Group conversations MUST appear alongside direct messages inside the unified activity-sorted sidebar (`US-24`), reorder live on new group messages or system notices (displaying group name, latest visible message or system notice preview, 24-hour local activity timestamp, and unread count badge), populate the `Groups` and `Unread` quick filters (`US-25`), and match by group name in combined sidebar search (`US-26`, never searching message bodies globally). *(Covers US-15 S1, US-16 S1, US-17 S1, AC-1.1, AC-2.1, AC-4.1, INV-9)*

#### Durability, Multi-Device Convergence, Error Handling & Accessibility

- **FR-023**: All groups, group metadata (name, description), active memberships (`role`, `joined_at_utc`), group messages, and centered system notices MUST persist durably across page reloads, sign-out/sign-in cycles, and device switches, and MUST converge promptly in real time across multiple simultaneous sessions/tabs of each active member without reload. *(Covers AC-1.1, AC-2.1, AC-4.1, AC-4.2, AC-5.2, INV-9)*
- **FR-024**: Failed group creation, metadata editing, or member addition requests (due to connectivity loss, non-existent targets, or transient server errors) MUST display a clear, neutral English error notice without falsely reporting success or corrupting local/form state. Group creation, metadata editing, and member addition MUST enforce observable rate limiting returning a clear, neutral retry-later notice when throttled. *(Covers INV-10)*
- **FR-025**: All new UI controls and surfaces introduced by this specification (create-group entry point and modal/drawer, participant selector, group header and details panel, edit-group form, add-members selector, member role badges, and centered system notices) MUST integrate cleanly with `002`–`007`, satisfy WCAG 2.2 AA standards (keyboard operability, focus trapping and restoration in modals/drawers, `Escape` closing only the active overlay/panel without unintended conversation deselection, visible focus indicators, contrast at least `4.5:1`, touch targets at least `44x44px` on primary controls, zero horizontal overflow down to `320px`), use 100% English copy preserving exact upstream literals (`"Groups"`, `"Admin"`, `"Regular Member"`), and introduce zero prohibited media or out-of-scope controls. *(Covers INV-10)*

---

### Key Entities *(conceptual only — no storage or implementation details)*

- **Group Conversation** *(extends Conversation from `003`–`007`)*: A multi-person text conversation shared by 2 to 100 active members (scaling down to 1 active member upon departures in Sprint 7 `009`).
  - Attributes: unique identifier, `name` (trimmed plain text, `1..100` Unicode code points), `description` (optional plain text, `0..500` Unicode code points, nullable/empty), `created_by_user_id`, `created_at_utc` (authoritative server UTC timestamp), and `last_activity_at_utc` (latest message or system notice UTC timestamp governing unified sidebar ordering).
  - Relationships: has between 2 and 100 active **Group Memberships** at creation (and up to 100 active memberships thereafter); contains chronologically ordered **Messages** and **Group System Notices**.
- **Group Membership**: Represents a user's participation, role, and visibility boundary within a specific **Group Conversation**.
  - Attributes: `group_id`, `user_id`, `role` (`Admin` or `Regular Member`), `status` (`Active` in `008`; prepared for `Departed`/`Removed` states in Sprint 7 `009`), and `joined_at_utc` (authoritative server UTC timestamp establishing the WhatsApp-style post-join visibility boundary for feed, pagination, and in-conversation search).
  - Relationships: links one **User Account** to one **Group Conversation** with at most one active membership per `(group_id, user_id)` pair; resolves live authoritative `display_name` and immutable `@username` from **User Account**.
- **Group System Notice**: A centered, visually distinct, chronological non-user event entry inside a **Group Conversation** announcing a governance or membership milestone.
  - Attributes: unique identifier, `group_id`, `notice_type` (`group_created`, `group_renamed`, `member_added` in `008`; extensible to `member_left`, `member_removed`, `member_promoted`, `member_demoted` in `009`), `actor_user_id` (who performed the action), optional `target_user_id` (who was added), optional `new_group_name` (for rename notices), and `created_at_utc` (authoritative server UTC timestamp).
  - Relationships: belongs to one **Group Conversation**; visible to active members whose `joined_at_utc <= created_at_utc`; updates unified sidebar preview and ordering; cannot be edited, deleted, or quoted.
- **Group Live Update Event** *(extends Live Update Event from `004`–`007`)*: Real-time synchronization notification delivered strictly to active, non-revoked sessions of current active members of a **Group Conversation**.
  - Categories: `group_created` (adds new group live to every initial member's sidebar), `group_updated` (updates group name and/or description live in headers, sidebars, and open details panels, plus rename system notice when renamed), and `group_members_added` (updates member list and count live for existing members, appends addition system notice, and adds group live to newly added members' sidebars).
  - Relationships: scoped strictly to current active members so former members in Sprint 7 (`009`) automatically stop receiving post-departure updates.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001 (100% acceptance criteria coverage):** 100% of in-scope acceptance criteria across `US-15`, `US-16`, `US-17`, `US-22` (S1 and S2 for `008` operations, plus S3 active-member scoping readiness), and `US-07` pass end to end.
- **SC-002 (100% authoritative validation, capacity, role & atomic blocking enforcement):** 100% of invalid group names/descriptions, out-of-range participant counts (`< 2` or `> 100` at creation, `> 100` on member additions including concurrent races), duplicate active member additions, `Regular Member` edit/add attempts, and blocked-user group creation or addition attempts are rejected authoritatively on the server with 0 partial state mutations and 0 explicit block disclosures.
- **SC-003 (0% pre-join history leakage):** Newly added group members observe 0 pre-join messages in the initial message feed, 0 pre-join messages when paginating older history, 0 pre-join exposures via quoted-reply jumps, and 0 pre-join matches in in-conversation search (`US-34`).
- **SC-004 (100% live multi-member synchronization without reload):** 100% of group creations, renames, description updates/clears, member additions, centered system notices, and group messages/edits/deletions reflect live across all active members' headers, unified sidebars (`All` / `Groups` / `Unread`), message feeds, and open group details panels without page reload, and 100% persist durably across reloads, sign-outs, and device switches.
- **SC-005 (100% shared-group continuity under active blocks):** Already-shared groups continue delivering 100% of messages, edits, deletions, quoted replies, and system notices normally between users with an active block, with 0 block-induced interruptions.
- **SC-006 (Pure WhatsApp group anatomy, accessibility & strict text-only scope):** 100% of other participants' left-aligned group messages display the sender's live `display_name` above the text while 100% of own right-aligned messages omit it; 0 horizontal overflow down to `320px` width; 100% WCAG 2.2 AA compliance (focus trapping in modals/drawers, `Escape` overlay handling, minimum `44x44px` primary touch targets, contrast at least `4.5:1`); 100% English UI copy preserving exact upstream literals; and 0 prohibited controls.

---

## Assumptions

- **A-001 (No system notice for description-only edits):** Consistent with `docs/project-statement.md` Section 4 (which lists the seven exact system notice types: group creation, member added, member left, member removed, group renamed, role promotion, and role demotion) and `US-16` S1 vs. S2, renaming a group emits a centered system notice while updating or clearing only the group description updates group details live without emitting a system notice.
- **A-002 (Multi-user selection and atomic rejection):** Both the create-group participant selector (`US-15`) and the add-members selector (`US-17`) allow selecting one or more eligible registered users in a single submission. If any selected target has blocked the acting user or causes the 100-member cap to be exceeded, the entire submission is rejected atomically so zero partial groups or partial additions occur.
- **A-003 (Group member list ordering and sidebar preview format):** Exact member list sort order inside the group details panel (for example, Admins first followed by Regular Members alphabetically, or join order) is deferred to `/speckit-plan` provided it is deterministic and stable across reloads. In the unified sidebar preview (`004` `INV-3`), group messages follow WhatsApp conventions (displaying `"You: <text>"` for own non-deleted messages, `"<Sender>: <text>"` for other members' non-deleted messages, neutral `"This message was deleted"` for deleted latest messages per `007`, and the system notice text directly when a system notice is the latest visible activity).
- **A-004 (Rate-limiting parameters deferred):** Consistent with `001`–`007`, exact numeric rate-limit thresholds and cooldown windows for group creation, metadata editing, and member addition are deferred to `/speckit-plan`.
- **A-005 (Exact English microcopy flexibility):** Except for normative UI literals mandated by `docs/project-statement.md` and `docs/user-stories/04-group-conversations.md` (`"Groups"`, `"Admin"`, `"Regular Member"`, `"Edited"`, `"This message was deleted"`), exact wording for system notices (e.g., `"Elena created the group"`, `"Elena renamed the group to Algorithms Study"`, `"Elena added Lucia"`), discreet neutral block-refusal notices, empty-description notes, and validation messages may be refined during planning/implementation as long as they remain calm, clear, discreet, and 100% English.

---

## Out of Scope

The following capabilities are explicitly excluded from `008-groups-creation-and-membership`:

- **Sprint 7 (`009-groups-governance-and-departures`) group governance and departures:** Removing members including other Admins (`US-18`), promoting Regular Members to Admin and demoting other Admins (`US-19`), leaving a group voluntarily with automatic longest-standing Admin succession (`US-20`), read-only departed group views, removing departed groups from the sidebar, re-joining former members with absence-gap exclusion (`US-21`), and end-to-end verification of `US-22` Scenario 3 (stopping live updates for former members after departure). `008` keeps the membership and active-member-scoped live-update model ready for `009` while scoping live updates in `008` to group creation, renaming, description updates, and member additions.
- **Sprint 8 (`010-presence-typing-and-receipts`) real-time signals:** Live typing indicators in groups (`US-36`) and group delivery/read receipts with per-member reader details (`US-38`).
- **Sprint 9 (`011-persistence-and-multi-device-sync`, `012-offline-recovery`) reliability hardening:** Full cross-feature multi-device synchronization hardening beyond standard live sync (`US-39`) and offline `"Not sent"` / `"Retry"` message queues with cursor catch-up (`US-40`).
- **Constitution Principle I prohibited features:** Group photos/avatars, media, files, attachments, voice notes, voice/video calls, stickers, GIFs, rich link previews, emoji reactions, pinned messages, polls, automated bots, reply threads, sub-channels, multi-channel communities, global message search across conversations, rich text formatting, self-chat, disappearing messages, and platform-wide moderation/analytics dashboards.
