# Tasks: Blocking and Privacy

**Input**: Design documents from `/specs/006-blocking-and-privacy/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/rest-api.md`, `contracts/websocket-protocol.md`, `contracts/blocking-domain-port.md`, `contracts/ui-routes.md`, `quickstart.md`

**Tests**: Strict TDD is mandatory across all foundational and user-story units. Every verifiable unit is authored as a `[RED]` task (confirmed failing before implementation) paired with an immediately dependent `[GREEN]` task (minimal code turning the suite green without regressing existing `001`–`005` tests).

**Organization**: Tasks are grouped by exact `## Phase N: ...` headings (`Phase 1` Setup, `Phase 2` Foundational, `Phase 3`–`Phase 5` User Stories ordered `P1 -> P2 -> P3`, and `Phase 6` Polish & Cross-Cutting Concerns). Zero new dependencies and zero external services are introduced.

## Format: `[ID] [P?] [Story?] [RED|GREEN?] Description with exact file path`

- **[P]**: Can run in parallel (distinct files, no pending dependencies; never on a `[GREEN]` task relative to its own `[RED]` task)
- **[Story]**: User story label (`[US1]`=`US-06`, `[US2]`=`US-09`, `[US3]`=`US-08`) used strictly inside Phases 3–5
- **[RED]** / **[GREEN]**: Strict test-first pair markers

## Path Conventions

- Backend modular monolith: `backend/app/`, `backend/alembic/`, `backend/tests/`
- Frontend SPA: `frontend/src/`, `frontend/tests/`

---

## Phase 1: Setup (Shared Rate-Limit Rules, Config & Type Definitions)
**GitHub Issue**: [#79](https://github.com/Valentino-Carmona/RealTimeChat/issues/79)

**Purpose**: Add shared rate-limit constants, `Cache-Control: no-store` prefix, test-table cleanup, and frontend TypeScript contract types required before foundational TDD units begin.

- [X] T001 Add `USER_BLOCK_USER_RULE` (`20/60s`) and `USER_UNBLOCK_USER_RULE` (`20/60s`) in `backend/app/core/rate_limit.py`, and add `"/api/v1/blocks"` to `_NO_STORE_PREFIXES` in `backend/app/main.py` (covers FR-001, FR-024, INV-1, INV-10, R-04)
- [X] T002 [P] Create `frontend/src/features/blocking/types.ts` (`BlockedUserEntry`, `BlockedUsersListResponse`, `BlockUserResponse`, `UnblockUserResponse`), extend `frontend/src/features/realtime/types.ts` (`UserBlockedEvent`, `UserUnblockedEvent`, additive `is_blocked_by_me`), add optional `is_blocked_by_me?: boolean` in `frontend/src/features/conversations/types.ts`, add optional `partnerId?: string` and `isBlockedByMe?: boolean` in `frontend/src/features/shell/conversation-data.tsx`, and map `partnerId: dto.partner.id` and `isBlockedByMe: dto.is_blocked_by_me ?? false` in `toConversationSummary` inside `frontend/src/features/conversations/api.ts` (covers FR-004, FR-006, FR-013, FR-018, FR-022, INV-3, INV-8, INV-9, R-05)

---

## Phase 2: Foundational (Blocking Prerequisites)
**GitHub Issue**: [#80](https://github.com/Valentino-Carmona/RealTimeChat/issues/80)

**Purpose**: Database migration `0008_blocking_and_privacy`, `blocking` domain entities/errors/port, `v: 1` personal block-state events, and the shared zero-dependency WCAG 2.2 AA `PartnerProfilePopover`.

**⚠️ CRITICAL**: No user story phase begins until this phase is complete.

### Database Migration `0008_blocking_and_privacy` & ORM Models

- [X] T003 [RED] Write failing PostgreSQL integration test verifying Alembic migration `0008_blocking_and_privacy` (`down_revision = "0007_dm_hide_and_clear"`, `user_blocks` composite PK `(blocker_user_id, blocked_user_id)`, `ck_user_blocks_no_self_block`, `idx_user_blocks_blocker_created`, `idx_user_blocks_blocked_user_id`, `messages.visible_only_to_user_id` + `ck_messages_visible_only_to_sender`, `conversation_members.last_isolated_message_at` + `ck_conversation_members_isolated_after_join`, and reversible downgrade/upgrade round-trip to `0007_dm_hide_and_clear`) in `backend/tests/integration/test_migration_0008.py` (depends on T001; covers FR-002, FR-007, FR-012, FR-021, INV-1, INV-3, INV-4, INV-6, INV-9, R-02, R-03)
- [X] T004 [GREEN] Create Alembic migration `backend/alembic/versions/0008_blocking_and_privacy.py` (`down_revision = "0007_dm_hide_and_clear"`), create `UserBlockModel` in `backend/app/modules/blocking/infrastructure/models.py` and import it in `backend/alembic/env.py`, add `visible_only_to_user_id` + check to `MessageModel` in `backend/app/modules/messaging/infrastructure/models.py`, add `last_isolated_message_at` + check to `ConversationMemberModel` in `backend/app/modules/conversations/infrastructure/models.py`, and add `user_blocks` to `TRUNCATE` in `backend/tests/conftest.py` to pass T003 (depends on T003; covers FR-002, FR-007, FR-012, FR-021, INV-1, INV-3, INV-4, INV-6, INV-9, R-02, R-03)

### Backend Domain Entities, Errors, Cross-Sprint Port & `v: 1` Events

- [X] T005 [P] [RED] Write failing unit tests for `blocking` domain entities (`BlockedUserEntry`, `BlockActionResult`, `UnblockActionResult`, `BlockPairState.is_blocked_between`), domain errors (`SelfBlockNotAllowedError` 400, `UserUnavailableError` 404, `ConversationBlockedError` 403), `v: 1` WS event serialization (`user_blocked`, `user_unblocked`, additive `ConversationSnapshotPayload.is_blocked_by_me`), and `USER_BLOCK_USER_RULE` / `USER_UNBLOCK_USER_RULE` thresholds in `backend/tests/unit/test_blocking_domain.py` (depends on T001; covers FR-002, FR-006, FR-011, FR-022, FR-024, INV-1, INV-7, INV-9, INV-10, R-01, R-04, R-05)
- [X] T006 [GREEN] Create `backend/app/modules/blocking/domain/entities.py`, `backend/app/modules/blocking/domain/errors.py`, and `backend/app/modules/blocking/domain/ports.py` (`BlockingQueryPort`), extend `backend/app/modules/realtime/domain/events.py` (`user_blocked`, `user_unblocked`, additive `is_blocked_by_me`), and add `is_blocked_by_me: bool = False` in `backend/app/modules/conversations/domain/entities.py` and `SendMessageOutcome` in `backend/app/modules/messaging/domain/entities.py` to pass T005 (depends on T005; covers FR-002, FR-006, FR-011, FR-022, FR-024, INV-1, INV-7, INV-9, R-01, R-04, R-05)

### Frontend Shared Lightweight Partner Profile Popover

- [X] T007 [P] [RED] Write failing unit tests for `PartnerProfilePopover` (`role="dialog"`, displays live `display_name` with `whitespace-pre` and immutable original-casing `@username`, `min-h-11` Close and `"Block"`/`"Unblock"` buttons, outside-click and `Escape` dismissal with `preventDefault`/`stopPropagation` and focus restoration, zero prohibited controls) in `frontend/tests/unit/partner-profile-popover.test.tsx` (depends on T002; covers FR-004, FR-013, FR-020, FR-025, INV-6, INV-8, INV-10, R-06)
- [X] T008 [GREEN] Implement zero-dependency WCAG 2.2 AA `PartnerProfilePopover` in `frontend/src/features/blocking/components/PartnerProfilePopover.tsx` to pass T007 (depends on T007; covers FR-004, FR-013, FR-020, FR-025, INV-6, INV-8, INV-10, R-06)

**Checkpoint**: Foundational schema (`0008`), `blocking` domain/port/WS events, rate limits, and shared accessible `PartnerProfilePopover` are green. User story phases can now execute.

---

## Phase 3: User Story 1 - Block another user discreetly (Priority: P1) 🎯 MVP
**GitHub Issue**: [#81](https://github.com/Valentino-Carmona/RealTimeChat/issues/81)

**Goal**: Deliver discreet WhatsApp-style blocking from both DM header partner profile popover and DM header menu with mandatory confirmation modal, complete composer replacement with direct Unblock notice, unchanged sidebar row and preserved pre-block unread/history state, server-persisted isolated blocked-period sends (zero leakage to blocker), `005` Hide/Clear interoperability, mutual-blocking symmetry, acting-user-only multi-tab convergence, and authoritative `BlockingQueryPort` for downstream `007`/`008`/`010` closures. *(Source: `US-06`, 5 SP)*

**Independent Test**: Sign in as user A and user B with pre-block messages (including an unread message for A). Open B's partner profile popover from the DM header identity trigger and verify `"View profile"` + `"Block"` in the DM header menu. Type an unsent draft in A's composer, open the Block confirmation modal, and cancel (via Cancel, backdrop, and `Escape`) verifying 0 server mutation, composer unchanged, and draft intact. Confirm Block verifying: (1) B receives 0 notifications, 0 errors, and 0 WS events; (2) A's draft is discarded, composer is completely replaced by `BlockedComposerNotice` with `Unblock` button (no `<textarea>` or `Send` button), A's sidebar row stays visually unchanged (no `"Blocked"` badge) with pre-block unread untouched, and direct `POST .../messages` by A returns `403 conversation_blocked`; (3) B sending a DM sees 0 errors and sees the message isolated in B's feed/sidebar while A's feed, older pagination, sidebar preview, timestamp, unread count, hidden status, and WS stream receive 0 updates; (4) pre-block history remains visible to both; and (5) A's second tab converges live without reload.

### Backend: Block Endpoint, `BlockingQueryPort` & Isolated Blocked-DM Sends

- [X] T009 [US1] [RED] Write failing PostgreSQL integration tests for `PUT /api/v1/blocks/{user_id}`, `BlockingQueryPort`, and viewer-only `is_blocked_by_me` (persists directional `user_blocks` row idempotently with 0 duplicates, rejects self-block `400 self_block_not_allowed`, rejects malformed/non-existent target `404 user_unavailable`, rejects unauth/revoked `401`, enforces `20/60s` `429` rate limit, preserves pre-block history/unread/`is_hidden` untouched, publishes `user_blocked` strictly to acting user with `0` events to blocked user, verifies `BlockingQueryPort` `is_blocked`/`is_blocked_between`/`get_block_state_between`/`get_blocked_partner_ids` for `007`/`008`/`010`, and verifies `GET /api/v1/conversations`, `GET /api/v1/conversations/{id}`, `POST /api/v1/conversations/dm`, and `GET /api/v1/search` expose strictly viewer-only `is_blocked_by_me` and never `is_blocked_by_partner`) in `backend/tests/integration/test_blocking_and_privacy.py` (depends on T004, T006; covers FR-001, FR-002, FR-003, FR-006, FR-008, FR-011, FR-012, FR-021, FR-022, FR-024, INV-1, INV-2, INV-5, INV-6, INV-7, INV-9, SC-001, SC-003, SC-006, SC-007, Edge Cases: idempotency, self-block, unauthorized/non-existent, unread pre-block preservation)
- [X] T010 [US1] [GREEN] Implement `BlockingRepository` (`block_user`, `is_blocked`, `is_blocked_between`, `get_block_state_between`, `get_blocked_partner_ids`) in `backend/app/modules/blocking/infrastructure/repository.py`, `BlockingService` (implementing `BlockingQueryPort`, `USER_BLOCK_USER_RULE`, and acting-user-only `user_blocked` WS publish) in `backend/app/modules/blocking/application/service.py`, `BlockedUserEntryResponse` and `BlockUserResponse` in `backend/app/modules/blocking/api/schemas.py`, `PUT /api/v1/blocks/{user_id}` in `backend/app/modules/blocking/api/router.py` (mounted in `backend/app/main.py`), and additive viewer-only `is_blocked_by_me` in `backend/app/modules/conversations/infrastructure/repository.py`, `backend/app/modules/conversations/application/service.py` (passing `is_blocked_by_me=summary.is_blocked_by_me` in `dm_unhidden` `ConversationSnapshotPayload`), and `backend/app/modules/conversations/api/schemas.py` to pass T009 (depends on T009; covers FR-001, FR-002, FR-003, FR-006, FR-008, FR-011, FR-012, FR-021, FR-022, FR-024, INV-1, INV-2, INV-5, INV-6, INV-7, INV-9, R-01, R-02, R-04, R-05)
- [X] T011 [US1] [RED] Write failing PostgreSQL integration tests for blocked-DM send isolation, mutual blocking, and `005` Hide/Clear interoperability (blocker `POST .../messages` rejected `403 conversation_blocked`; blocked user `POST .../messages` succeeds with normal `201 Created` and `visible_only_to_user_id = sender.id`, updates strictly sender's `cm.last_isolated_message_at` and sender's sidebar/feed/WS while leaving `conversations.last_message_at`, blocker's feed, older-history `before` pagination, sidebar preview, activity timestamp, unread count, `mark_conversation_read` `max_seq`, `clear_conversation` `max_seq`, and `cm_blocker.is_hidden` 100% untouched and emitting `0` WS events to blocker; mutual block rejects sends from both sides; clearing a blocked DM clears blocker's pre-block history while keeping block active; reopening a hidden blocked DM returns `is_blocked_by_me: true`) in `backend/tests/integration/test_blocking_and_privacy.py` (depends on T010; covers FR-003, FR-006, FR-007, FR-008, FR-009, FR-010, FR-021, INV-2, INV-3, INV-4, INV-5, SC-001, SC-002, SC-003, SC-007, Edge Cases: multiple blocked-period sends, `005` Hide/Clear interop, mutual blocking, concurrent block vs send)
- [X] T012 [US1] [GREEN] Update `MessagingRepository.create_message_and_touch_conversation` (returning `SendMessageOutcome` after lock-safe `get_block_state_between` check raising `ConversationBlockedError` when `viewer_blocks_partner` or persisting `visible_only_to_user_id = sender_id` + `cm_sender.last_isolated_message_at` without touching `conversations.last_message_at` or `cm_partner`) and `list_messages_page` (unified visibility predicate) in `backend/app/modules/messaging/infrastructure/repository.py`, update `MessagingService.send_message` (returning `MessageRecord`) in `backend/app/modules/messaging/application/service.py` to pass `is_blocked_by_me` in `ConversationSnapshotPayload` and publish isolated `message_created` strictly to `sender_id`, and update `ConversationsRepository` (`list_visible_dms` including viewer-scoped `cursor_clause`/`ORDER BY`, `get_conversation_for_member`, `get_participant_summaries_for_message` selecting `cm.last_isolated_message_at` + `is_blocked_by_me`, `mark_conversation_read`, `clear_conversation`, and `search_combined` including `OR cm.last_isolated_message_at IS NOT NULL` in `users_stmt` `NOT EXISTS`) in `backend/app/modules/conversations/infrastructure/repository.py` to pass T011 (depends on T011; covers FR-003, FR-006, FR-007, FR-008, FR-009, FR-010, FR-021, INV-2, INV-3, INV-4, INV-5, R-03, R-07)

### Frontend: Block Confirmation Modal, Blocked Notice, `user_blocked` Sync & DM Header Entry Points

- [X] T013 [P] [US1] [RED] Write failing unit tests for `BlockUserDialog` (portal `role="alertdialog"`, `aria-modal="true"`, concise discretion English copy, `Tab`/`Shift+Tab` focus trap, `Cancel`/backdrop/`Escape` 100% no-op preserving draft and restoring focus, pending `"Blocking..."` disabled state, `min-h-11` buttons) and `BlockedComposerNotice` (`role="region"`, clear blocked notice with `Unblock` button `min-h-11`, zero `<textarea>` or `Send` button) in `frontend/tests/unit/block-user-dialog.test.tsx` and `frontend/tests/unit/blocked-composer-notice.test.tsx` (depends on T002; covers FR-005, FR-006, FR-025, INV-3, INV-8, INV-10, SC-004, SC-008, R-06)
- [X] T014 [US1] [GREEN] Implement zero-dependency WCAG 2.2 AA `BlockUserDialog` in `frontend/src/features/blocking/components/BlockUserDialog.tsx` and `BlockedComposerNotice` in `frontend/src/features/blocking/components/BlockedComposerNotice.tsx` to pass T013 (depends on T013; covers FR-005, FR-006, FR-025, INV-3, INV-8, INV-10, R-06)
- [X] T015 [P] [US1] [RED] Write failing unit tests for `user_blocked` real-time handler and `useBlockUser` cache updates (prepends `blocked_user` to `["blocks"]` deduplicated, sets `is_blocked_by_me: true` on matching cached conversations while leaving preview, timestamp, unread count, and `is_hidden` untouched, and discards unsent in-memory composer draft via `useDraftStore`) in `frontend/tests/unit/realtime-blocking-events.test.ts` (depends on T002; covers FR-006, FR-022, INV-3, INV-5, INV-8, INV-9, SC-004, SC-006, R-05)
- [X] T016 [US1] [GREEN] Implement `useBlockUser`, `BLOCKS_QUERY_KEY`, and `applyUserBlockedToCache` in `frontend/src/features/blocking/api.ts`, add `user_blocked` parsing/handling (with draft discard) and preserve `is_blocked_by_me: conv.is_blocked_by_me ?? false` in `toCachedSummary` inside `frontend/src/features/realtime/event-handlers.ts`, and invalidate `BLOCKS_QUERY_KEY` on WS reconnect in `frontend/src/features/realtime/use-realtime-sync.ts` to pass T015 (depends on T015; covers FR-006, FR-022, INV-3, INV-5, INV-8, INV-9, R-05)
- [X] T017 [US1] [RED] Write failing UI integration tests in `frontend/tests/unit/app-shell-blocking.test.tsx` verifying DM header partner identity button inside `<h1 ref={titleHeadingRef} tabIndex={-1}>` (preserving `002` mobile focus), `"View profile"` and `"Block"` in DM header menu (`aria-label="Conversation options"`), `BlockUserDialog` cancel/`Escape`/backdrop no-op preserving composer and draft, confirm discarding draft and completely replacing `<MessageComposer />` with `BlockedComposerNotice` (zero `<textarea>`/`Send`), sidebar row staying visually unchanged (no `"Blocked"` badge, unread preserved), `Escape` closing only active popover/dialog without deselecting DM, and on offline/network/`429` block failure closing `BlockUserDialog` and displaying honest English `role="alert"` via `005`'s cross-viewport `actionErrorNotice` slot without mutating local state or draft (depends on T008, T014, T016; covers FR-004, FR-005, FR-006, FR-023, FR-024, FR-025, INV-3, INV-5, INV-8, INV-10, SC-004, SC-008, R-06)
- [X] T018 [US1] [GREEN] Add accessible partner identity trigger inside `<h1>` in `frontend/src/features/shell/components/ConversationPanel.tsx`, and wire `PartnerProfilePopover` (`isProfilePopoverOpen` derived from `activeConversation`), `"View profile"` + `"Block"` DM header menu items, `BlockUserDialog` (closing on failure and surfacing honest errors through `005`'s `actionErrorNotice` slot), `BlockedComposerNotice` composer replacement, draft discard, and `Escape` overlay isolation in `frontend/src/features/shell/AppShell.tsx` to pass T017 (depends on T010, T012, T017; covers FR-004, FR-005, FR-006, FR-023, FR-024, FR-025, INV-3, INV-5, INV-8, INV-10, R-06)

**Checkpoint**: User Story 1 (`US-06`, MVP) is independently complete and verifiable — discreet WhatsApp-style blocking, isolated blocked-period sends, `005` Hide/Clear interop, `BlockingQueryPort`, and acting-user-only multi-tab convergence all pass end-to-end.

---

## Phase 4: User Story 2 - Unblock a previously blocked user (Priority: P2)
**GitHub Issue**: [#82](https://github.com/Valentino-Carmona/RealTimeChat/issues/82)

**Goal**: Deliver direct unblocking (no extra confirmation modal) from the blocked DM notice, DM header menu, and partner profile popover, restoring normal messaging and cross-sprint eligibility without notifying the partner, with zero retroactive delivery of blocked-period attempts while preserving pre-block history and sender's own feed. *(Source: `US-09`, 3 SP)*

**Independent Test**: With user A having blocked user B and user B having attempted two DMs during the block, unblock B directly as A (testing from `BlockedComposerNotice`, DM header menu `"Unblock"`, and `PartnerProfilePopover`) with zero confirmation modal. Verify: (1) B is immediately removed from A's block state and receives 0 notifications/WS events; (2) A's composer is restored and both can exchange new DMs normally (or stay discreetly isolated if B independently still blocks A); (3) neither blocked-period attempt ever appears in A's feed/pagination/sidebar while both remain permanently visible in B's feed; and (4) pre-block history remains intact for both.

### Backend: Unblock Endpoint, Zero Retroactive Delivery & Asymmetric Mutual Unblock

- [X] T019 [US2] [RED] Write failing PostgreSQL integration tests for `DELETE /api/v1/blocks/{user_id}` and unblock invariants (removes directional block row, idempotent `200 OK` with `0` WS events when not currently blocked, rejects malformed UUID `404 user_unavailable` and unauth `401`, enforces `20/60s` `429` rate limit, publishes `user_unblocked` strictly to acting user with `0` events to unblocked user, restores bidirectional messaging and `BlockingQueryPort.is_blocked_between == False`, never retroactively delivers blocked-period isolated messages to blocker while keeping them permanently visible to sender, preserves pre-block history for both, and handles asymmetric unblock under mutual blocking without leaking partner's active block) in `backend/tests/integration/test_blocking_and_privacy.py` (depends on T012; covers FR-001, FR-003, FR-010, FR-011, FR-014, FR-015, FR-016, FR-017, FR-021, FR-022, FR-024, INV-1, INV-2, INV-3, INV-4, INV-5, INV-6, INV-7, INV-9, SC-001, SC-002, SC-003, SC-006, SC-007, Edge Cases: asymmetric unblock, multiple blocked-period sends followed by unblock, idempotent repeat unblock)
- [X] T020 [US2] [GREEN] Implement `unblock_user` in `backend/app/modules/blocking/infrastructure/repository.py`, `unblock_user` (with `USER_UNBLOCK_USER_RULE` and acting-user-only `user_unblocked` WS publish when `changed == True`) in `backend/app/modules/blocking/application/service.py`, `UnblockUserResponse` in `backend/app/modules/blocking/api/schemas.py`, and `DELETE /api/v1/blocks/{user_id}` in `backend/app/modules/blocking/api/router.py` to pass T019 (depends on T019; covers FR-001, FR-003, FR-010, FR-011, FR-014, FR-015, FR-016, FR-017, FR-021, FR-022, FR-024, INV-1–INV-7, INV-9, R-04, R-05)

### Frontend: `user_unblocked` Sync & Direct Unblock Wiring in DM Surfaces

- [X] T021 [P] [US2] [RED] Write failing unit tests for `user_unblocked` real-time handler and `useUnblockUser` cache updates (removes `unblocked_user_id` from `["blocks"]`, sets `is_blocked_by_me: false` on matching cached conversations leaving all other fields untouched) in `frontend/tests/unit/realtime-blocking-events.test.ts` (depends on T016; covers FR-014, FR-022, INV-5, INV-9, SC-004, SC-006, R-05)
- [X] T022 [US2] [GREEN] Implement `useUnblockUser` and `applyUserUnblockedToCache` in `frontend/src/features/blocking/api.ts`, and add `user_unblocked` parsing and handling in `frontend/src/features/realtime/event-handlers.ts` to pass T021 (depends on T021; covers FR-014, FR-022, INV-5, INV-9, R-05)
- [X] T023 [US2] [RED] Write failing UI integration tests in `frontend/tests/unit/app-shell-blocking.test.tsx` verifying direct Unblock with zero confirmation modal from (a) `BlockedComposerNotice` `Unblock` button, (b) DM header menu `"Unblock"`, and (c) `PartnerProfilePopover` `Unblock`, immediately restoring `<MessageComposer />`, converging via `user_unblocked` WS event, and showing honest English `role="alert"` on offline/network/`429` unblock failure without removing the blocked notice (depends on T018, T022; covers FR-013, FR-014, FR-022, FR-023, FR-024, FR-025, INV-8, INV-9, INV-10, SC-004, SC-008, R-06)
- [X] T024 [US2] [GREEN] Wire direct `useUnblockUser` action (no confirmation modal) into `BlockedComposerNotice`, DM header `"Unblock"` menu item, and `PartnerProfilePopover` inside `frontend/src/features/shell/AppShell.tsx` to pass T023 (depends on T020, T023; covers FR-013, FR-014, FR-022, FR-023, FR-024, FR-025, INV-8, INV-9, INV-10, R-06)

**Checkpoint**: User Stories 1 (`US-06`) and 2 (`US-09`) are independently complete and verifiable — full discreet block/unblock lifecycle with zero retroactive delivery and multi-tab convergence.

---

## Phase 5: User Story 3 - View and manage the blocked users list (Priority: P3)
**GitHub Issue**: [#83](https://github.com/Valentino-Carmona/RealTimeChat/issues/83)

**Goal**: Deliver the dedicated Blocked users section inside Account Settings listing all currently blocked contacts with live authoritative `display_name` (reflecting `US-04` updates), unchanged immutable `@username`, direct Unblock action, and a clear empty state when zero users are blocked. *(Source: `US-08`, 2 SP)*

**Independent Test**: Open `/settings` with 0 blocked users and verify the friendly English empty state (`No blocked users`). Block two users (`"Sam"` and user C), reopen `/settings`, and verify both appear with live `display_name`, immutable `@username`, and direct `Unblock` action. Have `"Sam"` update their display name to `"Samantha"` (`US-04`), verify `/settings` reflects `"Samantha"` alongside unchanged `@username`, then unblock directly from the list and verify immediate removal and empty-state restoration when the last user is unblocked.

### Backend: Blocked Users List Endpoint with Live Display-Name Join

- [X] T025 [US3] [RED] Write failing PostgreSQL integration tests for `GET /api/v1/blocks` (returns `{ "items": [] }` when 0 users blocked, returns blocked users ordered deterministically by `blocked_at DESC, id ASC`, resolves live updated `display_name` after `PATCH /api/v1/users/me` (`US-04`, including consecutive internal spaces) alongside unchanged original-casing `@username`, enforces strict per-user ownership and `401` on unauth/revoked sessions) in `backend/tests/integration/test_blocking_and_privacy.py` (depends on T020; covers FR-001, FR-018, FR-019, FR-020, FR-021, INV-1, INV-6, SC-005, SC-007, Edge Cases: live display-name update, empty blocked list, unauthorized access)
- [X] T026 [US3] [GREEN] Implement `list_blocked_users` (`JOIN users`, `ORDER BY ub.created_at DESC, ub.blocked_user_id ASC`) in `backend/app/modules/blocking/infrastructure/repository.py`, `list_blocked_users` in `backend/app/modules/blocking/application/service.py`, `BlockedUsersListResponse` in `backend/app/modules/blocking/api/schemas.py`, and `GET /api/v1/blocks` in `backend/app/modules/blocking/api/router.py` to pass T025 (depends on T025; covers FR-001, FR-018, FR-019, FR-020, FR-021, INV-1, INV-6, R-02, R-04)

### Frontend: Account Settings -> Blocked Users Section

- [X] T027 [P] [US3] [RED] Write failing unit tests for `BlockedUsersSection` (`<h2>Blocked users</h2>`, loading status, calm English empty state `No blocked users` / `You have not blocked anyone.`, populated list rendering live `display_name` with `whitespace-pre truncate` and immutable original-casing `@username`, direct `Unblock` button `min-h-11` with zero confirmation modal removing user and returning to empty state when last user is unblocked, honest `role="alert"` on fetch or unblock failure, and `SettingsPage` preserving existing `<h1>Account settings</h1>` and `001` profile form untouched) in `frontend/tests/unit/blocked-users-section.test.tsx` (depends on T022; covers FR-013, FR-018, FR-019, FR-020, FR-023, FR-024, FR-025, INV-6, INV-8, INV-10, SC-005, SC-008, R-06)
- [X] T028 [US3] [GREEN] Add `useBlockedUsersQuery` in `frontend/src/features/blocking/api.ts`, implement `BlockedUsersSection` in `frontend/src/features/blocking/components/BlockedUsersSection.tsx`, and mount `<BlockedUsersSection />` below the profile `<Card>` in `frontend/src/features/accounts/pages/SettingsPage.tsx` to pass T027 (depends on T026, T027; covers FR-013, FR-018, FR-019, FR-020, FR-023, FR-024, FR-025, INV-6, INV-8, INV-10, R-06)

**Checkpoint**: All three User Stories (`US-06`, `US-09`, `US-08`) are independently functional, converged across active sessions, and backward-compatible with `001`–`005`.

---

## Phase 6: Polish & Cross-Cutting Concerns
**GitHub Issue**: [#84](https://github.com/Valentino-Carmona/RealTimeChat/issues/84)

**Purpose**: End-to-end Playwright verification across desktop, mobile `320px`, and multi-tab sessions (`V-01`–`V-09`), plus full CI quality-gate validation against `quickstart.md`.

- [X] T029 [RED] Write Playwright E2E test suite covering scenarios `V-01`–`V-09` (entry points + modal cancel no-op + confirmed discreet block + composer replacement + unchanged sidebar/unread, isolated blocked-period sends + zero retroactive delivery + permanent sender feed, direct unblock across all 3 entry points, Account Settings Blocked users list + empty state + live `US-04` display-name update, mutual blocking + asymmetric unblock, `005` Hide/Clear interop without hidden-DM resurfacing, durability + two-tab acting-user convergence with 0 events to partner, offline error honesty, desktop `1280x720` and mobile `390x844`/`320x640` zero overflow + `44x44px` touch targets + focus trap/restore + `Escape` overlay isolation + `002` mobile heading focus + zero prohibited controls) in `frontend/tests/e2e/blocking-and-privacy.spec.ts` (depends on T018, T024, T028; covers SC-001–SC-008, INV-1–INV-10)
- [X] T030 [GREEN] Run Playwright E2E suite (`frontend/tests/e2e/blocking-and-privacy.spec.ts` plus existing `001`–`005` E2E specs) and fix any timing, focus, or layout defects revealed by T029 (depends on T029; covers SC-001–SC-008, INV-10)
- [ ] T031 Run full CI quality gates and `specs/006-blocking-and-privacy/quickstart.md` validation (`ruff check .`, `ruff format --check .`, `mypy --strict app tests`, Alembic downgrade `0007_dm_hide_and_clear` -> upgrade `head` round-trip, `pytest --cov=app`, `npm run lint`, `npm run typecheck`, `npm run test:coverage`, `npm run test:e2e`) and verify zero regressions across `001`–`006` (depends on T030; covers Constitution Principle VIII, SC-001–SC-008)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: Starts immediately (`T001`, `T002`).
- **Phase 2 (Foundational)**: Depends on Phase 1 — **BLOCKS** Phases 3, 4, and 5 (`T003`–`T008`).
- **Phase 3 (`US1` = `US-06`, P1 Discreet Blocking — MVP)**: Depends on Phase 2 (`T009`–`T018`).
- **Phase 4 (`US2` = `US-09`, P2 Direct Unblocking)**: Depends on Phase 3 (`T019`–`T024`, layering cleanly on `blocking` repository/service/router, `event-handlers.ts`, and `AppShell.tsx`).
- **Phase 5 (`US3` = `US-08`, P3 Blocked Users List)**: Depends on `T020` (backend `blocking` module + `test_blocking_and_privacy.py`) and `T022` (frontend `useUnblockUser`) (`T025`–`T028`).
- **Phase 6 (Polish & Cross-Cutting Concerns)**: Depends on Phases 3, 4, and 5 (`T029`–`T031`).

### Within Each Phase & Story

- Strict TDD: every `[RED]` task runs and fails before its immediately dependent `[GREEN]` task begins.
- Never parallelize a `[GREEN]` task with its own `[RED]` task.
- Backend schema/repository/endpoint tasks precede or run alongside isolated frontend component/reducer tasks on distinct files.

---

## Parallel Opportunities

- **Phase 1**: `T001` (backend `rate_limit.py` / `main.py` / `conftest.py`) and `T002` (frontend `types.ts` / `conversation-data.tsx`) touch completely separate files and run in parallel.
- **Phase 2**: `T003`->`T004` (Alembic migration `0008`), `T005`->`T006` (`blocking` domain/port + WS events), and `T007`->`T008` (`PartnerProfilePopover`) touch distinct files and run as 3 parallel TDD tracks.
- **Phase 3 (`US1`)**: Once Phase 2 finishes, `T013`->`T014` (`BlockUserDialog` + `BlockedComposerNotice`) and `T015`->`T016` (`user_blocked` frontend handler/API) run in parallel with backend `T009`->`T010`->`T011`->`T012`, converging at `T017`->`T018`.
- **Phase 4 (`US2`)**: `T021`->`T022` (`user_unblocked` frontend handler/API) runs in parallel with backend `T019`->`T020`, converging at `T023`->`T024`.
- **Phase 5 (`US3`)**: `T027` (`BlockedUsersSection` unit tests) runs in parallel with backend `T025`->`T026` (`GET /api/v1/blocks`), converging at `T028`.

---

## Implementation Strategy

### MVP First (`US1` = `US-06` Only)

1. Complete Phase 1 (Setup) and Phase 2 (Foundational).
2. Complete Phase 3 (`US1`: `T009`–`T018`) and stop at its **Checkpoint** to validate discreet WhatsApp-style blocking, composer replacement, isolated blocked-period sends, `005` Hide/Clear interop, and `BlockingQueryPort` independently.

### Incremental Delivery

1. Deliver Phase 3 (`US-06` Discreet Blocking) -> verified MVP checkpoint.
2. Deliver Phase 4 (`US-09` Direct Unblocking) -> verified checkpoint (zero retroactive delivery, asymmetric mutual unblock, all 3 DM unblock entry points).
3. Deliver Phase 5 (`US-08` Blocked Users List in Account Settings) -> verified checkpoint (live `US-04` display-name updates, empty state, direct unblock).
4. Deliver Phase 6 (`T029`–`T031`) -> full Playwright E2E (`V-01`–`V-09`) and CI parity across `001`–`006`.
