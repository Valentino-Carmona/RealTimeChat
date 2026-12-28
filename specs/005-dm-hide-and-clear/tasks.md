# Tasks: Direct Message Hide and Clear

**Input**: Design documents from `/specs/005-dm-hide-and-clear/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/rest-api.md`, `contracts/websocket-protocol.md`, `contracts/ui-routes.md`, `quickstart.md`

**Tests**: Strict TDD is mandatory across all foundational and user-story units. Every verifiable unit is authored as a `[RED]` task (confirmed failing before implementation) paired with an immediately dependent `[GREEN]` task (minimal code turning the suite green without regressing existing `001`–`004` tests).

**Organization**: Tasks are grouped by exact `## Phase N: ...` headings (`Phase 1` Setup, `Phase 2` Foundational, `Phase 3`–`Phase 4` User Stories ordered `P1 → P2`, and `Phase 5` Polish & Cross-Cutting Concerns). Zero new dependencies and zero external services are introduced.

## Format: `[ID] [P?] [Story?] [RED|GREEN?] Description with exact file path`

- **[P]**: Can run in parallel (distinct files, no pending dependencies; never on a `[GREEN]` task relative to its own `[RED]` task)
- **[Story]**: User story label (`[US1]`=`US-13`, `[US2]`=`US-12`) used strictly inside Phases 3–4
- **[RED]** / **[GREEN]**: Strict test-first pair markers

## Path Conventions

- Backend modular monolith: `backend/app/`, `backend/alembic/`, `backend/tests/`
- Frontend SPA: `frontend/src/`, `frontend/tests/`

---

## Phase 1: Setup (Shared Rate-Limit Rules & Type Definitions)
**GitHub Issue**: [#74](https://github.com/Valentino-Carmona/RealTimeChat/issues/74)

**Purpose**: Add shared rate-limit constants and frontend TypeScript contract types required before foundational TDD units begin.

- [X] T001 Add `CONVERSATION_HIDE_USER_RULE` (`30/60s`) and `CONVERSATION_CLEAR_USER_RULE` (`10/60s`) to `backend/app/core/rate_limit.py` (covers FR-020, INV-7, R-05)
- [X] T002 [P] Extend `v: 1` WebSocket event union types (`DmHiddenEvent`, `DmUnhiddenEvent`, `DmClearedEvent`) in `frontend/src/features/realtime/types.ts` and add additive `is_hidden?: boolean`, `HideConversationResponse`, and `ClearConversationResponse` in `frontend/src/features/conversations/types.ts` (covers FR-015, FR-018, INV-6, R-03, R-04)

---

## Phase 2: Foundational (Blocking Prerequisites)
**GitHub Issue**: [#75](https://github.com/Valentino-Carmona/RealTimeChat/issues/75)

**Purpose**: Database migration `0007_dm_hide_and_clear`, domain entities and `v: 1` control events, and the shared zero-dependency WCAG 2.2 AA action menu primitive.

**⚠️ CRITICAL**: No user story phase begins until this phase is complete.

### Database Migration `0007_dm_hide_and_clear` & ORM Model

- [X] T003 [RED] Write failing PostgreSQL integration test verifying Alembic migration `0007_dm_hide_and_clear` (`down_revision = "0006_read_state_temporal_check"`, `conversation_members.is_hidden` default `FALSE`, `cleared_at`, `cleared_before_seq`, `ck_conversation_members_cleared_before_seq_nonneg`, `ck_conversation_members_cleared_pair`, `idx_conversation_members_user_visible`, and reversible downgrade/upgrade round-trip to `0006_read_state_temporal_check`) in `backend/tests/integration/test_migration_0007.py` (covers FR-006, FR-017, INV-2, INV-6, R-01)
- [X] T004 [GREEN] Create Alembic migration `backend/alembic/versions/0007_dm_hide_and_clear.py` (`down_revision = "0006_read_state_temporal_check"`) and update `ConversationMemberModel` in `backend/app/modules/conversations/infrastructure/models.py` to pass T003 (depends on T003; covers FR-006, FR-017, INV-2, INV-6, R-01)

### Backend Domain Entities, `v: 1` Control Events & Rate-Limit Rules

- [X] T005 [P] [RED] Write failing unit tests for `v: 1` control event serialization (`dm_hidden`, `dm_unhidden`, `dm_cleared` with UTC timestamps), new domain entities (`ParticipantVisibility`, `HideConversationResult`, `ClearConversationResult`, `ConversationSummary.is_hidden`, `OpenDmResult.unhidden`), and `CONVERSATION_HIDE_USER_RULE` / `CONVERSATION_CLEAR_USER_RULE` thresholds in `backend/tests/unit/test_dm_hide_and_clear_domain.py` (depends on T001; covers FR-018, FR-020, INV-6, INV-7, R-04, R-05)
- [X] T006 [GREEN] Add `dm_hidden`, `dm_unhidden`, and `dm_cleared` event types/payloads in `backend/app/modules/realtime/domain/events.py` and extend `backend/app/modules/conversations/domain/entities.py` (`is_hidden`, `unhidden`, `ParticipantVisibility`, `HideConversationResult`, `ClearConversationResult`) to pass T005 (depends on T005; covers FR-018, FR-020, INV-6, INV-7, R-04)

### Frontend Shared Zero-Dependency WCAG 2.2 AA Action Menu Primitive

- [X] T007 [P] [RED] Write failing unit tests for `ConversationActionMenu` (WAI-ARIA `aria-haspopup="menu"`, `aria-expanded`, `aria-controls`, `role="menu"`, `role="menuitem"`, `44x44px` trigger and `min-h-11` menu items, `ArrowDown`/`ArrowUp`/`Home`/`End` keyboard navigation, outside-click dismissal, and `Escape` calling `preventDefault`/`stopPropagation` and restoring focus to trigger) in `frontend/tests/unit/conversation-action-menu.test.tsx` (covers FR-003, FR-012, FR-021, INV-5, INV-8, R-06, R-07)
- [X] T008 [GREEN] Implement zero-dependency WCAG 2.2 AA `ConversationActionMenu` in `frontend/src/features/conversations/components/ConversationActionMenu.tsx` to pass T007 (depends on T007; covers FR-003, FR-012, FR-021, INV-5, INV-8, R-06, R-07)

**Checkpoint**: Foundational schema (`0007`), domain/WS control events, rate limits, and shared accessible menu primitive are green. User story phases can now execute.

---

## Phase 3: User Story 1 - Clear a direct message on one's own side (Priority: P1) - MVP
**GitHub Issue**: [#76](https://github.com/Valentino-Carmona/RealTimeChat/issues/76)

**Goal**: Deliver permanent, monotonic per-user direct message clearing with mandatory confirmation, strict partner isolation, empty sidebar preview at existing sort position/timestamp, zero unread count, reusable message-query visibility cutoff seam (for Sprint 5 `US-34`), unsent draft discard, and real-time multi-tab convergence. *(Source: `US-13`, 5 SP)*

**Independent Test**: Sign in as user A and user B and exchange 10 messages. Open A's DM header menu, select Clear, and cancel (via Cancel, backdrop, and `Escape`) verifying messages, day separators, preview, unread state, and unsent draft stay untouched. Confirm Clear verifying A's view empties immediately (0 messages, 0 separators, 0 unread divider, 0 `"Jump to latest"`, calm prompt), A's sidebar keeps the DM at its prior sort position/timestamp with blank preview and `0` unread, A's unsent draft is discarded, a second tab of A converges live, and B's 10 messages/preview/unread remain 100% intact. Reload, sign out/in, and paginate older history confirming 0 pre-clear messages return; send a new message verifying it appears first on A's side and continues B's full thread.

### Backend: Clear Endpoint, Monotonic Cutoff & Reusable Visibility Seam

- [X] T009 [US1] [RED] Write failing PostgreSQL integration tests for `POST /api/v1/conversations/{id}/clear` (monotonic `(cleared_at, cleared_before_seq)` under conversation row lock, deterministic tie-breaking when timestamps coincide, idempotent clear on 0-message and already-cleared DMs, unread reset to `0` and `last_read_seq` advance, sidebar sort position and `effective_activity_at` preserved with blank preview, partner's messages/preview/unread 100% isolated, `401` unauth/revoked, `404 conversation_unavailable` for non-participant/missing/malformed ID, `10/60s` `429` rate limit, and strictly user-scoped `dm_cleared` WS broadcast with zero events to partner) in `backend/tests/integration/test_dm_hide_and_clear.py` (depends on T004, T006; covers FR-001, FR-002, FR-006, FR-007, FR-008, FR-010, FR-011, FR-017, FR-018, FR-020, INV-1, INV-2, INV-3, INV-4, INV-6, INV-7, SC-002, SC-003, SC-004, SC-007, Edge Cases: unread clear, empty/idempotent clear, concurrent send around clear, unauthorized/non-participant)
- [X] T010 [US1] [GREEN] Implement `clear_conversation`, `get_participant_visibility`, and `(m.created_at, m.seq) > (cm.cleared_at, COALESCE(cm.cleared_before_seq, 0))` cutoff predicates across `list_visible_dms`, `get_conversation_for_member`, `get_participant_summaries_for_message`, `mark_conversation_read`, and `search_combined` in `backend/app/modules/conversations/infrastructure/repository.py`, add `clear_conversation` (with `CONVERSATION_CLEAR_USER_RULE` and `dm_cleared` publish) and `get_participant_visibility` in `backend/app/modules/conversations/application/service.py`, add `ClearConversationResponse` and additive `is_hidden` on `ConversationSummaryResponse` in `backend/app/modules/conversations/api/schemas.py`, and expose `POST /{conversation_id}/clear` in `backend/app/modules/conversations/api/router.py` to pass T009 (depends on T009; covers FR-001, FR-002, FR-006, FR-007, FR-008, FR-010, FR-011, FR-017, FR-018, FR-020, INV-1, INV-2, INV-3, INV-4, INV-6, INV-7, R-01, R-02, R-04, R-05)
- [X] T011 [US1] [RED] Write failing PostgreSQL integration tests verifying `GET /api/v1/conversations/{id}/messages` enforces the per-user clear cutoff across initial loads, stale pre-clear `before` pagination cursors, reload/sign-out durability, and fresh post-clear messages appearing first for the clearing user while continuing the full thread for the partner, plus unit tests for the reusable `apply_message_visibility_cutoff` seam (for Sprint 5 `US-34` in-conversation search) in `backend/tests/integration/test_dm_hide_and_clear.py` and `backend/tests/unit/test_dm_hide_and_clear_domain.py` (depends on T010; covers FR-008, FR-009, FR-010, FR-017, INV-2, SC-002, SC-003, Edge Case: older-history pagination after Clear)
- [X] T012 [US1] [GREEN] Implement reusable `apply_message_visibility_cutoff` and clamp `effective_created_at = max(created_at, datetime.now(UTC), max_member_cleared_at)` under the `conversations` `FOR UPDATE` lock in `MessagingRepository.create_message_and_touch_conversation` in `backend/app/modules/messaging/infrastructure/repository.py`, and update `MessagingService.list_messages` in `backend/app/modules/messaging/application/service.py` to enforce `get_participant_visibility` on all message queries to pass T011 (depends on T011; covers FR-008, FR-009, FR-010, FR-017, INV-2, R-01, R-08)

### Frontend: Clear Confirmation Dialog, `dm_cleared` Sync & Header Menu Integration

- [X] T013 [P] [US1] [RED] Write failing unit tests for `ClearConversationDialog` (portal `role="alertdialog"`, `aria-modal="true"`, exact per-user permanence English copy, initial focus on `"Cancel"`, `Tab`/`Shift+Tab` focus trap, Cancel/backdrop/`Escape` no-op with `preventDefault`/`stopPropagation` and focus restoration, pending `"Clearing..."` disabled state, `min-h-11` buttons) in `frontend/tests/unit/clear-conversation-dialog.test.tsx` (covers FR-004, FR-005, FR-021, INV-5, INV-8, SC-005, SC-007, R-06)
- [X] T014 [US1] [GREEN] Implement zero-dependency WCAG 2.2 AA `ClearConversationDialog` in `frontend/src/features/conversations/components/ClearConversationDialog.tsx` to pass T013 (depends on T013; covers FR-004, FR-005, FR-021, INV-5, INV-8, R-06)
- [X] T015 [P] [US1] [RED] Write failing unit tests for `dm_cleared` real-time cache handler (clears `last_message_preview` and `last_message_sender_id` while preserving `effective_activity_at` and sort position, resets `unread_count` to `0` and removes from `unread` filter, prunes cached `["messages", id]` using `m.seq <= cleared_before_seq` combined with microsecond-safe UTC comparison while keeping any newer concurrent message, discards unsent draft via `useDraftStore`, bumps `clearGenerationById[id]` in `useRealtimeControlStore`) in `frontend/tests/unit/realtime-hide-clear-events.test.ts` (depends on T002; covers FR-006, FR-007, FR-018, FR-022, INV-2, INV-3, INV-4, INV-5, INV-6, SC-001, SC-004, R-04)
- [X] T016 [US1] [GREEN] Create lightweight Zustand `useRealtimeControlStore` in `frontend/src/features/realtime/control-store.ts`, implement `dm_cleared` parsing and cache-update reducer (using `m.seq <= cleared_before_seq` + microsecond-safe UTC comparison and `bumpClearGeneration`) in `frontend/src/features/realtime/event-handlers.ts`, and add `useClearConversation` mutation and cache helper in `frontend/src/features/conversations/api.ts` to pass T015 (depends on T015; covers FR-006, FR-007, FR-018, FR-022, INV-2, INV-3, INV-4, INV-5, INV-6, R-04)
- [X] T017 [US1] [RED] Write failing UI integration tests in `frontend/tests/unit/app-shell-hide-clear.test.tsx` verifying open DM header menu `"Clear chat"` → `ClearConversationDialog` cancel/`Escape`/backdrop leaves messages, preview, unread state, and unsent composer draft untouched; confirm empties feed immediately (0 messages, 0 day separators, 0 `"Unread messages"` divider, 0 `"Jump to latest"`, calm prompt), clears sidebar preview without reordering, discards unsent draft, resets `MessageFeed` via `useRealtimeControlStore`'s `clearGenerationById`, and displays honest English `role="alert"` error on offline/network/`429` failure across both desktop and mobile without corrupting local state (depends on T008, T014, T016; covers FR-003, FR-004, FR-005, FR-006, FR-007, FR-018, FR-019, FR-020, FR-021, FR-022, INV-4, INV-5, INV-6, INV-7, INV-8, SC-001, SC-005, SC-007)
- [X] T018 [US1] [GREEN] Add optional `actionsMenu` and `errorNotice` slots to `frontend/src/features/shell/components/ConversationPanel.tsx`, and wire Clear action, `ClearConversationDialog`, `useRealtimeControlStore` `clearGenerationById` subscription, overlay `Escape` guard, draft discard, and cross-viewport error display in `frontend/src/features/shell/AppShell.tsx` (keeping `RealtimeProvider` cleanly above `<Outlet />` in `router.tsx`) to pass T017 (depends on T010, T012, T017; covers FR-003, FR-004, FR-005, FR-006, FR-007, FR-018, FR-019, FR-020, FR-021, FR-022, INV-4, INV-5, INV-6, INV-7, INV-8, R-06)

**Checkpoint**: User Story 1 (`US-13`, MVP) is independently complete and verifiable — per-user permanent DM clearing works end-to-end with mandatory confirmation, strict partner isolation, multi-tab convergence, and reusable Sprint 5 search cutoff seam.

---

## Phase 4: User Story 2 - Hide a direct message from the sidebar (Priority: P2)
**GitHub Issue**: [#77](https://github.com/Valentino-Carmona/RealTimeChat/issues/77)

**Goal**: Deliver non-destructive per-user DM hiding from both sidebar row action menus and the open DM header menu, clean active-view closure without spurious unavailable notices, unsent draft discard, preserved read/unread state and clear cutoffs, search/direct-link reopen with live `dm_unhidden` convergence, and automatic incoming-message reappearance at the top of the sidebar. *(Source: `US-12`, 2 SP)*

**Independent Test**: Sign in as user A and user B with an active DM. Hide from A's sidebar row menu (unselected) and from A's open DM header menu (desktop and mobile), verifying immediate removal across `All`/`Direct messages`/`Groups`/`Unread`, clean active-view closure with zero `"That conversation is not available."` notice, unsent draft discard, live second-tab convergence, and zero effect on B. Search for B under `People` (and test direct URL `/conversations/{id}`) verifying exact existing thread reopens (zero duplicates), restores live across A's tabs without forcing active view switch, and preserves unread count (or empty cleared state). Hide again with 3 unread messages and have B send 1 new message, verifying automatic reappearance at the top of A's sidebar with preview and unread badge `4`.

### Backend: Hide Endpoint, Search/Filter Exclusion, Reopen & Incoming-Message Un-Hide

- [X] T019 [US2] [RED] Write failing PostgreSQL integration tests for `POST /api/v1/conversations/{id}/hide` and Hide lifecycle (excludes hidden DM from `GET /api/v1/conversations` across `all`/`dm`/`groups`/`unread` and from `GET /api/v1/search` `conversations` while keeping partner discoverable in `users` `People`, preserves `last_read_seq`/unread count and `cleared_at` cutoff, partner 100% unaffected, `POST /api/v1/conversations/dm` reopens exact existing thread with zero duplicates, resets `is_hidden=FALSE`, and broadcasts `dm_unhidden` strictly to acting user, `GET /api/v1/conversations/{id}` returns `is_hidden: true` side-effect-free, `POST /api/v1/conversations/{id}/messages` by partner automatically resets `is_hidden=FALSE` and broadcasts `message_created` with cumulative `prior_unread + 1`, `401` unauth/revoked, `404 conversation_unavailable` for non-participant/missing/malformed ID, `30/60s` `429` rate limit, and strictly user-scoped `dm_hidden` WS broadcast with zero events to partner) in `backend/tests/integration/test_dm_hide_and_clear.py` (depends on T010; covers FR-001, FR-002, FR-013, FR-015, FR-016, FR-017, FR-018, FR-020, INV-1, INV-3, INV-4, INV-6, INV-7, SC-003, SC-004, SC-006, SC-007, Edge Cases: hide with unread, hide cleared DM then reopen, combined search while hidden, concurrent incoming message around hide, unauthorized/non-participant)
- [X] T020 [US2] [GREEN] Implement `hide_conversation`, `is_hidden = FALSE` filtering in `list_visible_dms` and `search_combined`, and caller un-hide detection in `get_or_create_dm` in `backend/app/modules/conversations/infrastructure/repository.py`, implement `hide_conversation` (with `CONVERSATION_HIDE_USER_RULE` and `dm_hidden` publish when `changed == True`) and `dm_unhidden` publish on `open_or_create_dm` in `backend/app/modules/conversations/application/service.py`, add `HideConversationResponse` in `backend/app/modules/conversations/api/schemas.py`, expose `POST /{conversation_id}/hide` (and pass `realtime_broker` to `open_or_create_dm`) in `backend/app/modules/conversations/api/router.py`, and reset `is_hidden = FALSE` (preserving the lock-scoped `effective_created_at` clamp from T012) in `MessagingRepository.create_message_and_touch_conversation` in `backend/app/modules/messaging/infrastructure/repository.py` to pass T019 (depends on T019; covers FR-001, FR-002, FR-013, FR-015, FR-016, FR-017, FR-018, FR-020, INV-1, INV-3, INV-4, INV-6, INV-7, R-02, R-03, R-04, R-05)

### Frontend: `dm_hidden`/`dm_unhidden` Sync, Sidebar Row Menu, Header Hide & Direct-Link Reopen

- [X] T021 [P] [US2] [RED] Write failing unit tests for `dm_hidden` and `dm_unhidden` real-time cache handlers (`dm_hidden` removes DM from all filter caches and detail cache, discards unsent draft, invokes `useRealtimeControlStore.getState().notifyConversationHidden`; `dm_unhidden` upserts DM with `is_hidden: false` sorted into matching caches without switching active conversation) in `frontend/tests/unit/realtime-hide-clear-events.test.ts` (depends on T016; covers FR-013, FR-014, FR-015, FR-018, FR-022, INV-3, INV-5, INV-6, SC-004, R-04)
- [X] T022 [US2] [GREEN] Implement `dm_hidden` (calling `notifyConversationHidden` via `useRealtimeControlStore`) and `dm_unhidden` (normalizing `is_hidden: false` in `toCachedSummary`) handlers in `frontend/src/features/realtime/event-handlers.ts`, and add `useHideConversation` mutation and cache removal helper in `frontend/src/features/conversations/api.ts` to pass T021 (depends on T021; covers FR-013, FR-014, FR-015, FR-018, FR-022, INV-3, INV-5, INV-6, R-04)
- [X] T023 [US2] [RED] Write failing UI integration tests in `frontend/tests/unit/app-shell-hide-clear.test.tsx` verifying `"Hide chat"` in both sidebar DM row action menu (non-nested `<button>` flex row, `>= 44x44px` trigger) and open DM header menu acts immediately without confirmation, removes DM from all filters, discards unsent draft, closes active view cleanly on desktop and mobile with zero `"That conversation is not available."` notice and mobile focus restoration to list container, reopens hidden DM via direct URL (`is_hidden: true` → `openDm` once without loop, resetting the guard ref when `conversationId` changes or on Hide / `dm_hidden` so a second direct-link visit after re-hiding still un-hides), handles `dm_hidden` (via `useRealtimeControlStore`) and `dm_unhidden` live convergence without forcing active conversation switch on `dm_unhidden`, and shows honest English `role="alert"` on offline/network/`429` failure without removing row or draft (depends on T018, T022; covers FR-012, FR-013, FR-014, FR-015, FR-018, FR-019, FR-020, FR-021, FR-022, INV-3, INV-5, INV-6, INV-7, INV-8, SC-001, SC-004, SC-006, SC-007, R-07, R-09)
- [X] T024 [US2] [GREEN] Upgrade `frontend/src/features/shell/components/ShellSidebar.tsx` (non-nested flex DM row with optional `onHideConversation` `ConversationActionMenu` `"Hide chat"`) and wire Hide action (sidebar row + header menu), clean active-view closure (`navigate("/", { replace: true, state: null })` + mobile list focus), direct-link `is_hidden` un-hide effect (resetting guard ref on `conversationId` change and Hide/`dm_hidden`), and `useRealtimeControlStore.registerHiddenHandler` in `frontend/src/features/shell/AppShell.tsx` to pass T023 (depends on T020, T023; covers FR-012, FR-013, FR-014, FR-015, FR-018, FR-019, FR-020, FR-021, FR-022, INV-3, INV-5, INV-6, INV-7, INV-8, R-03, R-07, R-09)

**Checkpoint**: Both User Story 1 (`US-13`) and User Story 2 (`US-12`) are independently functional, converged across sessions, and strictly isolated per participant.

---

## Phase 5: Polish & Cross-Cutting Concerns
**GitHub Issue**: [#78](https://github.com/Valentino-Carmona/RealTimeChat/issues/78)

**Purpose**: Full Playwright E2E coverage across desktop, mobile `320px`, and multi-tab sessions (`V-01`–`V-08`), plus full CI quality-gate verification against `quickstart.md`.

- [X] T025 [RED] Write Playwright E2E test suite covering scenarios `V-01`–`V-08` (Clear cancel/confirm/isolation/reload/older-page/fresh-message, Hide from sidebar and header on desktop `1280x720` and mobile `390x844`/`320x640`, zero `"That conversation is not available."`, reopen via search and direct link for un-cleared and cleared DMs, automatic incoming-message reappearance with cumulative `3 + 1 = 4` unread badge, two-tab live convergence for Clear/Hide/un-hide plus third-session partner isolation, offline error notices, WCAG 2.2 AA `44x44px` touch targets, `0` horizontal overflow at `320px`, keyboard focus trap/restore/`Escape` isolation, and zero prohibited controls) in `frontend/tests/e2e/dm-hide-and-clear.spec.ts` (depends on T018, T024; covers SC-001, SC-002, SC-003, SC-004, SC-005, SC-006, SC-007, INV-1–INV-8)
- [X] T026 [GREEN] Run Playwright E2E suite (`frontend/tests/e2e/dm-hide-and-clear.spec.ts` plus existing `001`–`004` E2E specs) and fix any timing, focus, or layout defects revealed by T025 (depends on T025; covers SC-001–SC-007, INV-8)
- [X] T027 Run full CI quality gates and `specs/005-dm-hide-and-clear/quickstart.md` validation (`ruff check app tests`, `ruff format --check app tests`, `mypy --strict app tests`, Alembic upgrade/downgrade/upgrade round-trip, `pytest --cov=app`, `npm run lint`, `npm run typecheck`, `npm run test:coverage`, `npm run test:e2e`) and verify zero regressions across `001`–`005` (depends on T026; covers Constitution Principle VIII, SC-001–SC-007)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: Starts immediately (`T001`, `T002`).
- **Phase 2 (Foundational)**: Depends on Phase 1 — **BLOCKS** Phases 3 and 4 (`T003`–`T008`).
- **Phase 3 (`US1` = `US-13`, P1 Clear DM — MVP)**: Depends on Phase 2 (`T009`–`T018`).
- **Phase 4 (`US2` = `US-12`, P2 Hide DM)**: Depends on Phase 2 (and layers cleanly on `T010`/`T016`/`T018` shared repository, event-handler, and `AppShell` files for conflict-free sequential execution).
- **Phase 5 (Polish & Cross-Cutting Concerns)**: Depends on Phases 3 and 4 (`T025`–`T027`).

### Within Each Phase & Story

- Strict TDD: every `[RED]` task runs and fails before its immediately dependent `[GREEN]` task begins.
- Never parallelize a `[GREEN]` task with its own `[RED]` task.
- Backend schema/repository/endpoint tasks precede or run alongside isolated frontend component/reducer tasks on distinct files.

---

## Parallel Opportunities

- **Phase 1**: `T001` (backend `rate_limit.py`) and `T002` (frontend `types.ts`) touch completely separate files and run in parallel.
- **Phase 2**: `T003`→`T004` (Alembic migration `0007`), `T005`→`T006` (domain & WS events), and `T007`→`T008` (`ConversationActionMenu`) touch distinct files and can run as 3 parallel TDD tracks.
- **Phase 3 (`US1`)**: Once Phase 2 finishes, `T013`→`T014` (`ClearConversationDialog`) and `T015`→`T016` (`dm_cleared` frontend handler/API) run in parallel with backend `T009`→`T010`→`T011`→`T012`, converging at `T017`→`T018`.
- **Phase 4 (`US2`)**: `T021`→`T022` (`dm_hidden`/`dm_unhidden` frontend handler/API) runs in parallel with backend `T019`→`T020`, converging at `T023`→`T024`.

---

## Implementation Strategy

### MVP First (`US1` = `US-13` Only)

1. Complete Phase 1 (Setup) and Phase 2 (Foundational).
2. Complete Phase 3 (`US1`: `T009`–`T018`) and stop at its **Checkpoint** to validate permanent per-user DM clearing, confirmation dialog, partner isolation, multi-tab sync, and the Sprint 5 search cutoff seam independently.

### Incremental Delivery

1. Deliver Phase 3 (`US-13` Clear DM) → verified checkpoint.
2. Deliver Phase 4 (`US-12` Hide DM) → verified checkpoint (including interaction with cleared DMs, unread preservation, search/direct-link reopen, and incoming-message reappearance).
3. Deliver Phase 5 (`T025`–`T027`) → full Playwright E2E (`V-01`–`V-08`) and CI parity across `001`–`005`.


---

## Phase 6: Convergence
**GitHub Issue**: [#90](https://github.com/Valentino-Carmona/RealTimeChat/issues/90)

- [X] T028 Remove permanent `clearGeneration > 0` suppression of `initialFirstUnreadSeq` and `initialUnreadCount` on `MessageFeed` in `frontend/src/features/shell/AppShell.tsx` (relying on `key={`${activeConversation.id}:${clearGeneration}`}` and cleared cache state) and add a regression test in `frontend/tests/unit/app-shell-hide-clear.test.tsx` verifying that reopening a previously cleared DM with fresh post-clear unread messages in the same session displays the `"Unread messages"` divider and marks read on open per Constitution II / FR-015 / INV-4 (partial)
- [X] T029 Avoid rendering duplicate `role="alert"` `actionErrorNotice` regions simultaneously in desktop `ShellSidebar` and `ConversationPanel` in `frontend/src/features/shell/AppShell.tsx` when a conversation is open, and add a desktop open-DM error assertion in `frontend/tests/unit/app-shell-hide-clear.test.tsx` per FR-019 / FR-021 / INV-8 (partial)
