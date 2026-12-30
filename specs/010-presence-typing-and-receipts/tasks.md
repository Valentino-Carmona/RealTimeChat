# Tasks: Presence, Typing Indicators, and Delivery/Read Receipts

**Input**: Design documents from `specs/010-presence-typing-and-receipts/`  
**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/rest-api.md](contracts/rest-api.md), [contracts/websocket-protocol.md](contracts/websocket-protocol.md), [contracts/ui-routes.md](contracts/ui-routes.md), [quickstart.md](quickstart.md)

**Tests**: Strictly enforced in `[RED] -> [GREEN]` TDD pairs across Foundational logic, every User Story (`US1`–`US4`), and End-to-End validation. Every `[RED]` task must be executed and observed failing before its dependent `[GREEN]` task is implemented.

**Organization**: Tasks are grouped by phase (`Phase 1: Setup`, `Phase 2: Foundational`, `Phase 3–6: User Stories` ordered by priority `P1 -> P2 -> P3`, and `Phase 7: Polish & E2E Verification`) so every story is independently implementable and testable.

## Format: `[ID] [P?] [USx?] [RED|GREEN?] Description with exact file path`

- **[P]**: Can run in parallel (distinct files, no pending dependencies; never placed on a `[GREEN]` task relative to its own `[RED]` task).
- **[USx]**: Maps strictly to User Stories in `spec.md` (`US1` = `US-37`, `US2` = `US-38`, `US3` = `US-14`, `US4` = `US-36`).
- **[RED] / [GREEN]**: Explicit TDD test-first and minimal-implementation pairs.

---

## Phase 1: Setup (Shared Schema, Rate Limits & Design Tokens)

**GitHub Issue**: [#158](https://github.com/Valentino-Carmona/RealTimeChat/issues/158)

**Purpose**: Establish database schema migration, test cleanup, rate-limit rules, and WCAG 2.2 AA CSS tokens shared across all user stories.

- [X] T001 Create Alembic migration `0015_presence_and_receipts.py` (`down_revision = "0014_member_interval_checks"`) adding `users.last_seen_at` (`ck_users_last_seen_after_created`), `messages.receipt_status` (`ck_messages_receipt_status_valid`), `message_receipts` (`ck_message_receipts_read_after_delivered`), `idx_message_receipts_recipient_msg`, and partial index `idx_messages_conv_pending_receipts` in `backend/alembic/versions/0015_presence_and_receipts.py` (covers FR-023, INV-2, INV-6, INV-9)
- [X] T002 [P] Add `message_receipts` to the `TRUNCATE` cleanup statement before `messages` in `backend/tests/conftest.py` (covers FR-023, INV-9)
- [X] T003 [P] Add `MESSAGE_DETAILS_USER_RULE` (`30/60s`) and `TYPING_SIGNAL_USER_RULE` (`15/10s`) constants in `backend/app/core/rate_limit.py` (covers FR-024, INV-9, A-007)
- [X] T004 [P] Add WCAG 2.2 AA `--receipt-read` color tokens (light and dark, contrast >= 4.5:1 on `bg-bubble-own`) and reduced-motion typing dot animation keyframes in `frontend/src/index.css` (covers FR-002, FR-022, FR-024, INV-9, SC-006)

**Checkpoint**: Migration `0015_presence_and_receipts`, test truncation, rate-limit constants, and CSS tokens are ready for Foundational TDD tasks.

---

## Phase 2: Foundational (Blocking Prerequisites)

**GitHub Issue**: [#159](https://github.com/Valentino-Carmona/RealTimeChat/issues/159)

**Purpose**: Core ORM models, acyclic domain ports, ephemeral presence/typing trackers, `v: 1` WebSocket event envelopes, and frontend realtime store/handler infrastructure that MUST complete before user story implementation begins.

- [X] T005 [RED] Write failing unit tests for `UserModel.last_seen_at`, `MessageModel.receipt_status`, `MessageReceiptModel`, and monotonic receipt lattice progression (`sent < delivered < read`) in `backend/tests/unit/test_presence_receipt_models.py` (depends on T001; covers FR-002, FR-005, FR-023, INV-2, INV-6)
- [X] T006 [GREEN] Add `last_seen_at` to `UserModel` in `backend/app/modules/accounts/infrastructure/models.py`, add `receipt_status` to `MessageModel` and `MessageReceiptModel` in `backend/app/modules/messaging/infrastructure/models.py`, and add `ReceiptStatus` with monotonic lattice helper in `backend/app/modules/messaging/domain/entities.py` (depends on T005; covers FR-002, FR-005, FR-023, INV-2, INV-6)
- [X] T007 [P] [RED] Write failing unit tests for `presence_updated`, `typing_updated`, and `message_receipt_updated` `v: 1` event envelopes plus additive `partner_presence` and `receipt_status` payload serialization in `backend/tests/unit/test_realtime_presence_events.py` (covers FR-001, FR-003, FR-015, FR-018, INV-1, INV-9)
- [X] T008 [GREEN] Add `presence_updated`, `typing_updated`, and `message_receipt_updated` event types/payloads and additive `partner_presence` / `receipt_status` fields in `backend/app/modules/realtime/domain/events.py` (depends on T007; covers FR-001, FR-003, FR-015, FR-018, INV-1, INV-9)
- [X] T009 [P] [RED] Write failing unit tests for `InMemoryRealtimeBroker.is_user_online`, multi-session `0 -> 1` connection detection, and centralized `1 -> 0` offline callback invocation across `unregister_connection`, `disconnect_sessions`, `disconnect_user`, `close_connection`, and `_deliver` eviction (verifying closing 1 of 2 tabs stays online) in `backend/tests/unit/test_broker_presence.py` (covers FR-015, INV-2, Multi-session Edge Case)
- [X] T010 [GREEN] Add `is_user_online`, `set_offline_callback`, and `RealtimeLifecycleHandler` protocol in `backend/app/modules/realtime/domain/ports.py`, add `BlockPresenceNotifier` protocol in `backend/app/modules/blocking/domain/ports.py`, add `ConversationReceiptHook` protocol in `backend/app/modules/conversations/domain/ports.py`, and implement `is_user_online`, `became_online`, and centralized `1 -> 0` offline callback notification in `unregister_connection` in `backend/app/modules/realtime/infrastructure/in_memory_broker.py` (depends on T009; covers FR-015, FR-016, INV-2, INV-3)
- [X] T011 [P] [RED] Write failing unit tests for `InMemoryTypingTracker` covering add/refresh preserving `started_at_utc`, deterministic `(started_at_utc, user_id)` ordering (`A-003`), `5.0s` auto-expiry (`A-001`), explicit stop, and clear-all-for-user on disconnect in `backend/tests/unit/test_typing_tracker.py` (covers FR-019, FR-020, INV-5, A-001, A-003)
- [X] T012 [GREEN] Implement `InMemoryTypingTracker` in `backend/app/modules/realtime/infrastructure/typing_tracker.py` (depends on T011; covers FR-019, FR-020, INV-5, A-001, A-003)
- [X] T013 [P] [RED] Write failing unit tests for frontend `v: 1` `presence_updated`, `typing_updated`, and `message_receipt_updated` parsing, `usePresenceTypingStore` state updates (including self-exclusion across tabs and sign-out reset), and monotonic receipt cache reconciliation in `frontend/tests/unit/realtime-presence-typing-receipts.test.ts` (covers FR-003, FR-005, FR-015, FR-016, FR-018, FR-019, INV-3, INV-5, INV-6)
- [X] T014 [GREEN] Extend `frontend/src/features/realtime/types.ts`, `frontend/src/features/conversations/types.ts`, `frontend/src/features/messaging/types.ts`, and `frontend/src/features/shell/conversation-data.tsx` with additive presence/typing/receipt types, create in-memory `usePresenceTypingStore` in `frontend/src/features/realtime/presence-typing-store.ts` (cleared on sign-out in `frontend/src/app/App.tsx`), extend `frontend/src/features/realtime/control-store.ts`, and wire event reconciliation and WS frame sending in `frontend/src/features/realtime/event-handlers.ts` and `frontend/src/features/realtime/use-realtime-sync.ts` (depends on T013; covers FR-003, FR-005, FR-015, FR-016, FR-018, FR-019, INV-3, INV-5, INV-6)

**Checkpoint**: Foundation ready — all ORM models, acyclic ports, in-memory trackers, WS envelopes, and frontend realtime store seams are green. User story phases can now proceed.

---

## Phase 3: User Story 1 - Track delivery and read receipts in direct messages (`US-37`, Priority: P1) 🎯 MVP

**GitHub Issue**: [#160](https://github.com/Valentino-Carmona/RealTimeChat/issues/160)

**Goal**: Deliver durable, monotonic `Sent -> Delivered -> Read` progression in direct messages, holding at `Sent` while the recipient is offline, updating live upon reconnection and viewing, suppressing receipts on deleted messages, and keeping blocked-period sends permanently fixed at `Sent`.

**Independent Test**: Send a DM from user A while user B is offline verifying `Sent` holds; sign user B in (without opening the DM) verifying live update to `Delivered`; open the DM as user B verifying live update to `Read` with durability across reload and zero backward regression; block user B and verify blocked-period sends stay at `Sent` forever (even after unblock).

- [X] T015 [US1] [RED] Write failing integration tests for DM receipt lifecycle (`Sent` while offline, live `Sent -> Delivered` on send to online recipient and on offline recipient WS reconnect, live `-> Read` on `POST .../read` with strict monotonicity and `>50`-unread cursor deferral, blocked-period DM send permanently fixed at `Sent` during and after unblock, and deleted messages exposing `receipt_status: null`) in `backend/tests/integration/test_presence_typing_and_receipts.py` (depends on T006, T008, T010; covers FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-013, FR-023, INV-1, INV-4, INV-6, SC-002, SC-003)
- [X] T016 [US1] [GREEN] Implement DM delivery/read receipt persistence and monotonic aggregate updates exclusively in `backend/app/modules/messaging/infrastructure/repository.py`, expose additive `receipt_status` in `backend/app/modules/messaging/api/schemas.py`, record delivery after WS push in `backend/app/modules/messaging/application/service.py`, invoke `ConversationReceiptHook` on `mark_conversation_read` in `backend/app/modules/conversations/application/service.py` (injected via `backend/app/modules/conversations/api/router.py`), and implement WS connect delivery catch-up and `ConversationReceiptHook` in `backend/app/modules/messaging/application/realtime_lifecycle.py` wired via `backend/app/modules/realtime/api/router.py`, `backend/app/modules/accounts/api/dependencies.py`, and `backend/app/main.py` (depends on T015; covers FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-013, FR-023, INV-1, INV-4, INV-6)
- [X] T017 [P] [US1] [RED] Write failing component unit tests for `MessageReceiptIndicator` (single `Check` icon for `"Sent"`, muted `CheckCheck` for `"Delivered"`, accent-highlighted `CheckCheck` for `"Read"`, accessible `aria-label` and `title` tooltips, and suppression on other participants' bubbles, deleted messages, and system notices) in `frontend/tests/unit/message-receipt-indicator.test.tsx` (depends on T014; covers FR-002, FR-013, FR-024, INV-6, INV-9, SC-005, A-005)
- [X] T018 [US1] [GREEN] Implement `MessageReceiptIndicator` in `frontend/src/features/messaging/components/MessageReceiptIndicator.tsx` and render it on own non-deleted bubbles in `frontend/src/features/messaging/components/MessageBubble.tsx` (depends on T017; covers FR-002, FR-013, FR-024, INV-6, INV-9, SC-005)

**Checkpoint**: User Story 1 (`US-37`) is complete and independently verifiable end-to-end across backend integration tests and frontend unit tests (MVP increment).

---

## Phase 4: User Story 2 - Track delivery and read receipts with reader details in groups (`US-38`, Priority: P1)

**GitHub Issue**: [#161](https://github.com/Valentino-Carmona/RealTimeChat/issues/161)

**Goal**: Deliver symmetric group `Sent -> Delivered -> Read` progression over eligible active members `E(m)`, immediate live recalculation when an unread member leaves or is removed, solo-member/zero-eligible protection, and permanent sender-only `"Message details"` slide-over drawer inspection with live updates.

**Independent Test**: In a 3-member group `{A, B, C}`, verify A's message reaches `Delivered`, stays `Delivered` when only B reads it, and transitions live to `Read` when C reads it (or on a second message when unread C leaves/is removed); verify `"Message details"` shows exact `"Read by"` (with 24-hour local date/time) and `"Not yet read"` partitions updating live, remains accessible after 15 minutes, excludes post-send joiners/absence gaps/departed members, blocks non-senders (`403`), and holds 1-member group sends at `Sent`.

- [X] T019 [US2] [RED] Write failing integration tests for group receipts and **Message details** (aggregate `Delivered`/`Read` over `E(m)`, partial read holding at `Delivered`, immediate live recalculation to `Read`/`Delivered` when unread member leaves or is removed, solo-member and zero-eligible boundary staying non-`Read`, post-send joiner and absence-gap exclusion, `GET .../messages/{mid}/details` exact disjoint partition and deterministic sorting `A-004`, live display-name updates, sender-only `403`, non-member/departed/DM `404`, deleted `409 message_already_deleted`, `30/60s` rate limit `429`, and shared-group block continuity) in `backend/tests/integration/test_presence_typing_and_receipts.py` (depends on T016; covers FR-001, FR-007, FR-008, FR-009, FR-010, FR-011, FR-012, FR-013, FR-023, FR-024, INV-1, INV-6, INV-7, INV-8, SC-004, A-004, A-007)
- [X] T020 [US2] [GREEN] Implement multi-interval group receipt eligibility `E(m)`, departure/removal recalculation, and `get_group_message_details` exclusively in `backend/app/modules/messaging/infrastructure/repository.py`, add `MessageReaderEntry` / `MessageUnreadMemberEntry` / `MessageDetailsResult` in `backend/app/modules/messaging/domain/entities.py` and `MessageDetailsForbiddenError` (reusing existing `MessageAlreadyDeletedError`) in `backend/app/modules/messaging/domain/errors.py`, wire group receipt/departure hooks via `ConversationReceiptHook` in `backend/app/modules/messaging/application/realtime_lifecycle.py`, `backend/app/modules/messaging/application/service.py`, `backend/app/modules/conversations/application/service.py`, and `backend/app/modules/conversations/api/router.py`, and add `GET /api/v1/conversations/{conversation_id}/messages/{message_id}/details` in `backend/app/modules/messaging/api/schemas.py` and `backend/app/modules/messaging/api/router.py` (depends on T019; covers FR-001, FR-007, FR-008, FR-009, FR-010, FR-011, FR-012, FR-013, FR-023, FR-024, INV-1, INV-6, INV-7, INV-8)
- [X] T021 [P] [US2] [RED] Write failing unit tests for permanent `"Message details"` menu item (present on own non-deleted active-group messages even after 15-minute window expires; absent on DMs, other members' messages, deleted messages, system notices, and departed read-only groups) in `frontend/tests/unit/message-action-menu-details.test.tsx` (depends on T014; covers FR-011, FR-013, INV-8, SC-005)
- [X] T022 [US2] [GREEN] Add permanent `"Message details"` menu item (`Info` icon, outside `isWithinEditDeleteWindow`) in `frontend/src/features/messaging/components/MessageActionMenu.tsx` and thread `onOpenMessageDetails` through `frontend/src/features/messaging/components/MessageBubble.tsx` and `frontend/src/features/messaging/components/MessageFeed.tsx` (depends on T018, T021; covers FR-011, FR-013, INV-8, SC-005)
- [X] T023 [P] [US2] [RED] Write failing unit tests for `MessageDetailsDrawer` (`"Read by"` formatted with shared `formatRelativeDateTime` 24-hour local date/time, `"Not yet read"`, solo-member honest empty state, live updates without reload, deleted-message handling, `429`/error alert, focus trap/restoration, and `Escape` dismissal without deselecting conversation) in `frontend/tests/unit/message-details-drawer.test.tsx` (depends on T014; covers FR-010, FR-011, FR-012, FR-013, FR-024, INV-8, INV-9, SC-004, SC-005, SC-006, A-002)
- [X] T024 [US2] [GREEN] Add `formatRelativeDateTime` in `frontend/src/features/messaging/date-format.ts`, add `MESSAGE_DETAILS_QUERY_KEY` and `useMessageDetailsQuery` in `frontend/src/features/messaging/api.ts`, implement slide-over `MessageDetailsDrawer` (using `formatRelativeDateTime` for `read_at` rows) in `frontend/src/features/messaging/components/MessageDetailsDrawer.tsx`, and mount it with `Escape` overlay precedence in `frontend/src/features/shell/AppShell.tsx` (depends on T022, T023; covers FR-010, FR-011, FR-012, FR-013, FR-024, INV-8, INV-9, SC-004, SC-005, SC-006, A-002)

**Checkpoint**: User Stories 1 (`US-37`) and 2 (`US-38`) are both complete and independently verifiable.

---

## Phase 5: User Story 3 - View direct message header and participant presence (`US-14`, Priority: P2)

**GitHub Issue**: [#162](https://github.com/Valentino-Carmona/RealTimeChat/issues/162)

**Goal**: Deliver the 3-line direct message header (`display_name`, live `"Online"` / `"Last seen <24h>"`, `@username`), multi-session online accuracy with disconnect-only `last_seen_at` persistence, and live bidirectional block suppression with zero disclosure.

**Independent Test**: Open `DM(A, B)` while B has 2 active tabs verifying 3-line header (`display_name`, `"Online"`, `@username`); close Tab 1 verifying `"Online"` remains; close Tab 2 verifying live transition to `"Last seen ..."` persisting across reload; block B verifying Line 2 collapses live for both A and B with zero error to B, and restores live on unblock when no reverse block exists.

- [X] T025 [US3] [RED] Write failing integration tests for DM presence (`Online` while >= 1 WS active, multi-session stability closing 1 of 2 sockets, disconnect-only `last_seen_at` persistence on last-socket close AND on `POST /api/v1/auth/logout` via centralized broker offline callback, live `presence_updated` transitions, brand-new user with `last_seen_at: null`, bidirectional block suppression returning `partner_presence: null` and pushing live `presence: null` with zero block disclosure, unblock live restoration when no reverse block exists, mutual block reverse-preservation, and `partner_presence: null` on all groups) in `backend/tests/integration/test_presence_typing_and_receipts.py` (depends on T010, T016; covers FR-001, FR-014, FR-015, FR-016, FR-017, FR-023, INV-1, INV-2, INV-3, INV-9, SC-001, SC-002, SC-006)
- [X] T026 [US3] [GREEN] Add `update_last_seen` and `get_last_seen_map` in `backend/app/modules/accounts/infrastructure/repository.py`, add `PartnerPresence` and populate `partner_presence` (null when blocked or group) in `backend/app/modules/conversations/domain/entities.py`, `backend/app/modules/conversations/infrastructure/repository.py`, `backend/app/modules/conversations/application/service.py`, `backend/app/modules/conversations/api/schemas.py`, and `backend/app/modules/conversations/api/router.py` (injecting `realtime_broker` into `list_conversations`, `get_conversation`, and `search_combined`), implement presence broadcast hooks (`on_user_connected`, `on_user_disconnected` wired to broker offline callback, `on_block_state_changed`) in `backend/app/modules/messaging/application/realtime_lifecycle.py`, and notify `BlockPresenceNotifier` on block/unblock in `backend/app/modules/blocking/application/service.py` and `backend/app/modules/blocking/api/router.py` (depends on T025; covers FR-001, FR-014, FR-015, FR-016, FR-017, FR-023, INV-1, INV-2, INV-3, INV-9)
- [X] T027 [P] [US3] [RED] Write failing unit tests for shared `formatRelativeDateTime` and `formatLastSeenLabel` (`"Last seen Today, HH:MM"`, `"Last seen Yesterday, HH:MM"`, `"Last seen 21 December 2026, HH:MM"`, 24-hour `h23`) and DM header 3-line stack (`display_name`, `"Online"` / `"Last seen ..."` collapsing when blocked or `last_seen_at === null`, `@username`, and zero presence in group headers or sidebar rows) in `frontend/tests/unit/date-format-presence.test.ts` (depends on T014; covers FR-014, FR-015, FR-016, FR-017, FR-024, INV-2, INV-3, INV-9, SC-005, A-002)
- [X] T028 [US3] [GREEN] Add `formatLastSeenLabel` (delegating to shared `formatRelativeDateTime`) in `frontend/src/features/messaging/date-format.ts`, map `partnerPresence` in `frontend/src/features/conversations/api.ts`, and update the 3-line DM header stack in `frontend/src/features/shell/components/ConversationPanel.tsx` and `frontend/src/features/shell/AppShell.tsx` (depends on T024, T027; covers FR-014, FR-015, FR-016, FR-017, FR-024, INV-2, INV-3, INV-9, SC-005)

**Checkpoint**: User Story 3 (`US-14`) is complete and independently verifiable alongside `US1` and `US2`.

---

## Phase 6: User Story 4 - See live typing indicators in direct messages and groups (`US-36`, Priority: P3)

**GitHub Issue**: [#163](https://github.com/Valentino-Carmona/RealTimeChat/issues/163)

**Goal**: Deliver ephemeral live typing indicators inside open direct messages and groups with dual placement (header subtitle replacement + non-yanking bottom ephemeral bubble), 1/2/3+ group formatting, prompt clearance on pause/clear/send/departure/disconnect, and bidirectional suppression in blocked DMs.

**Independent Test**: Type in an unblocked DM verifying live `"[Name] is typing..."` in both header Line 2 and bottom bubble (excluding self across tabs) and prompt clearance on send/clear/pause; verify blocked DMs show zero typing indicators; type with 1, 2, and 3 members in a group verifying exact formatting, scroll stability when scrolled up, and immediate clearance when a typer leaves or is removed.

- [X] T029 [US4] [RED] Write failing integration tests for WS `typing_start` / `typing_stop` frames (unblocked DM live `typing_updated`, group 1/2/3+ deterministic ordering, prompt clearance on `typing_stop`, `send_message`, `leave_group`, `remove_group_member`, WS disconnect, and TTL auto-expiry, bidirectional silent suppression in blocked DMs including mid-typing block, departed group member silent rejection, `15/10s` typing throttle without socket close, and live `display_name` propagation) in `backend/tests/integration/test_presence_typing_and_receipts.py` (depends on T012, T026; covers FR-001, FR-018, FR-019, FR-020, FR-021, FR-022, FR-024, INV-1, INV-3, INV-5, SC-001, SC-002, A-001, A-003, A-007)
- [X] T030 [US4] [GREEN] Handle `typing_start` / `typing_stop` client frames with `TYPING_SIGNAL_USER_RULE` and `MAX_CLIENT_FRAMES_PER_WINDOW = 40` in `backend/app/modules/realtime/api/router.py`, implement `on_typing_signal` and clear-typing helpers in `backend/app/modules/messaging/application/realtime_lifecycle.py`, and invoke clear-typing on `send_message` in `backend/app/modules/messaging/application/service.py` and via `ConversationReceiptHook` on `leave_group` / `remove_group_member` in `backend/app/modules/conversations/application/service.py` and `backend/app/modules/conversations/api/router.py` (depends on T029; covers FR-001, FR-018, FR-019, FR-020, FR-021, FR-022, FR-024, INV-1, INV-3, INV-5)
- [X] T031 [P] [US4] [RED] Write failing unit tests for `formatTypingLabel` (`"[Name] is typing..."`, `"[Name 1] and [Name 2] are typing..."`, `"Several people are typing..."`), `TypingIndicatorBubble` (DM animated dots + accessible label, group text + dots, reduced-motion, non-yanking visibility when scrolled up), `useTypingEmitter` (`2.5s` refresh throttle, `3.5s` pause stop, empty-draft stop, send/unmount stop), and dual header-subtitle replacement in `frontend/tests/unit/typing-indicator-bubble.test.tsx` (depends on T014; covers FR-018, FR-019, FR-020, FR-022, FR-024, INV-5, INV-9, SC-005)
- [X] T032 [US4] [GREEN] Add `formatTypingLabel` in `frontend/src/features/messaging/date-format.ts`, implement `useTypingEmitter` in `frontend/src/features/messaging/use-typing-emitter.ts` and `TypingIndicatorBubble` in `frontend/src/features/messaging/components/TypingIndicatorBubble.tsx`, and wire dual placement and composer emission in `frontend/src/features/messaging/components/MessageComposer.tsx`, `frontend/src/features/messaging/components/MessageFeed.tsx`, `frontend/src/features/shell/components/ConversationPanel.tsx`, and `frontend/src/features/shell/AppShell.tsx` (depends on T028, T031; covers FR-018, FR-019, FR-020, FR-021, FR-022, FR-024, INV-5, INV-9, SC-005)

**Checkpoint**: All four user stories (`US1`–`US4`) are independently functional and verified at unit and integration levels.

---

## Phase 7: Polish, End-to-End Verification & Cross-Cutting Concerns

**GitHub Issue**: [#164](https://github.com/Valentino-Carmona/RealTimeChat/issues/164)

**Purpose**: Verify full cross-story journeys (`V-01`–`V-08`), `320px` responsive WCAG 2.2 AA compliance, and all repository CI quality gates from `quickstart.md`.

- [X] T033 [RED] Write failing Playwright E2E suite covering `V-01`–`V-08` (DM offline-hold & live receipts, group partial read & departure recalculation & solo boundary, permanent `"Message details"` drawer & live updates, DM 3-line header & multi-session `Online`/`Last seen`, dual-placement DM/group typing & scroll stability, bidirectional block suppression & blocked-send `Sent` isolation, shared-group block continuity, rate limits, `320px` zero overflow, WCAG 2.2 AA, and `Escape` isolation) in `frontend/tests/e2e/presence-typing-and-receipts.spec.ts` (depends on T018, T024, T028, T032; covers SC-001, SC-002, SC-003, SC-004, SC-005, SC-006)
- [X] T034 [GREEN] Resolve any cross-layer integration issues exposed by `T033` and verify all `V-01`–`V-08` journeys pass in `frontend/tests/e2e/presence-typing-and-receipts.spec.ts` with zero regressions across `001`–`009` suites (depends on T033; covers SC-001, SC-002, SC-003, SC-004, SC-005, SC-006)
- [X] T035 Execute full `quickstart.md` validation and blocking CI parity commands (`alembic upgrade head && alembic downgrade -1 && alembic upgrade head`, `ruff check .`, `ruff format --check .`, `mypy --strict app tests`, `pytest --cov=app`, `npm run lint`, `npm run typecheck`, `npm run test:coverage`, and full Playwright E2E suite) confirming 100% pass with zero skipped assertions (depends on T034; covers FR-024, INV-9, SC-001, SC-002, SC-003, SC-004, SC-005, SC-006)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup, `T001`–`T004`)**: No dependencies — start immediately. `T002`, `T003`, `T004` run in parallel with `T001`.
- **Phase 2 (Foundational, `T005`–`T014`)**: Depends on Phase 1 (`T005` waits on `T001`); BLOCKS all User Stories (`Phase 3`–`Phase 6`).
- **Phase 3 (`US1` / `US-37`, P1 MVP, `T015`–`T018`)**: Starts immediately after Phase 2. Establishes DM receipt persistence and `realtime_lifecycle.py` wiring.
- **Phase 4 (`US2` / `US-38`, P1, `T019`–`T024`)**: Backend (`T019`–`T020`) builds on `T016`'s receipt repository/service seams; frontend (`T021`–`T024`) can run in parallel as soon as `T014` is green.
- **Phase 5 (`US3` / `US-14`, P2, `T025`–`T028`)**: Backend (`T025`–`T026`) extends `realtime_lifecycle.py` (`T016`) and `InMemoryRealtimeBroker` (`T010`); frontend (`T027`–`T028`) can start immediately after `T014`.
- **Phase 6 (`US4` / `US-36`, P3, `T029`–`T032`)**: Backend (`T029`–`T030`) wires `InMemoryTypingTracker` (`T012`) into `realtime_lifecycle.py` (`T026`) and `realtime/api/router.py`; frontend (`T031`–`T032`) integrates into `ConversationPanel.tsx` after `T028`.
- **Phase 7 (Polish & E2E, `T033`–`T035`)**: Depends on completion of `US1`–`US4`.

### Within Every Phase & User Story

- Strict TDD: every `[RED]` task runs and fails before its paired `[GREEN]` task starts.
- Backend layers follow `models/entities -> repository -> service/lifecycle -> API/WS router`.
- Frontend layers follow `types/store/formatters -> unit-tested components -> AppShell/ConversationPanel wiring`.

---

## Parallel Opportunities

- **Phase 1**: Run `T002`, `T003`, `T004` in parallel while authoring `T001`.
- **Phase 2**: Run `[RED]` tasks `T007`, `T009`, `T011`, `T013` in parallel on distinct test files, then advance each paired `[GREEN]` task (`T008`, `T010`, `T012`, `T014`) independently.
- **Phase 3 (`US1`)**: Run `T017` (`MessageReceiptIndicator` unit tests) in parallel with `T015`–`T016` (backend DM receipts).
- **Phase 4 (`US2`)**: Run `T021` (`MessageActionMenu` tests) and `T023` (`MessageDetailsDrawer` tests) in parallel with `T019`–`T020` (backend group receipts & details endpoint).
- **Phase 5 (`US3`)**: Run `T027` (`date-format-presence` unit tests) in parallel with `T025`–`T026` (backend presence).
- **Phase 6 (`US4`)**: Run `T031` (`typing-indicator-bubble` unit tests) in parallel with `T029`–`T030` (backend typing WS frames).

---

## Implementation Strategy

### MVP First (`US1` — Direct Message Receipts)

1. Complete Phase 1 (`T001`–`T004`) and Phase 2 (`T005`–`T014`).
2. Complete Phase 3 (`T015`–`T018`) and validate the `US1` checkpoint independently (offline `Sent` hold, live `Delivered`/`Read`, blocked-send `Sent` isolation, WhatsApp check icons + accessible labels).

### Incremental Delivery

1. Deliver **Phase 4 (`US2`)** — Group `Sent -> Delivered -> Read`, departure/removal recalculation, and permanent `"Message details"` drawer.
2. Deliver **Phase 5 (`US3`)** — 3-line DM header (`display_name`, `"Online"` / `"Last seen ..."`, `@username`), multi-session presence, and discreet bidirectional block suppression.
3. Deliver **Phase 6 (`US4`)** — Dual-placement live typing indicators in DMs and groups with prompt clearance and block suppression.
4. Close with **Phase 7 (`T033`–`T035`)** — Full Playwright E2E `V-01`–`V-08` and all `quickstart.md` CI parity gates.


---

## Phase 8: Convergence

**GitHub Issue**: [#172](https://github.com/Valentino-Carmona/RealTimeChat/issues/172)

- [X] T036 Populate live `partner_presence` on `ConversationSnapshotPayload` in `MessagingService.send_message` (and preserve cached presence when omitted in `frontend/src/features/realtime/event-handlers.ts`) with regression tests so sending or receiving a DM does not clear DM header presence or suppress typing indicators per FR-014, FR-015, FR-018, contracts/websocket-protocol.md §1 (partial)
- [ ] T037 Exclude blocked DMs (`is_blocked_between`) from DM delivery catch-up (`record_delivery_catchup_for_user`) and DM read receipt updates (`record_read_for_conversation`) in `backend/app/modules/messaging/infrastructure/repository.py` with integration tests per data-model.md §2.1, contracts/rest-api.md §2 (partial)
