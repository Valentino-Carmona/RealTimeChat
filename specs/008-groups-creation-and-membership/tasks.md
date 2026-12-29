# Tasks: Groups Creation and Membership

**Input**: Design documents from `/specs/008-groups-creation-and-membership/`  
**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/rest-api.md](contracts/rest-api.md), [contracts/websocket-protocol.md](contracts/websocket-protocol.md), [contracts/ui-routes.md](contracts/ui-routes.md), [quickstart.md](quickstart.md)

**Tests**: Strict TDD is mandatory across Foundational verifiable logic and every User Story phase via explicit `[RED] → [GREEN]` task pairs.

**Organization**: Tasks are grouped by phase and User Story in priority order (`US1`=`US-15` P1 -> `US2`=`US-17` P1 -> `US3`=`US-07` P1 -> `US4`=`US-16` P2 -> `US5`=`US-22` P2) to enable independent implementation, verification, and incremental delivery.

## Format: `- [ ] TXXX [P?] [USx?] [RED|GREEN?] Description with exact file path (depends on TXXX; covers ...)`

- **[P]**: Parallelizable across distinct files with no pending dependencies (never set on a `[GREEN]` task relative to its own `[RED]` task).
- **[USx]**: User story label (`[US1]`=`US-15`, `[US2]`=`US-17`, `[US3]`=`US-07`, `[US4]`=`US-16`, `[US5]`=`US-22`); omitted in Setup, Foundational, and Polish phases.
- **[RED] / [GREEN]**: Strict TDD test-first pairs.

---

## Phase 1: Setup (Baseline & Migration Readiness)

**GitHub Issue**: [#121](https://github.com/Valentino-Carmona/RealTimeChat/issues/121)

**Purpose**: Confirm clean schema head and existing test harness readiness before modifying models or adding migrations.

- [X] T001 Verify local PostgreSQL and Alembic head (`0010_qa_integrity_search`) plus clean baseline test execution via `backend/alembic/versions/0010_qa_integrity_and_search_indexes.py` and `backend/tests/conftest.py` (covers `plan.md` Technical Context)

---

## Phase 2: Foundational (Blocking Prerequisites)

**GitHub Issue**: [#122](https://github.com/Valentino-Carmona/RealTimeChat/issues/122)

**Purpose**: Core database schema, domain validators/errors/entities, batch blocking port, rate limits, `v: 1` WebSocket event contracts, unified DM+group message/conversation repository primitives, and shared frontend types/validation that MUST be complete before User Story implementation begins.

**⚠️ CRITICAL**: No User Story work can begin until this phase is complete.

### 2A. Schema Migration, ORM Models & Rate Limits

- [X] T002 [RED] Write migration round-trip and schema constraint tests (DM vs group check constraints, `conversation_members.role`/`status`/`left_at`/`joined_after_seq`, `messages.kind`/`system_notice_type` checks, `idx_conversations_group_name_lower_trgm`, `idx_conversation_members_active_conv`) in `backend/tests/integration/test_groups_schema_migration.py` and verify they fail before migration exists (depends on T001; covers `INV-2`, `INV-3`, `INV-5`, `INV-8`, `data-model.md` §1)
- [X] T003 [GREEN] Create Alembic migration `0011_groups_creation_and_membership.py` (`revision = "0011_groups_creation_membership"`, `down_revision = "0010_qa_integrity_search"`) and update ORM models in `backend/alembic/versions/0011_groups_creation_and_membership.py`, `backend/app/modules/conversations/infrastructure/models.py`, and `backend/app/modules/messaging/infrastructure/models.py` to satisfy T002 (depends on T002; covers `INV-2`, `INV-3`, `INV-5`, `INV-8`, `R-01`, `R-02`, `R-03`)
- [X] T004 [P] [RED] Write unit tests for `GROUP_CREATE_USER_RULE` (`10/60s`), `GROUP_UPDATE_USER_RULE` (`20/60s`), and `GROUP_MEMBERS_ADD_USER_RULE` (`20/60s`) in `backend/tests/unit/test_group_validators_and_rules.py` and verify failure before rules exist (depends on T001; covers `FR-024`, `INV-10`, `R-08`)
- [X] T005 [GREEN] Add `GROUP_CREATE_USER_RULE`, `GROUP_UPDATE_USER_RULE`, and `GROUP_MEMBERS_ADD_USER_RULE` to `backend/app/core/rate_limit.py` (depends on T004; covers `FR-024`, `INV-10`, `R-08`)

### 2B. Domain Validators, Errors, Entities & Batch Blocking Port

- [X] T006 [P] [RED] Write unit tests for `validate_group_name` (`1..100` Unicode code points, single-line, internal spaces preserved, rejecting line breaks/control/invisible/joiner-only) and `validate_group_description` (`0..500` multi-line, clearing empty/whitespace to `None`, rejecting non-printing control chars) in `backend/tests/unit/test_group_validators_and_rules.py` and verify failure (depends on T004; covers `FR-003`, `FR-008`, `FR-009`, `INV-2`, `R-04`, Edge Cases: boundary lengths & control chars)
- [X] T007 [GREEN] Implement `validate_group_name` and `validate_group_description` in `backend/app/modules/conversations/domain/validators.py`, plus group domain entities (`GroupRole`, `MembershipStatus`, `GroupMemberEntry`, `GroupDetail`, `CreateGroupResult`, `UpdateGroupResult`, `AddGroupMembersResult`, extended `ConversationSummary` with `partner: DirectoryUserEntry | None` and guarded `resolved_title` for `mypy --strict`, & extended `ParticipantVisibility`) in `backend/app/modules/conversations/domain/entities.py` and group domain errors (`GroupAdminRequiredError`, `GroupMemberNotAllowedError`, `GroupInvalidMembersError`, `GroupMemberLimitReachedError`, `GroupMemberAlreadyExistsError`) in `backend/app/modules/conversations/domain/errors.py` (depends on T006; covers `FR-003`, `FR-008`, `FR-009`, `INV-2`, `INV-3`, `INV-4`, `INV-6`, `R-04`, `R-05`)
- [X] T008 [P] [RED] Write integration test for batch `BlockingRepository.has_any_blocker_among(blocked_id, candidate_blocker_ids)` (empty set, no blocker, single blocker, mixed blocked + unblocked set, reverse direction ignored) in `backend/tests/integration/test_groups_creation_and_membership.py` and verify failure (depends on T003; covers `FR-015`, `INV-6`, `R-05`)
- [X] T009 [GREEN] Add `has_any_blocker_among` to `BlockingQueryPort` in `backend/app/modules/blocking/domain/ports.py` and implement it in `backend/app/modules/blocking/infrastructure/repository.py` using `idx_user_blocks_blocked_user_id` (depends on T008; covers `FR-015`, `INV-6`, `R-05`)

### 2C. Real-Time `v: 1` Group Event Contracts & Unified Messaging/Sidebar Projections

- [X] T010 [P] [RED] Write unit tests for `group_created`, `group_updated` (with `description_updated`, default `group_description: str | None = None`, and `system_notice: MessageItemPayload | SystemNoticePayload | None = None` preserving `004` seam compatibility), `group_members_added`, nullable `ConversationSnapshotPayload.partner` + group metadata fields, and `MessageItemPayload.kind`/`system_notice_type` serialization in `backend/tests/unit/test_realtime_group_events.py` and verify failure (depends on T007; covers `FR-005`, `FR-007`, `FR-008`, `FR-013`, `FR-018`, `FR-019`, `INV-9`, `contracts/websocket-protocol.md`)
- [X] T011 [GREEN] Extend `backend/app/modules/realtime/domain/events.py` with `GroupMemberPayload`, `GroupCreatedPayload`, `GroupMembersAddedPayload`, backward-compatible `GroupUpdatedPayload` (`group_description: str | None = None`, `system_notice: MessageItemPayload | SystemNoticePayload | None = None`), nullable-partner `ConversationSnapshotPayload`, and `MessageItemPayload` (depends on T010; covers `FR-005`, `FR-007`, `FR-008`, `FR-013`, `FR-018`, `FR-019`, `INV-9`, `R-07`)
- [X] T012 [RED] Write integration tests verifying unified DM+group `GET /api/v1/conversations` (including `filter=groups`, `filter=all`, `filter=unread` counting `kind='user_message'` only), `GET /api/v1/search` matching group names (non-`@` only), DM-only guard on `hide`/`clear`, live `US-04` system-notice formatting, and system-notice immutability (cannot edit/delete/quote/search) in `backend/tests/integration/test_groups_creation_and_membership.py` and verify failure (depends on T003, T007, T008; covers `FR-001`, `FR-020`, `FR-021`, `FR-022`, `INV-5`, `INV-8`, `INV-9`, `R-02`, `R-06`)
- [X] T013 [GREEN] Update `backend/app/modules/conversations/infrastructure/repository.py`, `backend/app/modules/conversations/application/service.py`, `backend/app/modules/conversations/api/schemas.py`, `backend/app/modules/messaging/domain/entities.py`, `backend/app/modules/messaging/infrastructure/repository.py`, `backend/app/modules/messaging/application/service.py`, and `backend/app/modules/messaging/api/schemas.py` to support unified DM+group sidebar/search queries, `partner is not None` guards in `ConversationSummaryResponse.from_entity` and snapshot payload builders (`mypy --strict`), `ParticipantVisibility.joined_at`/`joined_after_seq`/`is_read_only`, live dynamic system-notice formatting, `kind='user_message'` unread/search filtering, DM-only hide guard, and system-notice edit/delete/quote rejection (depends on T011, T012; covers `FR-001`, `FR-014`, `FR-020`, `FR-021`, `FR-022`, `INV-1`, `INV-5`, `INV-7`, `INV-8`, `INV-9`, `R-02`, `R-03`, `R-06`)

### 2D. Frontend Shared Validation, Types & Real-Time Group Cache Handlers

- [X] T014 [P] [RED] Write unit tests for client Unicode code-point group name/description validation (`group-validation.ts`) mirroring `INV-2` rules in `frontend/tests/unit/group-validation.test.ts` and verify failure (depends on T001; covers `FR-003`, `FR-008`, `FR-009`, `INV-2`, `R-04`)
- [X] T015 [GREEN] Implement `frontend/src/features/conversations/group-validation.ts` and extend shared TypeScript contracts in `frontend/src/features/conversations/types.ts`, `frontend/src/features/messaging/types.ts` (including `toFeedItem` for `user_message` vs `system_notice`), `frontend/src/features/shell/conversation-data.tsx`, and `frontend/src/features/realtime/types.ts` (preserving optional `group_description?: string | null` and `system_notice: RealtimeMessagePayload | GroupSystemNotice | null` on `GroupUpdatedPayload` for `004` seam compatibility) (depends on T014; covers `FR-003`, `FR-008`, `FR-009`, `FR-021`, `FR-022`, `INV-2`, `INV-8`, `R-04`)
- [X] T016 [P] [RED] Write unit tests for `group_created`, `group_updated` (`renamed` vs `description_updated` preserving sidebar order, and handling both `RealtimeMessagePayload` and `004` `GroupSystemNotice` shapes), and `group_members_added` TanStack Query cache reconciliation and reconnect invalidation in `frontend/tests/unit/realtime-group-events.test.ts` and verify failure (depends on T015; covers `FR-005`, `FR-007`, `FR-008`, `FR-013`, `FR-018`, `FR-023`, `INV-8`, `INV-9`, `contracts/websocket-protocol.md`)
- [X] T017 [GREEN] Implement `group_created`, `group_updated` (handling both `RealtimeMessagePayload` and `GroupSystemNotice` notice shapes so `004` seam tests pass untouched), and `group_members_added` handlers in `frontend/src/features/realtime/event-handlers.ts`, add `GROUP_DETAIL_QUERY_KEY` and nullable-partner `toConversationSummary` in `frontend/src/features/conversations/api.ts`, and invalidate `GROUP_DETAIL_QUERY_KEY` on reconnect in `frontend/src/features/realtime/use-realtime-sync.ts` (depends on T016; covers `FR-005`, `FR-007`, `FR-008`, `FR-013`, `FR-018`, `FR-023`, `INV-8`, `INV-9`, `R-07`)

**Checkpoint**: Foundation complete — database schema, domain rules, blocking port, unified DM+group projections, and real-time event contracts are green and ready for User Story phases.

---

## Phase 3: User Story 1 - Create a new group conversation (Priority: P1) 🎯 MVP

**GitHub Issue**: [#123](https://github.com/Valentino-Carmona/RealTimeChat/issues/123)

**Goal**: Signed-in users can create a group (1–100 char name, optional <=500 char description, 2–100 total participants) with creator assigned as `Admin`, selected users as `Regular Member`, a centered `group_created` system notice, immediate opening for the creator, and live unified sidebar appearance for all initial members.

**Independent Test**: Verify invalid names/descriptions, 0 or >99 selected users, self-selection, and non-existent targets fail cleanly with 0 groups created; verify valid creation persists creator as `Admin` and others as `Regular Member`, records `"<Creator> created the group"`, opens the group for the creator, appears live in every member's unified sidebar and `Groups` filter (`unread_count == 0`), and supports plain-text group messaging with sender display names on others' left-aligned bubbles only (`V-01`, `V-08`).

### Tests & Implementation for User Story 1

- [X] T018 [US1] [RED] Write backend integration tests for `POST /api/v1/conversations/groups` covering valid 2-member and 100-member creation, creator `Admin` / others `Regular Member` roles, `group_created` system notice, `422` invalid name/description/participant count (`< 2`, `> 100`, self-selection, duplicate inflation), `400` non-existent user, `401` unauthenticated, `429` rate limit, and live `group_created` WS delivery to all initial members in `backend/tests/integration/test_groups_creation_and_membership.py` and verify failure (depends on T005, T009, T013; covers `FR-001`, `FR-003`, `FR-004`, `FR-005`, `FR-023`, `FR-024`, `INV-1`–`INV-4`, `INV-8`–`INV-10`, `AC-1.1`–`AC-1.3`)
- [X] T019 [US1] [GREEN] Implement `create_group` in `backend/app/modules/conversations/infrastructure/repository.py`, `backend/app/modules/conversations/application/service.py`, `backend/app/modules/conversations/api/schemas.py`, and `POST /api/v1/conversations/groups` in `backend/app/modules/conversations/api/router.py` (depends on T018; covers `FR-001`, `FR-003`, `FR-004`, `FR-005`, `FR-023`, `FR-024`, `INV-1`–`INV-4`, `INV-8`–`INV-10`, `contracts/rest-api.md` §1.1)
- [X] T020 [P] [US1] [RED] Write frontend unit tests for `CreateGroupModal` (name/description counters & validation, directory search participant selection, self/duplicate exclusion, `< 2` / `> 100` bounds, honest error banner preserving inputs, focus trap/restore, `Escape` dismissal, `201` navigation) and `ShellSidebar` `"New group"` entry point & group preview formatting (`"You: "` / `"<Sender>: "` / `"This message was deleted"` / raw system notice) in `frontend/tests/unit/create-group-modal.test.tsx` and verify failure (depends on T017; covers `FR-002`, `FR-003`, `FR-004`, `FR-005`, `FR-021`, `FR-022`, `FR-024`, `FR-025`, `INV-2`, `INV-3`, `INV-8`, `INV-10`, `contracts/ui-routes.md` §2–§3)
- [X] T021 [US1] [GREEN] Implement `useCreateGroup` in `frontend/src/features/conversations/api.ts`, create `frontend/src/features/conversations/components/CreateGroupModal.tsx`, wire `"New group"` button and group sidebar preview formatting / `Groups` empty state in `frontend/src/features/shell/components/ShellSidebar.tsx`, update `frontend/src/features/messaging/components/MessageFeed.tsx` for `system_notice` items without unread-divider/action-menu regressions, and wire `CreateGroupModal` + `toFeedItem` + `Escape` guard in `frontend/src/features/shell/AppShell.tsx` (depends on T019, T020; covers `FR-002`–`FR-005`, `FR-020`–`FR-022`, `FR-024`, `FR-025`, `INV-8`, `INV-10`, `R-09`)

**Checkpoint**: User Story 1 (`US-15`) MVP is independently functional and verifiable end-to-end (create groups, send/receive group messages with pure WhatsApp sender labels and centered creation notice, unified sidebar & `Groups` filter).

---

## Phase 4: User Story 2 - Add members to a group (Priority: P1)

**GitHub Issue**: [#124](https://github.com/Valentino-Carmona/RealTimeChat/issues/124)

**Goal**: Group `Admin`s can add registered users (1 to remaining capacity up to 100) as `Regular Member` with microsecond-safe WhatsApp-style post-join history boundaries across feed, pagination, quotes, and in-conversation search, recording one centered `member_added` system notice per added user and updating all active members live.

**Independent Test**: In a group with 5 pre-join messages, verify `Regular Member` has no add controls and direct `POST .../members` returns `403`; verify duplicate active members are excluded/rejected (`409`); verify row-locked concurrent additions cannot exceed `100` (`409`); verify newly added member joins as `Regular Member`, gets 1 centered notice per added user, sees the group live in their sidebar, and observes `0` pre-join messages across feed, pagination, quoted previews, and `US-34` search (`V-04`, `V-05`).

### Tests & Implementation for User Story 2

- [X] T022 [US2] [RED] Write backend integration tests for `POST /api/v1/conversations/{id}/members` covering Admin addition (single and multi-user batch -> 1 `member_added` notice per user), post-join visibility boundary (`0` pre-join messages in `GET /messages`, pagination, `GET /messages/search`, and `is_visible_to_viewer=false` / `body_snippet=null` on quotes referencing pre-join originals), `409 group_member_already_exists` on duplicate active member, `409 group_member_limit_reached` on 100-member cap (including 98+3 atomic rejection and concurrent 99+1 race), `403 group_admin_required` for `Regular Member`, `404 conversation_unavailable` for non-member, `400` non-existent user, `429` rate limit, and live `group_members_added` WS delivery in `backend/tests/integration/test_groups_creation_and_membership.py` and verify failure (depends on T019; covers `FR-001`, `FR-010`–`FR-014`, `FR-023`, `FR-024`, `INV-1`, `INV-3`–`INV-5`, `INV-8`–`INV-10`, `AC-2.1`–`AC-2.3`, `AC-2.5`, Edge Cases: 100-cap race, duplicates, post-join quotes/search)
- [X] T023 [US2] [GREEN] Implement row-locked `add_group_members` in `backend/app/modules/conversations/infrastructure/repository.py`, `backend/app/modules/conversations/application/service.py`, `backend/app/modules/conversations/api/schemas.py`, and `POST /api/v1/conversations/{id}/members` in `backend/app/modules/conversations/api/router.py` (depends on T022; covers `FR-010`–`FR-014`, `FR-023`, `FR-024`, `INV-3`–`INV-5`, `INV-8`–`INV-10`, `R-03`, `R-05`, `contracts/rest-api.md` §1.4)
- [X] T024 [P] [US2] [RED] Write frontend unit tests for `AddGroupMembersView` (Admin-only visibility, directory search excluding already-active members, remaining capacity indicator, `100`-member cap disabled state and error notice, discreet error alert preserving state, `200` cache update) in `frontend/tests/unit/group-details-drawer.test.tsx` and verify failure (depends on T021; covers `FR-010`, `FR-011`, `FR-012`, `FR-013`, `FR-024`, `FR-025`, `INV-3`, `INV-4`, `INV-10`, `contracts/ui-routes.md` §4.3)
- [X] T025 [US2] [GREEN] Implement `useAddGroupMembers` in `frontend/src/features/conversations/api.ts` and create `frontend/src/features/conversations/components/AddGroupMembersView.tsx` (depends on T023, T024; covers `FR-010`–`FR-013`, `FR-024`, `FR-025`, `INV-3`, `INV-4`, `INV-10`, `R-09`)

**Checkpoint**: User Story 2 (`US-17`) is independently functional — Admins add members atomically with exact WhatsApp post-join boundaries, 100-member concurrency safety, and live synchronization.

---

## Phase 5: User Story 3 - Enforce blocking rules in groups (Priority: P1)

**GitHub Issue**: [#125](https://github.com/Valentino-Carmona/RealTimeChat/issues/125)

**Goal**: Users who blocked someone cannot be pulled into new or existing groups by the blocked user (atomic discreet rejection with 0% block disclosure), unblock immediately restores eligibility, and already-shared groups continue working 100% normally for both participants.

**Independent Test**: Have Alice block Bob (`US-06`): verify Bob cannot create a group with `{Alice}` or `{Alice, Charlie}` (`403 group_member_not_allowed`, 0 groups created, neutral notice); verify Admin Bob cannot add `{Alice}` or `{Alice, Charlie}` to an existing group (`403`, 0 added, 0 notices); verify inside an already-shared group both send, receive, edit (within 15 min), delete (within 15 min), quote, search, and view notices normally; verify Alice unblocking Bob (`US-09`) restores group creation/addition (`V-02`, `V-06`).

### Tests & Implementation for User Story 3

- [X] T026 [US3] [RED] Write backend integration tests for `US-07` covering: (a) atomic discreet `403 group_member_not_allowed` when blocked user creates a group including blocker alone or alongside unblocked user (0 groups created, 0 block disclosure); (b) atomic discreet `403 group_member_not_allowed` when blocked Admin adds blocker alone or alongside unblocked user to an existing group (0 members added, 0 notices); (c) unblock restoration (`DELETE /api/v1/blocks/{id}`) re-enabling creation and addition; and (d) full shared-group continuity under active one-way and mutual blocks (send, live WS `message_created`, edit within 15 min, delete within 15 min, quoted reply, search, `can_modify_messages=true`) in `backend/tests/integration/test_groups_creation_and_membership.py` and verify failure/verification gaps (depends on T019, T023; covers `FR-015`, `FR-016`, `INV-6`, `INV-7`, `AC-1.4`, `AC-2.4`, `AC-3.1`–`AC-3.3`, `SC-002`, `SC-005`)
- [X] T027 [US3] [GREEN] Verify and harden atomic `BlockingQueryPort.has_any_blocker_among` enforcement in `backend/app/modules/conversations/application/service.py` (`create_group`, `add_group_members`) and group block-exemption paths in `backend/app/modules/conversations/infrastructure/repository.py` and `backend/app/modules/messaging/infrastructure/repository.py` until all T026 tests pass (depends on T026; covers `FR-015`, `FR-016`, `INV-6`, `INV-7`, `R-05`)
- [X] T028 [P] [US3] [RED] Write frontend unit tests confirming discreet neutral refusal banner (`"Some selected users cannot be added to this group."`) in `CreateGroupModal` and `AddGroupMembersView` on `403 group_member_not_allowed` (preserving form inputs and never naming the blocker) and confirming shared-group composer/edit/delete/reply stay enabled even if a member is blocked in `frontend/tests/unit/create-group-modal.test.tsx` and `frontend/tests/unit/group-details-drawer.test.tsx` (depends on T021, T025; covers `FR-015`, `FR-016`, `INV-6`, `INV-7`, `SC-002`, `SC-005`)
- [X] T029 [US3] [GREEN] Ensure discreet `403 group_member_not_allowed` error surface in `frontend/src/features/conversations/components/CreateGroupModal.tsx` and `frontend/src/features/conversations/components/AddGroupMembersView.tsx`, and confirm `AppShell.tsx` never renders `BlockedComposerNotice` when `activeConversation.type === "group"` (depends on T027, T028; covers `FR-015`, `FR-016`, `INV-6`, `INV-7`)

**Checkpoint**: User Story 3 (`US-07`) is independently functional — all three P1 stories (`US-15`, `US-17`, `US-07`) satisfy WhatsApp group creation, membership, post-join privacy, and blocking semantics.

---

## Phase 6: User Story 4 - Edit group name and description (Priority: P2)

**GitHub Issue**: [#126](https://github.com/Valentino-Carmona/RealTimeChat/issues/126)

**Goal**: Group `Admin`s can rename the group (live header/sidebar/search/details update + centered `group_renamed` notice) and update or clear the optional description (live open-details update with 0 notice and unchanged sidebar position/timestamp), while `Regular Member`s cannot edit and invalid inputs preserve previous values.

**Independent Test**: Verify `Regular Member` sees no edit controls and direct `PATCH .../group` returns `403`; verify invalid name/description returns `422` leaving prior values intact; verify identical name emits 0 duplicate rename notices; verify rename updates header/sidebar/search/open drawer live with centered notice (`unread_count` unchanged); verify description update and clear sync live to open drawer without notice or sidebar reorder (`V-03`).

### Tests & Implementation for User Story 4

- [ ] T030 [US4] [RED] Write backend integration tests for `PATCH /api/v1/conversations/{id}/group` covering Admin rename (`group_renamed` notice, `last_message_at` bump, `group_updated` `action="renamed"` WS event, `unread_count` unchanged), Admin description-only update and clear to `null` (0 notices, unchanged `last_message_at`, `group_updated` `action="description_updated"` with `system_notice=null`), identical-name/description no-op (0 notices, 0 WS events), `422` invalid name/description leaving prior values intact, `403 group_admin_required` for `Regular Member`, `404` for non-member/DM, and `429` rate limit in `backend/tests/integration/test_groups_creation_and_membership.py` and verify failure (depends on T019; covers `FR-001`, `FR-006`–`FR-009`, `FR-023`, `FR-024`, `INV-1`, `INV-2`, `INV-4`, `INV-8`–`INV-10`, `AC-4.1`–`AC-4.4`)
- [ ] T031 [US4] [GREEN] Implement `update_group` in `backend/app/modules/conversations/infrastructure/repository.py`, `backend/app/modules/conversations/application/service.py`, `backend/app/modules/conversations/api/schemas.py`, and `PATCH /api/v1/conversations/{id}/group` in `backend/app/modules/conversations/api/router.py` (depends on T030; covers `FR-006`–`FR-009`, `FR-023`, `FR-024`, `INV-2`, `INV-4`, `INV-8`–`INV-10`, `R-04`, `R-06`, `R-07`, `contracts/rest-api.md` §1.3)
- [ ] T032 [P] [US4] [RED] Write frontend unit tests for `EditGroupForm` (Admin-only rendering, pre-populated values, `1..100` / `0..500` counters & validation preserving prior values on error, clearing description, Cancel/`Escape` dismissal, `200` save updates) in `frontend/tests/unit/group-details-drawer.test.tsx` and verify failure (depends on T024, T028; covers `FR-006`–`FR-009`, `FR-024`, `FR-025`, `INV-2`, `INV-4`, `INV-10`, `contracts/ui-routes.md` §4.2)
- [ ] T033 [US4] [GREEN] Implement `useUpdateGroup` in `frontend/src/features/conversations/api.ts` and create `frontend/src/features/conversations/components/EditGroupForm.tsx` (depends on T031, T032; covers `FR-006`–`FR-009`, `FR-024`, `FR-025`, `INV-2`, `INV-4`, `INV-10`, `R-09`)

**Checkpoint**: User Story 4 (`US-16`) is independently functional — Admins rename and update/clear group descriptions with live synchronization and strict validation.

---

## Phase 7: User Story 5 - Inspect group details and member list (Priority: P2)

**GitHub Issue**: [#127](https://github.com/Valentino-Carmona/RealTimeChat/issues/127)

**Goal**: Active group members click/tap the interactive group name in the conversation header (no separate info icon) to open a slide-over `GroupDetailsDrawer` showing the group name, description (or `"No description set."`), `"X / 100 members"`, and deterministically sorted active member list (`Admin` / `Regular Member` badges, live `display_name`, immutable `@username`), updating live without reload and excluding inactive/former members from live WS delivery for Sprint 7 readiness.

**Independent Test**: Verify `GET /api/v1/conversations/{id}/group` returns deterministic Admins-first sorted active members and `404` for non-members; verify clicking header group name opens right-anchored drawer (full-width mobile) closing via Close or `Escape` without deselecting conversation; verify live rename, description update, member addition, and `US-04` display-name update reflect live in open drawer; verify member with `status != 'active'` receives `0` WS group events (`V-07`).

### Tests & Implementation for User Story 5

- [ ] T034 [US5] [RED] Write backend integration tests for `GET /api/v1/conversations/{id}/group` (deterministic Admins-first alphabetical sort, live `US-04` `display_name` & immutable `@username`, `active_member_count` & `max_members=100`, `viewer_role`, `404 conversation_unavailable` for non-member/DM/non-existent) and active-member-only WS delivery (`status != 'active'` receives `0` `group_updated`/`group_members_added`/`message_created` events — Sprint 7 `US-22` S3 readiness) in `backend/tests/integration/test_groups_creation_and_membership.py` and verify failure (depends on T019, T023, T031; covers `FR-001`, `FR-017`, `FR-018`, `FR-019`, `FR-023`, `INV-1`, `INV-4`, `INV-9`, `AC-5.1`–`AC-5.3`, `R-06`, `R-07`)
- [ ] T035 [US5] [GREEN] Implement `get_group_detail` in `backend/app/modules/conversations/infrastructure/repository.py`, `backend/app/modules/conversations/application/service.py`, `backend/app/modules/conversations/api/schemas.py`, and `GET /api/v1/conversations/{id}/group` in `backend/app/modules/conversations/api/router.py` (depends on T034; covers `FR-001`, `FR-017`, `FR-018`, `FR-019`, `INV-1`, `INV-4`, `INV-9`, `contracts/rest-api.md` §1.2)
- [ ] T036 [P] [US5] [RED] Write frontend unit tests for `GroupDetailsDrawer` and interactive group header trigger in `ConversationPanel` (no separate info icon button, `"X members"` subtitle, `"No description set."` fallback, `"X / 100 members"`, `"Admin"` / `"Regular Member"` badges, Admin-only `"Edit group"` & `"Add members"` buttons hidden for `Regular Member`, live updates without reload, focus trap/restore, `Escape`/Close without deselecting conversation) in `frontend/tests/unit/group-details-drawer.test.tsx` and verify failure (depends on T025, T033; covers `FR-017`, `FR-018`, `FR-025`, `INV-4`, `INV-9`, `INV-10`, `AC-5.1`, `AC-5.2`, `contracts/ui-routes.md` §3.2, §4.1)
- [ ] T037 [US5] [GREEN] Implement `useGroupDetailQuery` in `frontend/src/features/conversations/api.ts`, create `frontend/src/features/conversations/components/GroupDetailsDrawer.tsx` integrating `EditGroupForm` and `AddGroupMembersView`, update `frontend/src/features/shell/components/ConversationPanel.tsx` with the interactive group name header trigger and member-count subtitle, and wire `GroupDetailsDrawer` + `isOverlayOpen` `Escape` isolation in `frontend/src/features/shell/AppShell.tsx` (depends on T035, T036; covers `FR-017`, `FR-018`, `FR-025`, `INV-4`, `INV-9`, `INV-10`, `R-09`)

**Checkpoint**: All five User Stories (`US-15`, `US-17`, `US-07`, `US-16`, `US-22`) are independently implemented and verified at unit and integration levels.

---

## Phase 8: Polish & Cross-Cutting Concerns

**GitHub Issue**: [#128](https://github.com/Valentino-Carmona/RealTimeChat/issues/128)

**Purpose**: Backward-compatibility test delta, comprehensive Playwright end-to-end suite covering `V-01`–`V-09`, and full `quickstart.md` CI quality gate verification.

- [ ] T038 Update `assertNoProhibitedControls` in `frontend/tests/e2e/responsive-app-shell.spec.ts` to remove `"New group"` from the prohibited-label list while preserving all other prohibited-control assertions per `contracts/ui-routes.md` §5 (depends on T021; covers `FR-002`, `FR-025`, `INV-10`)
- [ ] T039 [RED] Author Playwright E2E test suite `frontend/tests/e2e/groups-creation-and-membership.spec.ts` covering `V-01`–`V-09` from `specs/008-groups-creation-and-membership/quickstart.md` (multi-tab live creation/rename/description/add-member sync, WhatsApp post-join feed/search/quote boundary, atomic discreet blocking & unblock restoration, shared-group continuity under blocks, live `US-04` display-name sync, non-member `404`, `320px` mobile & desktop WCAG 2.2 AA touch targets / overflow / focus trap / `Escape` isolation, and zero prohibited controls) (depends on T029, T037, T038; covers `SC-001`–`SC-006`, `quickstart.md` `V-01`–`V-09`)
- [ ] T040 [GREEN] Execute full `specs/008-groups-creation-and-membership/quickstart.md` validation and CI quality gates (`alembic upgrade/downgrade/upgrade`, `ruff check`, `ruff format --check`, `mypy --strict app tests`, `pytest --cov=app`, `npm run lint`, `npm run typecheck`, `npm run test:coverage`, `npm run test:e2e`) and fix any integration/E2E defects until 100% of `001`–`008` checks pass green (depends on T039; covers `SC-001`–`SC-006`, Constitution Principle VIII)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: `T001` — starts immediately.
- **Phase 2 (Foundational)**: `T002`–`T017` — depends on `T001`; BLOCKS all User Stories.
- **Phase 3 (`US1` = `US-15`, P1 MVP)**: `T018`–`T021` — depends on Phase 2 completion.
- **Phase 4 (`US2` = `US-17`, P1)**: `T022`–`T025` — depends on `T019` (backend group creation) and `T021` (frontend shell integration).
- **Phase 5 (`US3` = `US-07`, P1)**: `T026`–`T029` — depends on `T019`, `T023`, `T025` (validates and hardens blocking across both creation and member addition + shared-group continuity).
- **Phase 6 (`US4` = `US-16`, P2)**: `T030`–`T033` — depends on `T019` (backend) and `T024` (frontend drawer test file); can run in parallel with Phase 4/5 backend work once `T019` lands.
- **Phase 7 (`US5` = `US-22`, P2)**: `T034`–`T037` — integrates `EditGroupForm` (`T033`) and `AddGroupMembersView` (`T025`) into `GroupDetailsDrawer` and wires `GET /group`.
- **Phase 8 (Polish & Validation)**: `T038`–`T040` — depends on all User Stories being complete.

### Strict TDD Order Inside Every Logical Unit

- Every `[GREEN]` task depends directly on its paired `[RED]` task (`T002→T003`, `T004→T005`, `T006→T007`, `T008→T009`, `T010→T011`, `T012→T013`, `T014→T015`, `T016→T017`, `T018→T019`, `T020→T021`, `T022→T023`, `T024→T025`, `T026→T027`, `T028→T029`, `T030→T031`, `T032→T033`, `T034→T035`, `T036→T037`, `T039→T040`).

---

## Parallel Opportunities

- **Within Phase 2 (Foundational)**:
  - `T004` (rate limit tests) and `T014` (frontend group validation tests) can run in parallel with `T002` (schema migration tests) right after `T001`.
  - `T006` (backend validators), `T008` (batch blocking port), and `T010` (WS event payloads) can run in parallel on distinct test files once their prerequisites complete.
  - `T014`–`T017` (frontend shared types/validation/WS handlers) can progress in parallel with `T008`–`T013` (backend blocking port & repository projections).
- **Across User Stories (after `T019` and `T021`)**:
  - Frontend `[RED]` unit test tasks (`T020`, `T024`, `T028`, `T032`, `T036`) operate on distinct frontend test files and can run in parallel with backend implementation tasks for the same story.
  - Backend `US4` (`T030`–`T031`) can proceed in parallel with `US2` frontend (`T024`–`T025`).

---

## Implementation Strategy

### MVP First (`US1` = `US-15`)

1. Complete Phase 1 (`T001`) + Phase 2 (`T002`–`T017`).
2. Complete Phase 3 (`T018`–`T021`) -> **STOP and VALIDATE** `US-15` independently (create groups, centered creation notice, live unified sidebar & `Groups` filter, plain-text group messaging with sender labels).

### Incremental Delivery

1. **Increment 1 (MVP)**: Phase 1 + Phase 2 + Phase 3 (`US-15`).
2. **Increment 2 (P1 Membership & Privacy)**: Phase 4 (`US-17` post-join boundary & 100-cap) + Phase 5 (`US-07` atomic discreet blocking & shared-group continuity).
3. **Increment 3 (P2 Governance Metadata & Inspection)**: Phase 6 (`US-16` rename & description editing) + Phase 7 (`US-22` slide-over group details & live member list).
4. **Increment 4 (Release Gate)**: Phase 8 (`T038`–`T040` Playwright E2E `V-01`–`V-09` and full CI quality gates).
