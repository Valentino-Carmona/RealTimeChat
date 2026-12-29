# Tasks: Groups Governance and Departures

**Input**: Design documents from `/specs/009-groups-governance-and-departures/`  
**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/rest-api.md](contracts/rest-api.md), [contracts/websocket-protocol.md](contracts/websocket-protocol.md), [contracts/ui-routes.md](contracts/ui-routes.md), [quickstart.md](quickstart.md)

**Tests**: Strict TDD is mandatory across Foundational verifiable logic and every User Story phase via explicit `[RED] -> [GREEN]` task pairs.

**Organization**: Tasks are grouped by phase and User Story in priority order (`US1`=`US-18` P1 -> `US2`=`US-20` P1 -> `US3`=`US-19` P2 -> `US4`=`US-21` P2) to enable independent implementation, verification, and incremental delivery.

## Format: `- [ ] TXXX [P?] [USx?] [RED|GREEN?] Description with exact file path (depends on TXXX; covers ...)`

- **[P]**: Parallelizable across distinct files with no pending dependencies (never set on a `[GREEN]` task relative to its own `[RED]` task).
- **[USx]**: User story label (`[US1]`=`US-18`, `[US2]`=`US-20`, `[US3]`=`US-19`, `[US4]`=`US-21`); omitted in Setup, Foundational, and Polish phases.
- **[RED] / [GREEN]**: Strict TDD test-first pairs.

---

## Phase 1: Setup (Baseline & Migration Readiness)

**GitHub Issue**: [#139](https://github.com/Valentino-Carmona/RealTimeChat/issues/139)

**Purpose**: Confirm clean schema head (`0011_groups_creation_membership`) and existing test harness readiness before modifying models or adding migration `0012`.

- [X] T001 Verify local PostgreSQL, Alembic head (`0011_groups_creation_membership`), and clean baseline test execution via `backend/alembic/versions/0011_groups_creation_and_membership.py` and `backend/tests/conftest.py` (covers `plan.md` Technical Context)

---

## Phase 2: Foundational (Blocking Prerequisites)

**GitHub Issue**: [#140](https://github.com/Valentino-Carmona/RealTimeChat/issues/140)

**Purpose**: Core database schema (`group_membership_intervals`, `conversation_members` governance/departed columns, updated `messages` check constraint), domain entities/errors, user-keyed rate limits, multi-interval visibility predicates, `v: 1` WebSocket event contracts, and shared frontend types/dialogs that MUST be complete before User Story implementation begins.

**⚠️ CRITICAL**: No User Story work can begin until this phase is complete.

### 2A. Schema Migration, ORM Models & Rate Limits

- [X] T002 [RED] Write migration round-trip (`0011 -> 0012 -> 0011 -> 0012`), backfill, and schema constraint integration tests (`group_membership_intervals` table, `uq_gmi_one_open_interval`, `idx_gmi_conv_user_visible`, `conversation_members.joined_order_seq`/`departed_group_name_snapshot`/`departed_last_activity_at`/`sidebar_removed_at` checks, dropped `ck_conversation_members_last_read_after_join` allowing pre-departure `last_read_at < joined_at` on re-addition, updated `ck_messages_system_notice_target`) in `backend/tests/integration/test_migration_0012.py` and verify failure before migration exists (depends on T001; covers `INV-3`, `INV-4`, `INV-6`, `INV-7`, `INV-8`, `data-model.md` §1)
- [X] T003 [GREEN] Create Alembic migration `0012_groups_governance_and_departures.py` (`revision = "0012_groups_gov_departures"`, `down_revision = "0011_groups_creation_membership"`, including dropping `ck_conversation_members_last_read_after_join`) and update ORM models in `backend/alembic/versions/0012_groups_governance_and_departures.py`, `backend/app/modules/conversations/infrastructure/models.py`, and `backend/app/modules/messaging/infrastructure/models.py` to satisfy T002 (depends on T002; covers `INV-3`, `INV-4`, `INV-6`, `INV-7`, `INV-8`, `R-01`, `R-02`, `R-03`, `R-04`)
- [X] T004 [P] [RED] Write unit tests for `GROUP_MEMBER_REMOVE_USER_RULE` (`20/60s`), `GROUP_MEMBER_ROLE_USER_RULE` (`20/60s`), `GROUP_LEAVE_USER_RULE` (`15/60s`), and `GROUP_SIDEBAR_REMOVE_USER_RULE` (`20/60s`) in `backend/tests/unit/test_group_governance_domain.py` and verify failure before rules exist (depends on T001; covers `FR-022`, `INV-9`, `R-07`)
- [X] T005 [GREEN] Add `GROUP_MEMBER_REMOVE_USER_RULE`, `GROUP_MEMBER_ROLE_USER_RULE`, `GROUP_LEAVE_USER_RULE`, and `GROUP_SIDEBAR_REMOVE_USER_RULE` to `backend/app/core/rate_limit.py` (depends on T004; covers `FR-022`, `INV-9`, `R-07`)

### 2B. Domain Entities, Errors, System-Notice Formatting & Multi-Interval Visibility Seam

- [X] T006 [P] [RED] Write unit tests for `format_system_notice_text` (all 7 notice types: `member_removed`, `member_left`, manual vs automatic `member_promoted`, other-Admin vs self `member_demoted`, preserving `008` types), `VisibilityInterval`, `is_message_row_visible_to_viewer` (single/multi-interval union, absence-gap exclusion, discarded-interval exclusion, departure-notice boundary), and new governance errors (`GroupSelfRemoveNotAllowedError`, `GroupMemberNotActiveError`, `GroupLastAdminCannotDemoteError`, `GroupMustLeaveBeforeRemovingError`) in `backend/tests/unit/test_group_governance_domain.py` and verify failure (depends on T004; covers `FR-004`, `FR-007`, `FR-008`, `FR-009`, `FR-011`, `FR-012`, `FR-017`, `FR-018`, `FR-019`, `FR-020`, `INV-2`, `INV-3`, `INV-6`, `INV-7`, `INV-8`, `R-01`, `R-04`, `R-05`)
- [X] T007 [GREEN] Implement `VisibilityInterval`, governance result dataclasses, extended `ParticipantVisibility` & `ConversationSummary` (`membership_status`), and extended `format_system_notice_text` in `backend/app/modules/conversations/domain/entities.py`, add governance domain errors in `backend/app/modules/conversations/domain/errors.py`, and update `is_message_row_visible_to_viewer`, `apply_message_visibility_cutoff`, `create_message_and_touch_conversation` (quote validation via `is_message_row_visible_to_viewer` and DM-only `is_hidden = False` auto-unhide scoped to `partner_id is not None`), and `_resolve_latest_for_viewers` (multi-interval `group_membership_intervals`) in `backend/app/modules/messaging/infrastructure/repository.py` plus WS quote projection in `backend/app/modules/messaging/application/service.py` (depends on T003, T006; covers `FR-016`, `FR-017`, `FR-018`, `FR-019`, `FR-020`, `INV-6`, `INV-7`, `INV-8`, `R-01`, `R-04`, `R-05`)
- [X] T008 [RED] Write integration tests verifying `create_group` opens initial `group_membership_intervals` (`start_seq=0`), multi-interval `EXISTS` SQL filtering across `list_messages_page`, `search_messages`, quoted-message visibility & quoting kept pre-departure messages, DM-only auto-unhide preserving sidebar-removed departed group `is_hidden=True`, `_resolve_latest_for_viewers` edit/delete fanout on kept pre-departure messages, and `list_conversations`/`get_conversation_for_member`/`search_combined` departed-group projection (frozen `departed_group_name_snapshot`, `group_description=None`, frozen `departed_last_activity_at`, preserved `unread_count`, `active_member_count=None`, `viewer_role=None`, `can_modify_messages=False`, `membership_status`, and `404` when `sidebar_removed_at IS NOT NULL`) in `backend/tests/integration/test_groups_governance_and_departures.py` and verify failure (depends on T003, T007; covers `FR-001`, `FR-016`, `FR-017`, `FR-018`, `FR-019`, `INV-1`, `INV-6`, `INV-7`, `data-model.md` §2)
- [X] T009 [GREEN] Update `backend/app/modules/conversations/infrastructure/repository.py`, `backend/app/modules/conversations/application/service.py`, and `backend/app/modules/conversations/api/schemas.py` so `create_group` inserts initial `group_membership_intervals`, `list_visible_dms`/`get_conversation_for_member`/`get_participant_visibility`/`get_participant_visibilities`/`get_participant_summaries_for_message`/`search_combined`/`mark_conversation_read` support non-removed departed groups with frozen snapshots (`group_description=None` when departed) and multi-interval visibility predicates, and `ConversationSummaryResponse` exposes additive `membership_status` (depends on T008; covers `FR-001`, `FR-016`, `FR-018`, `FR-019`, `INV-1`, `INV-6`, `INV-7`, `R-01`, `R-02`, `contracts/rest-api.md` §2)

### 2C. Real-Time `v: 1` Governance Event Contracts & Shared Frontend Primitives

- [X] T010 [P] [RED] Write backend unit tests for `GroupSidebarRemovedPayload` (`group_sidebar_removed`), extended `GroupUpdatedPayload` (`active_member_count`, `viewer_role`, `membership_status`), and `ConversationSnapshotPayload.membership_status` serialization in `backend/tests/unit/test_realtime_group_events.py` and verify failure (depends on T007; covers `FR-004`, `FR-007`, `FR-008`, `FR-011`, `FR-012`, `FR-017`, `FR-021`, `INV-6`, `INV-9`, `contracts/websocket-protocol.md`)
- [X] T011 [GREEN] Extend `backend/app/modules/realtime/domain/events.py` with `group_sidebar_removed` (`GroupSidebarRemovedPayload`), additive `membership_status` on `ConversationSnapshotPayload`, and additive `active_member_count`/`viewer_role`/`membership_status` on `GroupUpdatedPayload` (depends on T010; covers `FR-004`, `FR-007`, `FR-008`, `FR-011`, `FR-012`, `FR-017`, `FR-021`, `INV-6`, `INV-9`, `R-06`)
- [X] T012 [P] [RED] Write frontend unit tests for `GroupConfirmDialog` (Remove member, Leave group, and Remove from sidebar copy variants, focus trap & restoration, Cancel/backdrop/`Escape` no-op, `>= 44x44px` buttons, pending state) in `frontend/tests/unit/group-confirm-dialog.test.tsx` and verify failure (depends on T001; covers `FR-003`, `FR-010`, `FR-017`, `FR-023`, `INV-9`, `contracts/ui-routes.md` §2)
- [X] T013 [GREEN] Implement `frontend/src/features/conversations/components/GroupConfirmDialog.tsx` and extend shared TypeScript types in `frontend/src/features/conversations/types.ts`, `frontend/src/features/shell/conversation-data.tsx` (`membershipStatus`), `frontend/src/features/conversations/api.ts` (`toConversationSummary`), and `frontend/src/features/realtime/types.ts` (`GroupSidebarRemovedEvent`, additive `membership_status`/`active_member_count`/`viewer_role`) (depends on T012; covers `FR-003`, `FR-010`, `FR-017`, `FR-023`, `INV-9`, `R-06`, `R-08`)
- [X] T014 [P] [RED] Write frontend unit tests for `group_updated` (`member_removed`, `member_left`, `role_promoted`, `role_demoted`, `read_only_for_viewer=true` preserving `unread_count` and clearing draft/reply target + closing drawer), `group_sidebar_removed` (cache removal + clean active close signal), and re-added `group_members_added` (restoring active state + invalidating messages/search) in `frontend/tests/unit/realtime-group-governance-events.test.ts` and verify failure (depends on T013; covers `FR-004`, `FR-007`, `FR-008`, `FR-011`, `FR-012`, `FR-016`, `FR-017`, `FR-018`, `FR-019`, `FR-021`, `INV-6`, `INV-9`, `contracts/websocket-protocol.md` §3)
- [X] T015 [GREEN] Implement `group_updated` governance/read-only reconciliation, `group_sidebar_removed`, and re-addition `group_members_added` handling in `frontend/src/features/realtime/event-handlers.ts` and `frontend/src/features/realtime/control-store.ts` (depends on T014; covers `FR-004`, `FR-007`, `FR-008`, `FR-011`, `FR-012`, `FR-016`, `FR-017`, `FR-018`, `FR-019`, `FR-021`, `INV-6`, `INV-9`, `R-06`)

**Checkpoint**: Foundation complete — migration `0012`, multi-interval visibility predicates, departed-group projections, governance domain rules, rate limits, `v: 1` WS contracts, and shared frontend dialog/event primitives are green.

---

## Phase 3: User Story 1 - Remove members from a group (Priority: P1) 🎯 MVP

**GitHub Issue**: [#141](https://github.com/Valentino-Carmona/RealTimeChat/issues/141)

**Goal**: Active group `Admin`s can remove any other active member (both `Regular Member`s and other `Admin`s) after explicit confirmation, recording a centered `member_removed` system notice, updating active members live, transitioning the removed member immediately to read-only departed state (halting all post-removal live updates), and keeping 1-member groups open with their sole `Admin`.

**Independent Test**: Verify `Regular Member` sees no remove controls and direct `DELETE .../members/{uid}` returns `403 group_admin_required` with 0 mutations; verify self-remove returns `400 group_self_remove_not_allowed`; verify canceling Remove confirmation leaves target active; verify confirmed removal removes Regular Member and another Admin, emits centered `member_removed` notice without incrementing `unread_count`, updates active members live, switches removed member immediately to read-only across open tabs with 0 post-removal updates, and leaves a valid open 1-member group when removing the second-to-last member (`V-01`).

### Tests & Implementation for User Story 1

- [X] T016 [US1] [RED] Write backend integration tests for `DELETE /api/v1/conversations/{conversation_id}/members/{member_user_id}` covering Admin removes Regular Member, Admin removes another Admin, 2->1 member open-group continuity, `member_removed` notice (0 unread increment), interval closure (`end_seq = notice_seq`) + frozen snapshot, `403 group_admin_required` for Regular Member, `400 group_self_remove_not_allowed` for self, `409 group_member_not_active` for already-departed/non-active target, `404 conversation_unavailable` for outsider/DM/departed caller, `401` unauthenticated, `429` rate limit, and active-vs-removed WS `group_updated` scoping (with 0 subsequent WS updates to removed user) in `backend/tests/integration/test_groups_governance_and_departures.py` and verify failure (depends on T005, T009, T011; covers `FR-001`, `FR-002`, `FR-004`, `FR-005`, `FR-020`, `FR-021`, `FR-022`, `INV-1`, `INV-2`, `INV-3`, `INV-5`, `INV-6`, `INV-8`, `INV-9`, `AC-1.1`–`AC-1.3`)
- [X] T017 [US1] [GREEN] Implement `remove_group_member` in `backend/app/modules/conversations/infrastructure/repository.py`, `backend/app/modules/conversations/application/service.py`, `backend/app/modules/conversations/api/schemas.py`, and `DELETE /api/v1/conversations/{conversation_id}/members/{member_user_id}` in `backend/app/modules/conversations/api/router.py` (depends on T016; covers `FR-001`, `FR-002`, `FR-004`, `FR-005`, `FR-020`, `FR-021`, `FR-022`, `INV-1`, `INV-2`, `INV-3`, `INV-5`, `INV-6`, `INV-8`, `INV-9`, `contracts/rest-api.md` §1.1)
- [X] T018 [P] [US1] [RED] Write frontend unit tests for `GroupMemberActionMenu` remove action (hidden for Regular Member and Admin's own row, shown for other Regular Members and Admins, opens `GroupConfirmDialog` Remove confirmation, cancel is no-op, confirm invokes `useRemoveGroupMember` and surfaces honest error alert on failure) in `frontend/tests/unit/group-member-action-menu.test.tsx` and verify failure (depends on T015; covers `FR-002`, `FR-003`, `FR-004`, `FR-022`, `FR-023`, `INV-2`, `INV-9`, `contracts/ui-routes.md` §1.1/§2)
- [X] T019 [US1] [GREEN] Add `useRemoveGroupMember` hook in `frontend/src/features/conversations/api.ts`, create `frontend/src/features/conversations/components/GroupMemberActionMenu.tsx` (remove flow), and integrate member removal + `GroupConfirmDialog` into `frontend/src/features/conversations/components/GroupDetailsDrawer.tsx` (depends on T018; covers `FR-002`, `FR-003`, `FR-004`, `FR-022`, `FR-023`, `INV-2`, `INV-9`, `contracts/ui-routes.md` §1.1/§2)

**Checkpoint**: User Story 1 (`US-18`) is complete and independently verifiable — Admin-only member removal (including Admin-removes-Admin and 1-member continuity) works end-to-end with live sync and zero unauthorized mutations.

---

## Phase 4: User Story 2 - Leave a group voluntarily and transfer Admin automatically (Priority: P1)

**GitHub Issue**: [#142](https://github.com/Valentino-Carmona/RealTimeChat/issues/142)

**Goal**: Any active group member can leave a group voluntarily via `"Leave group"` inside the Group Details drawer after confirmation; if the leaving user was the sole remaining `Admin` while other members remain, `Admin` leadership transfers automatically and atomically to the longest-standing active member (`joined_at, joined_order_seq, user_id`) with a subsequent promotion notice visible only to active members; 2-member groups drop cleanly to open 1-member groups and 1-member groups drop cleanly to 0-member departed state without promotion.

**Independent Test**: Verify canceling Leave confirmation keeps the user active; verify Regular Member leave emits `member_left` and switches them immediately to read-only across tabs; verify sole Admin leave transfers Admin deterministically (including same-batch tie-breaker and current-membership seniority after re-join) with `"<Successor> became Admin"` visible to active members only (excluded from leaver's view) and immediate Admin controls for the successor; verify multi-Admin leave performs zero transfer; verify 2->1 stays open and 1->0 exits cleanly with no promotion (`V-03`, `V-04`).

### Tests & Implementation for User Story 2

- [X] T020 [US2] [RED] Write backend integration tests for `POST /api/v1/conversations/{conversation_id}/leave` covering Regular Member leave, sole Admin leave with deterministic longest-standing succession (including same-batch `joined_order_seq` tie-breaker and re-added member current-membership seniority), automatic `member_promoted` notice excluded from leaver's response/history/WS stream (`end_seq = left_notice_seq < promo_seq`), 2->1 member Admin leave leaving open 1-member group, 1->0 sole Admin leave with no promotion, multi-Admin leave with zero transfer, `409 group_member_not_active` on stale double-leave, `404 conversation_unavailable` for outsider/DM/sidebar-removed, `429` rate limit, and active-vs-leaver WS scoping in `backend/tests/integration/test_groups_governance_and_departures.py` and verify failure (depends on T017; covers `FR-001`, `FR-011`, `FR-012`, `FR-013`, `FR-014`, `FR-015`, `FR-020`, `FR-021`, `FR-022`, `INV-1`, `INV-3`, `INV-4`, `INV-5`, `INV-6`, `INV-8`, `INV-9`, `AC-2.1`–`AC-2.4`, Edge Cases: sole member leaves 1-member group & same-batch tie-breaker)
- [X] T021 [US2] [GREEN] Implement `leave_group` (with `SELECT ... FOR UPDATE` lock, deterministic succession query, interval closure, frozen snapshot, and active-only automatic promotion WS broadcast) in `backend/app/modules/conversations/infrastructure/repository.py`, `backend/app/modules/conversations/application/service.py`, `backend/app/modules/conversations/api/schemas.py`, and `POST /api/v1/conversations/{conversation_id}/leave` in `backend/app/modules/conversations/api/router.py` (depends on T020; covers `FR-001`, `FR-011`, `FR-012`, `FR-013`, `FR-014`, `FR-015`, `FR-020`, `FR-021`, `FR-022`, `INV-1`, `INV-3`, `INV-4`, `INV-5`, `INV-6`, `INV-8`, `INV-9`, `contracts/rest-api.md` §1.3)
- [X] T022 [P] [US2] [RED] Write frontend unit tests for `"Leave group"` placement exclusively in `GroupDetailsDrawer` footer (visible to both Admin and Regular Member, opens `GroupConfirmDialog` Leave confirmation, cancel is no-op, confirm invokes `useLeaveGroup`, closes drawer, clears draft/reply target, and surfaces honest error alert on failure) in `frontend/tests/unit/group-details-drawer.test.tsx` and verify failure (depends on T019; covers `FR-010`, `FR-011`, `FR-022`, `FR-023`, `INV-9`, `contracts/ui-routes.md` §1.2/§2)
- [X] T023 [US2] [GREEN] Add `useLeaveGroup` hook in `frontend/src/features/conversations/api.ts` and wire the footer `"Leave group"` button + `GroupConfirmDialog` confirmation flow into `frontend/src/features/conversations/components/GroupDetailsDrawer.tsx` (depends on T022; covers `FR-010`, `FR-011`, `FR-022`, `FR-023`, `INV-9`, `contracts/ui-routes.md` §1.2/§2)

**Checkpoint**: User Stories 1 (`US-18`) and 2 (`US-20`) are complete and independently verifiable — member removal and voluntary departure with deterministic automatic Admin succession work end-to-end.

---

## Phase 5: User Story 3 - Promote and demote group Admins (Priority: P2)

**GitHub Issue**: [#143](https://github.com/Valentino-Carmona/RealTimeChat/issues/143)

**Goal**: Active `Admin`s can promote active `Regular Member`s to `Admin`, demote other active `Admin`s to `Regular Member`, and step down themselves when `>= 2` active `Admin`s exist—executing directly without a confirmation modal—while strictly preventing the sole remaining `Admin` from demoting themselves and refusing all role changes from `Regular Member`s or former members.

**Independent Test**: Verify `Regular Member` sees no promote/demote controls and direct `PATCH .../role` returns `403 group_admin_required`; verify sole remaining `Admin` triggering `"Step down as Admin"` (or direct API call) is prevented with clear explanation (`409 group_last_admin_cannot_demote`); verify promoting a `Regular Member` succeeds without a modal, emits centered `member_promoted` notice, and grants `Admin` controls live; verify demoting another `Admin` or stepping down when `>= 2` `Admin`s exist emits centered `member_demoted` notice and revokes `Admin` controls live (`V-02`).

### Tests & Implementation for User Story 3

- [X] T024 [US3] [RED] Write backend integration tests for `PATCH /api/v1/conversations/{conversation_id}/members/{member_user_id}/role` covering promote Regular Member -> Admin (coexisting Admins + `member_promoted` notice + live WS), demote other Admin -> Regular Member (`member_demoted` notice + live WS), self-demotion succeeding when `>= 2` active Admins exist (`stepped down as Admin` notice), sole remaining Admin self-demotion rejected with `409 group_last_admin_cannot_demote`, idempotent same-role `200` (`changed=false`, 0 duplicate notices), `403 group_admin_required` for Regular Member, `409 group_member_not_active` for departed target, `404 conversation_unavailable` for outsider/DM/departed caller, `422` invalid role, and `429` rate limit in `backend/tests/integration/test_groups_governance_and_departures.py` and verify failure (depends on T021; covers `FR-001`, `FR-006`, `FR-007`, `FR-008`, `FR-009`, `FR-015`, `FR-020`, `FR-021`, `FR-022`, `INV-1`, `INV-2`, `INV-3`, `INV-8`, `INV-9`, `AC-3.1`–`AC-3.4`)
- [X] T025 [US3] [GREEN] Implement `update_group_member_role` in `backend/app/modules/conversations/infrastructure/repository.py`, `backend/app/modules/conversations/application/service.py`, `backend/app/modules/conversations/api/schemas.py`, and `PATCH /api/v1/conversations/{conversation_id}/members/{member_user_id}/role` in `backend/app/modules/conversations/api/router.py` (depends on T024; covers `FR-001`, `FR-006`, `FR-007`, `FR-008`, `FR-009`, `FR-015`, `FR-020`, `FR-021`, `FR-022`, `INV-1`, `INV-2`, `INV-3`, `INV-8`, `INV-9`, `contracts/rest-api.md` §1.2)
- [X] T026 [P] [US3] [RED] Write frontend unit tests for `GroupMemberActionMenu` promote/demote/self-demote actions (`"Make Admin"` on Regular Member, `"Remove as Admin"` on other Admin, `"Step down as Admin"` on own row executing directly without confirmation modal when `>= 2` Admins and showing inline `role="alert"` explanation when sole Admin, hidden for Regular Member) in `frontend/tests/unit/group-member-action-menu.test.tsx` and verify failure (depends on T023; covers `FR-006`, `FR-007`, `FR-008`, `FR-009`, `FR-022`, `FR-023`, `INV-2`, `INV-3`, `INV-9`, `contracts/ui-routes.md` §1.1)
- [X] T027 [US3] [GREEN] Add `useUpdateGroupMemberRole` hook in `frontend/src/features/conversations/api.ts` and wire `"Make Admin"`, `"Remove as Admin"`, and `"Step down as Admin"` (with sole-Admin inline alert) into `frontend/src/features/conversations/components/GroupMemberActionMenu.tsx` and `frontend/src/features/conversations/components/GroupDetailsDrawer.tsx` (depends on T026; covers `FR-006`, `FR-007`, `FR-008`, `FR-009`, `FR-022`, `FR-023`, `INV-2`, `INV-3`, `INV-9`, `contracts/ui-routes.md` §1.1)

**Checkpoint**: User Stories 1, 2, and 3 (`US-18`, `US-20`, `US-19`) are complete and independently verifiable — all in-group Admin governance and departure actions work live with full server-side invariant protection.

---

## Phase 6: User Story 4 - View a departed group in read-only mode and handle re-addition (Priority: P2)

**GitHub Issue**: [#144](https://github.com/Valentino-Carmona/RealTimeChat/issues/144)

**Goal**: Departed or removed members can read and search their pre-departure history in read-only mode (frozen group name, static non-interactive header without member count, disabled Group Details drawer, preserved pre-departure `unread_count` clearing on view, composer replaced with `"Remove from sidebar"` notice, edit/delete/reply disabled and rejected server-side even within 15 minutes), can remove the departed group from their sidebar with confirmation (discarding prior history permanently), and experience exact re-addition visibility boundaries (keeping pre-departure history while excluding all absence gaps if kept in sidebar; starting completely fresh if removed from sidebar) across single and repeated leave/re-join cycles.

**Independent Test**: Verify departed view shows frozen name across reloads, preserves pre-departure `unread_count` until viewed, disables edit/delete/reply/send/Group Details (`403 message_modification_forbidden` on stale requests), and receives 0 post-departure updates; verify re-addition after keeping in sidebar restores active `Regular Member` access with 0 absence-gap leakage across feed, pagination, quoted previews, and `US-34` search (across 2 leave/re-join cycles); verify confirmed `"Remove from sidebar"` (from both banner and sidebar menu) removes the group across tabs, closes open view cleanly without unavailable notice, returns `404` on direct access, and causes later re-addition to start completely fresh with 0 discarded or gap messages (`V-05`, `V-06`, `V-07`).

### Tests & Implementation for User Story 4

- [X] T028 [US4] [RED] Write backend integration tests for `POST /api/v1/conversations/{conversation_id}/remove-from-sidebar` and re-addition visibility (`POST .../members`) covering: departed read-only `GET .../messages`, `GET .../messages/search`, and `POST .../read` clearing pre-departure unread; `403 message_modification_forbidden` on departed send/edit/delete (within 15 min) & `404` on `GET .../group`; frozen name snapshot surviving post-departure renames & sidebar search (`group_description=None`); `409 group_must_leave_before_removing` for active member; confirmed sidebar removal setting `is_discarded = TRUE` + `group_sidebar_removed` WS to acting user only + `404` afterward + active group messages leaving `is_hidden=True` untouched; re-addition after keeping in sidebar (single & repeated 2-cycle absence gaps excluded from feed, pagination, quoted previews, WS `message_created` quote projection, and `US-34` search; `last_read_seq`/`last_read_at < joined_at` preserved without DB constraint violation; quoting visible pre-departure messages allowed; blocking & 100-cap respected); re-addition after sidebar removal starting fresh (`opened_at = NULL`, `last_read_seq = NULL`) with 0 discarded or gap messages; and `429` rate limit in `backend/tests/integration/test_groups_governance_and_departures.py` and verify failure (depends on T025; covers `FR-001`, `FR-016`, `FR-017`, `FR-018`, `FR-019`, `FR-021`, `FR-022`, `INV-1`, `INV-6`, `INV-7`, `INV-9`, `AC-4.1`–`AC-4.3`, Edge Cases: multiple departure/re-addition cycles, stale open view, quoted replies referencing gaps, re-addition blocking/capacity)
- [X] T029 [US4] [GREEN] Implement `remove_departed_group_from_sidebar` and updated re-addition interval/read-state handling (`opened_at = NULL`, preserving `last_read_seq`/`last_read_at` when kept in sidebar) in `add_group_members` across `backend/app/modules/conversations/infrastructure/repository.py`, `backend/app/modules/conversations/application/service.py`, `backend/app/modules/conversations/api/schemas.py`, and `POST /api/v1/conversations/{conversation_id}/remove-from-sidebar` in `backend/app/modules/conversations/api/router.py` (depends on T028; covers `FR-001`, `FR-016`, `FR-017`, `FR-018`, `FR-019`, `FR-021`, `FR-022`, `INV-1`, `INV-6`, `INV-7`, `INV-9`, `data-model.md` §3.5–§3.6, `contracts/rest-api.md` §1.4/§2)
- [X] T030 [P] [US4] [RED] Write frontend unit tests for `DepartedGroupComposerNotice` (`"You are no longer a member of this group."`, `>= 44x44px` `"Remove from sidebar"` button, pending state) in `frontend/tests/unit/departed-group-composer-notice.test.tsx` and departed-group shell behavior (static non-interactive header title without member count, auto-closed `GroupDetailsDrawer`, hidden message action menus, sidebar row `"Remove from sidebar"` strictly on departed groups, confirmation dialog with discard-history warning, clean close navigation without `"That conversation is not available."`) in `frontend/tests/unit/app-shell-departed-group.test.tsx` and verify failure (depends on T027; covers `FR-016`, `FR-017`, `FR-022`, `FR-023`, `INV-6`, `INV-9`, `contracts/ui-routes.md` §2–§4)
- [X] T031 [US4] [GREEN] Add `useRemoveDepartedGroupFromSidebar` hook in `frontend/src/features/conversations/api.ts`, create `frontend/src/features/conversations/components/DepartedGroupComposerNotice.tsx`, update `frontend/src/features/shell/components/ConversationPanel.tsx` (static non-interactive frozen title without member count when departed), update `frontend/src/features/shell/components/ShellSidebar.tsx` (departed-only `"Remove from sidebar"` row menu), and wire departed read-only mode, auto-close drawer, discard draft/quote, `GroupConfirmDialog` sidebar-removal flow, clean `/` navigation, and `Escape` overlay guard in `frontend/src/features/shell/AppShell.tsx` (depends on T030; covers `FR-016`, `FR-017`, `FR-022`, `FR-023`, `INV-6`, `INV-9`, `contracts/ui-routes.md` §2–§4)

**Checkpoint**: All four User Stories (`US-18`, `US-20`, `US-19`, `US-21`) are complete and independently verifiable.

---

## Phase 7: Polish & Cross-Cutting Concerns

**GitHub Issue**: [#145](https://github.com/Valentino-Carmona/RealTimeChat/issues/145)

**Purpose**: Concurrency race hardening, end-to-end Playwright verification (`V-01`–`V-09`), WCAG 2.2 AA / `320px` responsive & strict text-only verification, and full CI parity validation against `quickstart.md`.

- [X] T032 [P] [RED] Write backend concurrency integration tests (two Admins simultaneously removing/demoting each other; Admin removing/demoting member who simultaneously leaves) verifying `|ActiveMembers(G)| >= 1 => |ActiveAdmins(G)| >= 1`, clean `409 group_member_not_active` on stale race loser, and 0 duplicate system notices in `backend/tests/integration/test_groups_governance_and_departures.py` (depends on T029; covers `FR-015`, `INV-3`, `INV-4`, `SC-002`, `quickstart.md` `V-08`, Edge Case: concurrent governance actions)
- [X] T033 [GREEN] Verify and harden row-lock transaction serialization and error handling in `backend/app/modules/conversations/infrastructure/repository.py` and `backend/app/modules/conversations/application/service.py` so T032 passes deterministically under real PostgreSQL concurrency (depends on T032; covers `FR-015`, `INV-3`, `INV-4`, `SC-002`)
- [X] T034 [RED] Write Playwright E2E test suite covering `V-01`–`V-09` (Admin remove Regular Member & Admin, 1-member open group, promote/demote & sole-Admin guard, voluntary leave & deterministic automatic Admin succession, departed read-only frozen name + preserved unread + 0 post-departure updates, re-addition kept-in-sidebar zero gap leakage + removed-from-sidebar fresh start, multi-tab convergence, `320px` zero horizontal overflow, `44x44px` targets, focus trap & `Escape` overlay isolation, 100% English copy, 0 prohibited controls) in `frontend/tests/e2e/groups-governance-and-departures.spec.ts` (depends on T031, T033; covers `SC-001`–`SC-006`, `quickstart.md` `V-01`–`V-09`)
- [X] T035 [GREEN] Fix any cross-layer E2E, multi-tab convergence, or WCAG 2.2 AA / `320px` layout discrepancies exposed by T034 across `frontend/src/features/conversations/`, `frontend/src/features/realtime/`, and `frontend/src/features/shell/` until `frontend/tests/e2e/groups-governance-and-departures.spec.ts` passes cleanly (depends on T034; covers `FR-021`, `FR-023`, `SC-001`–`SC-006`, `quickstart.md` `V-01`–`V-09`)
- [X] T036 Run full `quickstart.md` validation and CI parity gates: Alembic round-trip (`upgrade -> downgrade 0011 -> upgrade head`), `ruff check .`, `ruff format --check .`, `mypy --strict app tests`, `pytest --cov=app`, `npm run lint`, `npm run typecheck`, `npm run test:coverage`, `npm run build`, and full Playwright E2E suite verifying zero regressions across `001`–`009` (depends on T035; covers `SC-001`–`SC-006`, Constitution Principle VIII, `quickstart.md` §1–§3)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup — `T001`)**: No dependencies; starts immediately.
- **Phase 2 (Foundational — `T002`–`T015`)**: Depends on `T001`; BLOCKS all User Story phases.
- **Phase 3 (`US1` / `US-18` — `T016`–`T019`)**: Depends on Phase 2 completion. Establishes `GroupMemberActionMenu` and removal flow.
- **Phase 4 (`US2` / `US-20` — `T020`–`T023`)**: Depends on Phase 2 (and `T017`/`T019` for shared repository/drawer files).
- **Phase 5 (`US3` / `US-19` — `T024`–`T027`)**: Depends on Phase 2 (and `T021`/`T023` for shared repository/drawer/menu files).
- **Phase 6 (`US4` / `US-21` — `T028`–`T031`)**: Depends on Phase 2 (and `T025`/`T027` for shared repository/app-shell integration).
- **Phase 7 (Polish & Cross-Cutting — `T032`–`T036`)**: Depends on Phase 6 completion.

### Within Each Phase / User Story

- Strict TDD: every `[RED]` task runs and fails before its paired `[GREEN]` task begins.
- Backend integration `[RED] -> [GREEN]` completes before frontend integration wiring that calls the new endpoint, while frontend component unit `[RED]` tasks marked `[P]` can be authored in parallel once foundational TypeScript contracts (`T015`) are green.

---

## Parallel Opportunities

- **Foundational (`Phase 2`)**:
  - After `T001`: `T002` (migration test), `T004` (rate-limit unit test), and `T012` (`GroupConfirmDialog` unit test) operate on distinct files and can run in parallel.
  - After `T003` + `T007`: `T010` (backend WS event unit tests) and `T014` (frontend WS event handler unit tests, after `T013`) can run in parallel.
- **Within User Stories**:
  - `T018` (`US1` frontend menu unit tests), `T022` (`US2` frontend leave unit tests), `T026` (`US3` frontend role unit tests), and `T030` (`US4` frontend departed-view unit tests) operate on distinct frontend test files and can be authored in parallel with their story's backend `[GREEN]` task.
- **Polish (`Phase 7`)**:
  - `T032` (backend concurrency tests) can start as soon as `T029` is green while frontend `T030`–`T031` finish.

---

## Implementation Strategy

### MVP First (User Story 1 — `US-18`)

1. Complete Phase 1 (`T001`) + Phase 2 (`T002`–`T015`).
2. Complete Phase 3 (`US1` — `T016`–`T019`).
3. **STOP and VALIDATE**: Verify Admin-only member removal, 1-member open group continuity, and immediate read-only cutoff independently (`V-01`).

### Incremental Delivery

1. Phase 1 + Phase 2 -> Foundation green (migration `0012`, multi-interval visibility, departed projections, `v: 1` WS events, `GroupConfirmDialog`).
2. Phase 3 (`US1` / `US-18`) -> Member removal live (MVP).
3. Phase 4 (`US2` / `US-20`) -> Voluntary departure + deterministic automatic Admin succession live.
4. Phase 5 (`US3` / `US-19`) -> Admin promotion, demotion, and sole-Admin self-demotion guard live.
5. Phase 6 (`US4` / `US-21`) -> Departed read-only view, sidebar removal, and exact re-addition visibility boundaries live.
6. Phase 7 (`T032`–`T036`) -> Concurrency hardening, full Playwright E2E (`V-01`–`V-09`), WCAG 2.2 AA verification, and CI parity green.


---

## Phase 8: Convergence

**GitHub Issue**: [#153](https://github.com/Valentino-Carmona/RealTimeChat/issues/153)

- [ ] T037 Populate `membership_status` on `ConversationSnapshotPayload` in `MessagingService.send_message` (`backend/app/modules/messaging/application/service.py`) and `ConversationsService.create_group` (`backend/app/modules/conversations/application/service.py`) so `message_created` and `group_created` WebSocket snapshots emit `"active"` for active groups instead of `null`, with unit/integration test coverage per `contracts/websocket-protocol.md` §1 (`partial`)
