# Tasks: Realtime Sidebar and Navigation

**Input**: Design documents from `/specs/004-realtime-sidebar-and-navigation/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/rest-api.md`, `contracts/websocket-protocol.md`, `contracts/ui-routes.md`, `quickstart.md`

**Tests**: Strict TDD is mandatory across all foundational and user-story units. Every verifiable unit is authored as a `[RED]` task (confirmed failing before implementation) paired with an immediately dependent `[GREEN]` task (minimal code turning the suite green without regressing existing tests).

**Organization**: Tasks are grouped by exact `## Phase N: ...` headings (`Phase 1` Setup, `Phase 2` Foundational, `Phase 3`–`Phase 7` User Stories ordered `P1 → P2 → P3`, and `Phase 8` Polish & Cross-Cutting Concerns). Zero new dependencies and zero external services are introduced.

## Format: `[ID] [P?] [Story?] [RED|GREEN?] Description with exact file path`

- **[P]**: Can run in parallel (distinct files, no pending dependencies; never on a `[GREEN]` task relative to its own `[RED]` task)
- **[Story]**: User story label (`[US1]`=`US-35`, `[US2]`=`US-24`, `[US3]`=`US-25`, `[US4]`=`US-26`, `[US5]`=`US-27`) used strictly inside Phases 3–7
- **[RED]** / **[GREEN]**: Strict test-first pair markers

## Path Conventions

- Backend modular monolith: `backend/app/`, `backend/alembic/`, `backend/tests/`
- Frontend SPA: `frontend/src/`, `frontend/tests/`

---

## Phase 1: Setup (Shared Structure & Rate-Limit Definitions)
**GitHub Issue**: [#53](https://github.com/Valentino-Carmona/RealTimeChat/issues/53)

**Purpose**: Create the new `realtime` module skeletons and shared configuration constants required before foundational TDD units begin.

- [X] T001 Create backend `realtime` module package structure (`__init__.py`, `domain/__init__.py`, `infrastructure/__init__.py`, `api/__init__.py`) under `backend/app/modules/realtime/` (covers Constitution Principle V)
- [X] T002 [P] Create frontend `v: 1` WebSocket event union types (active events `connected`, `pong`, `message_created`, `read_state_updated` plus extensible seam events `message_edited`, `message_deleted`, `group_updated`) in `frontend/src/features/realtime/types.ts` (covers FR-004, FR-005, INV-7, R-03)
- [X] T003 [P] Add `WS_TICKET_USER_RULE` (`30/60s`), `SIDEBAR_SEARCH_USER_RULE` (`30/60s`), and `CONVERSATION_READ_USER_RULE` (`60/10s`) to `backend/app/core/rate_limit.py` (covers FR-032, INV-8, R-12, A-010)
- [X] T004 [P] Add semantic WCAG 2.2 AA tokens for unread badges, `"Unread messages"` divider, and `"Jump to latest"` button (light and dark modes, `>= 4.5:1` contrast) in `frontend/src/index.css` (covers FR-031, INV-8)

---

## Phase 2: Foundational (Blocking Prerequisites)
**GitHub Issue**: [#54](https://github.com/Valentino-Carmona/RealTimeChat/issues/54)

**Purpose**: Database migration `0004`, `RealtimeBroker` port and in-memory adapter, single-use WS ticket store, keyset/preview domain primitives, and `app.state` wiring.

**⚠️ CRITICAL**: No user story phase begins until this phase is complete.

### In-Memory Ticket Store & `v: 1` Events

- [X] T005 [RED] Write failing unit tests for `InMemoryWsTicketStore` (256-bit CSPRNG, SHA-256 hash storage, 30s TTL expiry, single-use atomic `consume`, bounded `10,000` FIFO eviction, unknown/reused rejection) in `backend/tests/unit/test_ws_ticket_store.py` (covers FR-001, INV-1, R-01)
- [X] T006 [GREEN] Implement `InMemoryWsTicketStore` and `WsTicketRecord` to pass T005 in `backend/app/modules/realtime/infrastructure/ticket_store.py` (depends on T001, T005; covers FR-001, INV-1, R-01)
- [X] T007 [P] [RED] Write failing unit tests for `v: 1` `EventEnvelope` serialization and payload schemas (`connected`, `pong`, `message_created`, `read_state_updated`, and extensible seams `message_edited`, `message_deleted`, `group_updated`) in `backend/tests/unit/test_realtime_events.py` (covers FR-003, FR-004, FR-005, INV-2, INV-7, R-03)
- [X] T008 [GREEN] Implement `EventEnvelope` and active/seam event dataclasses in `backend/app/modules/realtime/domain/events.py` and `RealtimeBroker` protocol in `backend/app/modules/realtime/domain/ports.py` to pass T007 (depends on T001, T007; covers FR-003, FR-004, FR-005, INV-2, INV-7, R-02, R-03)

### `InMemoryRealtimeBroker` & Acyclic `SessionDisconnector` Port

- [X] T009 [RED] Write failing unit tests for `InMemoryRealtimeBroker` (multi-tab per-user publish, participant isolation, `disconnect_sessions`, `disconnect_user`, `update_session_expiry`, per-send `session_expires_at` drop, `5.0s` send timeout eviction) in `backend/tests/unit/test_realtime_broker.py` (depends on T008; covers FR-001, FR-002, FR-003, INV-1, INV-2, R-02)
- [X] T010 [GREEN] Add `SessionDisconnector` protocol in `backend/app/modules/accounts/domain/ports.py` and implement `InMemoryRealtimeBroker` in `backend/app/modules/realtime/infrastructure/in_memory_broker.py` to pass T009 (depends on T009; covers FR-001, FR-002, FR-003, INV-1, INV-2, R-02)

### Sidebar Keyset Cursor, Preview Formatter & Migration `0004`

- [X] T011 [P] [RED] Write failing unit tests for sidebar keyset cursor codec (`(effective_activity_at, id)` round-trip, malformed cursor rejection `422`) and `format_message_preview` (collapse `\r\n`/`\r`/`\n` to single spaces, preserve internal spaces, truncate `200` Unicode code points with `"…"`, empty/`None` handling) in `backend/tests/unit/test_sidebar_cursor_and_preview.py` (covers FR-007, FR-009, FR-010, INV-3, R-05, R-06, A-003, A-006)
- [X] T012 [GREEN] Implement sidebar keyset cursor codec in `backend/app/modules/conversations/application/cursor.py` and extend domain entities (`SidebarFilter`, `ConversationSummary` with backward-compatible defaults or update `backend/tests/unit/test_conversations_and_messaging_services.py:26-33`, `CombinedSearchResult`, `ReadStateResult`, `format_message_preview`) in `backend/app/modules/conversations/domain/entities.py` to pass T011 (depends on T011; covers FR-007, FR-009, FR-010, INV-3, R-05, R-06)
- [X] T013 [RED] Write failing PostgreSQL integration test verifying Alembic migration `0004` (`conversation_members.last_read_seq` non-negative check, `last_read_at` pairing check, `idx_conversations_effective_activity`, `idx_messages_conversation_seq_sender`, and reversible downgrade/upgrade) in `backend/tests/integration/test_migration_0004.py` (covers FR-007, FR-012, FR-023, INV-3, INV-6, R-04, R-06)
- [X] T014 [GREEN] Create Alembic migration `backend/alembic/versions/0004_realtime_sidebar_and_read_state.py` and update ORM models in `backend/app/modules/conversations/infrastructure/models.py` and `backend/app/modules/messaging/infrastructure/models.py` to pass T013 (depends on T013; covers FR-007, FR-012, FR-023, INV-3, INV-6, R-04, R-06)

### Dependency Wiring (`app.state` & Security Headers)

- [X] T015 [RED] Write failing integration test verifying `app.state.realtime_broker`, `app.state.ws_ticket_store`, and `Cache-Control: no-store` / `Pragma: no-cache` on `/api/v1/search` and `/api/v1/auth/ws-ticket` in `backend/tests/integration/test_app_bootstrap.py` (depends on T006, T010; covers FR-001, INV-1, R-01, R-02)
- [X] T016 [GREEN] Instantiate `InMemoryRealtimeBroker` and `InMemoryWsTicketStore` on `app.state`, add `"/api/v1/search"` to `_NO_STORE_PREFIXES` in `backend/app/main.py`, and add `get_realtime_broker` / `get_session_disconnector` / `get_ws_ticket_store` dependencies in `backend/app/modules/accounts/api/dependencies.py` to pass T015 (depends on T015; covers FR-001, INV-1, R-01, R-02)

**Checkpoint**: Foundational database schema, broker, ticket store, event contracts, cursor/preview primitives, and `app.state` wiring are green. User story phases can now execute.

---

## Phase 3: User Story 1 - Receive live updates without reloading (Priority: P1) - MVP
**GitHub Issue**: [#55](https://github.com/Valentino-Carmona/RealTimeChat/issues/55)

**Goal**: Deliver instant WebSocket message push across all active sessions/tabs of authorized participants, immediate revocation/termination (`4401`), CSWSH `Origin` validation (`4403`), transparent backoff reconnection with quiet refresh, and verified seam contracts for `007`–`009`. *(Source: `US-35`, 5 SP)*

**Independent Test**: Sign in as User A and User B (plus a second tab for User B), send a DM (including 0→1 reveal) verifying instantaneous arrival and sidebar reorder across all active tabs without reload; verify invalid/reused tickets and disallowed `Origin` are rejected; verify logout/password-reset immediately closes sockets (`4401`, zero post-revocation events); verify transparent reconnect quietly refreshes sidebar and active conversation; verify `message_edited`, `message_deleted`, and `group_updated` seam contracts via `pytest`/`Vitest`.

### Backend: WS Ticket, Handshake, Revocation & Live Publish

- [X] T017 [US1] [RED] Write failing integration tests using a loop-isolated Starlette `TestClient.websocket_connect` or loopback `uvicorn` fixture (because `conftest.py`'s `httpx.AsyncClient(ASGITransport)` lacks WebSocket support) for `POST /api/v1/auth/ws-ticket` (401 unauth, `30/60s` rate limit, `no-store`) and `WS /api/v1/ws` (valid handshake emits `connected`, `ping`→`pong`, invalid/expired/reused ticket closes `4401`, mismatched/prod-missing `Origin` closes `4403`, revoked session between ticket and upgrade closes `4401`, DB connection released post-handshake) in `backend/tests/integration/test_realtime_ws.py` (covers FR-001, FR-002, INV-1, SC-002, R-01, R-03)
- [X] T018 [US1] [GREEN] Implement `POST /api/v1/auth/ws-ticket` and `WS /api/v1/ws` in `backend/app/modules/realtime/api/router.py` and mount `realtime_router` in `backend/app/main.py` to pass T017 (depends on T003, T006, T010, T016, T017; covers FR-001, FR-002, INV-1, R-01, R-03)
- [X] T019 [US1] [RED] Write failing integration tests confirming `POST /api/v1/auth/logout`, `POST /api/v1/auth/refresh` (token reuse), and `POST /api/v1/auth/password-recovery/confirm` immediately close affected WebSockets (`4401`, `post_revocation_events == 0`) and successful `refresh` updates tracked `session_expires_at` in `backend/tests/integration/test_realtime_ws.py` (depends on T018; covers FR-002, INV-1, SC-002, Edge Case: revoked/expired session)
- [X] T020 [US1] [GREEN] Wire optional `session_disconnector` calls into `AccountsService` (`logout`, `refresh`, `confirm_password_recovery`) in `backend/app/modules/accounts/application/service.py` and pass dependency in `backend/app/modules/accounts/api/router.py` to pass T019 (depends on T019; covers FR-002, INV-1, R-02)
- [X] T021 [US1] [RED] Write failing integration tests verifying `POST /api/v1/conversations/{id}/messages` publishes targeted `message_created` (incl. 0→1 DM reveal to recipient, multi-tab sender/recipient delivery, zero non-participant leakage, zero message body in structured JSON logs) and seam event dispatch (`message_edited`, `message_deleted`, `group_updated`) through `InMemoryRealtimeBroker` in `backend/tests/integration/test_realtime_ws.py` (depends on T018; covers FR-003, FR-004, FR-005, FR-033, INV-1, INV-2, INV-7, SC-001, SC-007)
- [X] T022 [US1] [GREEN] Add `get_participant_summaries_for_message` helper in `backend/app/modules/conversations/infrastructure/repository.py` (and service wrapper in `backend/app/modules/conversations/application/service.py`) and publish targeted per-viewer `message_created` events post-commit from `MessagingService.send_message` in `backend/app/modules/messaging/application/service.py` (passing `realtime_broker` in `backend/app/modules/messaging/api/router.py`) to pass T021 (depends on T012, T014, T021; covers FR-003, FR-033, INV-2, INV-7, R-02, R-03)

### Frontend: Pure Event Handlers & WebSocket Sync Lifecycle

- [X] T023 [P] [US1] [RED] Write failing unit tests for pure TanStack Query cache-update and seam reducers (`message_created` deduplication + top reorder + live `Unread` insert, `read_state_updated` multi-tab clear, `message_edited`, `message_deleted` quoted-preview update, `group_updated` rename/system-notice/read-only seam, unknown event/version safely ignored) in `frontend/tests/unit/realtime-event-handlers.test.ts` (covers FR-003, FR-004, FR-005, FR-008, FR-012, FR-015, INV-2, INV-7, SC-001, SC-007)
- [X] T024 [US1] [GREEN] Implement pure cache-update and cross-sprint seam reducers in `frontend/src/features/realtime/event-handlers.ts` to pass T023 (depends on T002, T023; covers FR-003, FR-004, FR-005, FR-008, FR-012, FR-015, INV-2, INV-7)
- [X] T025 [US1] [RED] Write failing unit tests for `useRealtimeSync` (ticket fetch via `POST /api/v1/auth/ws-ticket`, no JWT in WS URL, `30s` `ping` heartbeat, bounded exponential backoff `500ms..15s` with jitter, quiet refetch of `["conversations"]` + active `["messages", id]` on reconnect, `4401` single-flight refresh or sign-out redirect, `1000` clean close on unmount/logout, no offline banner) in `frontend/tests/unit/use-realtime-sync.test.tsx` (depends on T024; covers FR-001, FR-002, FR-006, INV-1, INV-2, SC-002, R-03)
- [X] T026 [US1] [GREEN] Implement `useRealtimeSync` hook in `frontend/src/features/realtime/use-realtime-sync.ts` and mount/teardown a `RealtimeProvider` wrapper inside `<Route element={<AuthGuard />}>` (`AuthGuard` defined in `frontend/src/app/guards.tsx`) in `frontend/src/app/router.tsx` and sign-out path in `frontend/src/app/App.tsx` (no extra event-bus coupling; `MessageFeed` derives new bottom arrivals from `items` growth per `contracts/websocket-protocol.md` §5.3) to pass T025 (depends on T025; covers FR-001, FR-002, FR-006, INV-1, INV-2, R-03)

**Checkpoint**: User Story 1 (`US-35`) MVP works end-to-end — live DMs arrive across tabs/devices without reload, sessions revoke cleanly, transient drops recover quietly, and `007`–`009` event seams are verified.

---

## Phase 4: User Story 2 - View and track conversations in the unified live-sorted sidebar (Priority: P1)
**GitHub Issue**: [#56](https://github.com/Valentino-Carmona/RealTimeChat/issues/56)

**Goal**: Deliver the unified activity-sorted sidebar with deterministic tie-breaking, keyset pagination, single-line previews (`"You: "` for own DM messages, empty for 0-message/cleared DMs), 24-hour local timestamps, `"99+"`-capped unread badges with exact assistive count, and monotonic read-cursor clearing across tabs. *(Source: `US-24`, 3 SP)*

**Independent Test**: Seed multiple DMs (distinct timestamps, tied timestamps, 0-message DM, multi-line body, `100` unread, `>50` total DMs); verify DESC `effective_activity_at` + `id ASC` tie-breaking, row summary accuracy, `"99+"` badge + exact `aria-label`, on-demand pagination, multi-tab badge clearing on read, and `005` cleared-DM empty-preview seam.

### Backend: Extended Unified Sidebar Listing, Detail & Read-Cursor Endpoint

- [X] T027 [US2] [RED] Write failing integration tests for extended `GET /api/v1/conversations` (DESC `effective_activity_at`, deterministic `id ASC` tie-break, keyset `cursor` pagination with `has_more`/`next_cursor`, `limit=50`, `last_message_preview` newline collapse & `200`-char truncation, `last_message_sender_id`, `unread_count` non-negative excluding own messages, `first_unread_seq`, 0-message DM continuity), extended `GET /api/v1/conversations/{id}`, and update `backend/tests/integration/test_conversations.py` line 100 (additive `has_more`/`next_cursor`) plus lines 265 (`test_list_dms_deterministic_order_and_live_display_name_edit`) and 488–492 (`test_list_conversations_enforces_limit_cap_and_deterministic_order`) for `effective_activity_at DESC, id ASC` in `backend/tests/integration/test_sidebar_search_and_read.py` (covers FR-007, FR-009, FR-010, FR-012, INV-3, INV-6, SC-003, R-04, R-05, R-06, Edge Case: tied timestamps)
- [X] T028 [US2] [GREEN] Implement keyset-paginated unified sidebar query (`LATERAL` preview + `unread_count`/`first_unread_seq` aggregate) in `backend/app/modules/conversations/infrastructure/repository.py`, service methods in `backend/app/modules/conversations/application/service.py`, and additive DTOs/routes (introducing `DEFAULT_SIDEBAR_PAGE_SIZE = 50` while keeping `MAX_VISIBLE_DMS_LIMIT = 100`) in `backend/app/modules/conversations/api/schemas.py` and `backend/app/modules/conversations/api/router.py` to pass T027 (depends on T012, T014, T027; covers FR-007, FR-009, FR-010, FR-012, INV-3, INV-6, R-04, R-05, R-06)
- [X] T029 [US2] [RED] Write failing integration tests for `POST /api/v1/conversations/{id}/read` (monotonic advance, clamping oversized `last_read_seq` to max `seq`, 0-message no-op, concurrent out-of-order safety, participant-only `404 conversation_unavailable`, `60/10s` `429` rate limit, emits `read_state_updated` to viewer's active tabs strictly when advancing) in `backend/tests/integration/test_sidebar_search_and_read.py` (depends on T028; covers FR-001, FR-012, FR-032, INV-1, INV-2, INV-6, INV-8, R-04, R-12)
- [X] T030 [US2] [GREEN] Implement atomic `mark_conversation_read` in `backend/app/modules/conversations/infrastructure/repository.py`, publish `read_state_updated` in `backend/app/modules/conversations/application/service.py`, and expose `POST /api/v1/conversations/{conversation_id}/read` in `backend/app/modules/conversations/api/router.py` (passing `realtime_broker` and `rate_limiter`) to pass T029 (depends on T003, T029; covers FR-001, FR-012, FR-032, INV-1, INV-2, INV-6, INV-8, R-04, R-12)

### Frontend: 24h Formatting, Paginated Queries & Rich Sidebar Rows

- [X] T031 [P] [US2] [RED] Write failing unit tests for `formatSidebarActivityTime` (local today `HH:MM` 24-hour `h23`, local `"Yesterday"`, older `"21 December 2026"`) in `frontend/tests/unit/date-format.test.ts` (covers FR-009, A-011, R-13)
- [X] T032 [US2] [GREEN] Implement `formatSidebarActivityTime` reusing existing `Intl.DateTimeFormat` (`h23`) helpers in `frontend/src/features/messaging/date-format.ts` to pass T031 (depends on T031; covers FR-009, A-011, R-13)
- [X] T033 [P] [US2] [RED] Write failing unit tests for `ShellSidebar` rich row anatomy (title preserving consecutive internal spaces, `"You: "` prefix strictly for own latest DM message, empty preview for 0-message and `005` cleared-DM seam, 24h activity time, unread badge hidden at `0`, exact `1..99`, visual `"99+"` at `>=100` with exact `aria-label`, `"Load more conversations"` sentinel/fallback, `320px` truncation, `min-h-11` targets) and `display_name` update propagation in `frontend/tests/unit/shell-sidebar-rows.test.tsx` (covers FR-007, FR-009, FR-010, FR-011, FR-029, FR-031, INV-3, INV-6, INV-7, INV-8, SC-003, SC-007)
- [X] T034 [US2] [GREEN] Extend `frontend/src/features/conversations/types.ts`, `frontend/src/features/conversations/api.ts` (`useConversationsInfiniteQuery`, `useOpenDm` activity-sorted `InfiniteData` upsert, `useMarkConversationRead`), `frontend/src/features/messaging/api.ts` (`useSendMessage` cache update for `InfiniteData<ConversationListResponse>` across cached filters), `frontend/src/features/shell/conversation-data.tsx` (optional additive summary fields), and upgrade `frontend/src/features/shell/components/ShellSidebar.tsx` + `frontend/src/app/router.tsx` to pass T033 (depends on T028, T030, T032, T033; covers FR-007, FR-009, FR-010, FR-011, FR-029, FR-031, INV-3, INV-6, INV-7, INV-8)

**Checkpoint**: User Story 2 (`US-24`) works independently — unified activity-sorted sidebar shows accurate previews (`"You: "`), 24h timestamps, `"99+"` badges with exact assistive count, on-demand pagination, and live multi-tab badge clearing.

---

## Phase 5: User Story 3 - Filter conversations in the sidebar (Priority: P2)
**GitHub Issue**: [#57](https://github.com/Valentino-Carmona/RealTimeChat/issues/57)

**Goal**: Add live quick filters (`All`, `Direct messages`, `Groups`, `Unread`) querying the viewer's full authorized conversation set with honest empty states, live `Unread` updates, and exact reset lifecycle. *(Source: `US-25`, 2 SP)*

**Independent Test**: With mixed read/unread DMs (including unread DM beyond page 1), toggle across all 4 filters verifying server-filtered results, live `Unread` add/remove across tabs, honest empty `Groups` state (zero synthetic groups), `"You're all caught up"` on empty `Unread`, populated `Groups` seam test, and reset to `All` on full reload and `/settings` → `"Back to app"`.

### Backend: Full-Set Quick Filter Query Parameter

- [X] T035 [US3] [RED] Write failing integration tests for `GET /api/v1/conversations?filter=all|dm|groups|unread` (strict filtering over full authorized set incl. unread row beyond page 1, `groups` returning empty page with zero synthetic rows, DESC activity ordering preserved, invalid `filter` returning `422`) in `backend/tests/integration/test_sidebar_search_and_read.py` (depends on T028; covers FR-013, FR-014, FR-016, FR-033, INV-4, INV-7, SC-004, R-06)
- [X] T036 [US3] [GREEN] Implement SQL `filter` predicate (`all`, `dm`, `groups`, `unread`) in `backend/app/modules/conversations/infrastructure/repository.py`, service layer in `backend/app/modules/conversations/application/service.py`, and query parameter validation in `backend/app/modules/conversations/api/router.py` to pass T035 (depends on T035; covers FR-013, FR-014, FR-016, INV-4, INV-7, R-06)

### Frontend: `SidebarFilterTabs`, Empty States & Reset Lifecycle

- [X] T037 [P] [US3] [RED] Write failing unit tests for `SidebarFilterTabs` (exact labels `"All"`, `"Direct messages"`, `"Groups"`, `"Unread"`, `aria-pressed`, `min-h-11` targets, `320px` safe layout), tailored empty states (`"No conversations yet"`, `"No direct messages yet"`, `"No groups yet"`, `"You're all caught up"`, verifying `<h1>` on mobile when `ShellSidebar` is `<main>` and `<h2>` on desktop inside `<aside>` per `002` single-`<h1>` rule), populated `Groups` seam rendering, and `AppShell` filter lifecycle (preserved across switching/mobile Back, reset on remount/`"Back to app"`) in `frontend/tests/unit/sidebar-filter-tabs.test.tsx` (covers FR-013, FR-014, FR-015, FR-016, FR-030, FR-031, FR-033, INV-4, INV-7, INV-8, SC-004, SC-007)
- [X] T038 [US3] [GREEN] Create `frontend/src/features/conversations/components/SidebarFilterTabs.tsx` and integrate filter state + empty states into `frontend/src/features/shell/components/ShellSidebar.tsx`, `frontend/src/features/shell/AppShell.tsx`, and `frontend/src/app/router.tsx` (parameterized `useConversationsInfiniteQuery(activeFilter)`) to pass T037 (depends on T034, T036, T037; covers FR-013, FR-014, FR-015, FR-016, FR-030, FR-031, FR-033, INV-4, INV-7, INV-8, R-08)

**Checkpoint**: User Story 3 (`US-25`) works independently — all 4 quick filters operate over the full authorized conversation set, update `Unread` live across tabs, display honest empty states, and reset to `All` on reload or `"Back to app"`.

---

## Phase 6: User Story 4 - Search existing conversations and registered users from the sidebar (Priority: P2)
**GitHub Issue**: [#58](https://github.com/Valentino-Carmona/RealTimeChat/issues/58)

**Goal**: Replace `003`'s directory-only input with a single combined sidebar search bar returning labeled, deduplicated `"Conversations"` and `"People"` sections, zero global message-body matches, `Escape` override on non-empty input, rate-limit handling, and exact prior-filter restoration on clear. *(Source: `US-26`, 3 SP)*

**Independent Test**: With existing DM partner `"Diana"`, empty DM opened solely by partner `"Eve"`, and directory user `"Derek"`, verify `"d"`/`"@d"`/`"%_"`/self-only/message-body queries return deduplicated sections, omit empty sections, exclude self and body matches, restore active **Groups** filter on clear/empty/lone-`@`, leave both search text and active conversation unchanged on `Escape`, and show neutral `429` notice without losing input.

### Backend: Combined Deduplicated Search Endpoint

- [X] T039 [US4] [RED] Write failing integration tests for `GET /api/v1/search?q=...` (401 unauth, `Cache-Control: no-store`, empty/whitespace/lone-`@` returning empty arrays, `\x00` `422`, literal `%`/`_`/`\`, `@` username-only, case-insensitive, cap `20` per section, existing visible DM deduplicated strictly into `conversations`, empty 0-message DM opened solely by partner keeping initiator in `users`, self excluded, zero message-body matches, `30/60s` `429` rate limit, `003` `GET /api/v1/users/search` untouched) in `backend/tests/integration/test_sidebar_search_and_read.py` (depends on T028; covers FR-001, FR-017, FR-018, FR-019, FR-020, FR-022, FR-029, FR-032, INV-1, INV-5, INV-8, SC-005, R-07, R-12)
- [X] T040 [US4] [GREEN] Implement `search_combined` in `backend/app/modules/conversations/infrastructure/repository.py` and `backend/app/modules/conversations/application/service.py`, add `CombinedSearchResponse` in `backend/app/modules/conversations/api/schemas.py`, and define `search_router` (`APIRouter(prefix="/api/v1", tags=["search"])`, exposing `GET /api/v1/search`) in `backend/app/modules/conversations/api/router.py` mounted in `backend/app/main.py` to pass T039 (depends on T003, T016, T039; covers FR-001, FR-017, FR-018, FR-019, FR-020, FR-022, FR-029, FR-032, INV-1, INV-5, INV-8, R-07)

### Frontend: `CombinedSidebarSearch` & `Escape` Guard

- [X] T041 [P] [US4] [RED] Write failing unit tests for `CombinedSidebarSearch` (consolidating all `003` directory behaviors plus combined search: `aria-label="Search conversations and users"`, `250ms` debounce, `"Conversations"` and `"People"` sections omitting empty ones, clear button `min-h-11`, `"No conversations or people matched your search."`, neutral `429` notice preserving input, `Escape` calling `preventDefault()`/`stopPropagation()` even when non-empty, empty/whitespace/lone-`@` exiting search mode, selecting item clearing query and restoring prior filter, group-title search seam) in `frontend/tests/unit/combined-sidebar-search.test.tsx` (covers FR-017, FR-018, FR-019, FR-020, FR-021, FR-022, FR-029, FR-030, FR-031, FR-032, INV-5, INV-7, INV-8, SC-005, R-07, R-11)
- [X] T042 [US4] [GREEN] Add `useCombinedSearch` in `frontend/src/features/conversations/api.ts`, update `useUpdateDisplayName` in `frontend/src/features/accounts/api.ts` to invalidate the combined search query key, create `frontend/src/features/conversations/components/CombinedSidebarSearch.tsx`, delete `frontend/src/features/conversations/components/DirectorySearch.tsx` and `frontend/tests/unit/directory-search.test.tsx` (all coverage consolidated in `combined-sidebar-search.test.tsx`), wire into `frontend/src/features/shell/components/ShellSidebar.tsx` and `frontend/src/features/shell/AppShell.tsx` (preserving active filter across search/clear/select), and update existing unit test selectors in `frontend/tests/unit/app-shell.test.tsx` per `contracts/ui-routes.md` §5 to pass T041 (depends on T038, T040, T041; covers FR-017, FR-018, FR-019, FR-020, FR-021, FR-022, FR-029, FR-030, FR-031, FR-032, INV-5, INV-8, R-07, R-11)

**Checkpoint**: User Story 4 (`US-26`) works independently — single combined search bar replaces `003` directory input with deduplicated sections, zero message-body matches, `Escape` safety, neutral `429` notices, and exact filter restoration.

---

## Phase 7: User Story 5 - Navigate unread dividers and scroll history comfortably (Priority: P3)
**GitHub Issue**: [#59](https://github.com/Valentino-Carmona/RealTimeChat/issues/59)

**Goal**: Implement the single-cursor `"Unread messages"` divider (including `>50` unread deferral), hidden/backgrounded-tab immediate read clearing, gentle near-bottom auto-scroll, stable upward reading position, `"Jump to latest"` button with waiting-message indicator, and own-send divider dismissal. *(Source: `US-27`, 3 SP)*

**Independent Test**: Open DM with 6 unread confirming divider directly above msg #1 persists during visit and clears badge; verify new msg near bottom (incl. hidden tab) auto-scrolls gently and marks read; scroll upward (`>120px`) confirming `"Jump to latest"` appears, incoming msgs keep scroll stable and increment count without marking read, and click jumps immediately to bottom and clears unread; open DM with 60 unread confirming bottom open, badge held at `60` (`61` on arrival), divider & read clearing delayed until scrolling up to load and view msg #1 (preserving msg #62 arriving while scrolled up); own send while scrolled up dismisses divider and scrolls to bottom.

### Components: `UnreadDivider` & `JumpToLatestButton`

- [X] T043 [P] [US5] [RED] Write failing unit tests for `UnreadDivider` (`role="separator"`, exact `"Unread messages"` text, contrast tokens) and `JumpToLatestButton` (`min-h-11`, `>= 44x44px`, exact `"Jump to latest"` label, waiting count badge `1..99` / `"99+"`, exact `aria-label` when `pendingNewCount > 0`) in `frontend/tests/unit/unread-and-jump-controls.test.tsx` (covers FR-023, FR-026, FR-027, FR-031, INV-6, INV-8)
- [X] T044 [US5] [GREEN] Implement `frontend/src/features/messaging/components/UnreadDivider.tsx` and `frontend/src/features/messaging/components/JumpToLatestButton.tsx` to pass T043 (depends on T004, T043; covers FR-023, FR-026, FR-027, FR-031, INV-6, INV-8)

### `VisitReadTracker`, `>50` Unread Deferral & Scroll Stability

- [X] T045 [US5] [RED] Write failing unit tests for `MessageFeed` and `VisitReadTracker` (open at bottom; `<=50` unread renders `"Unread messages"` divider above first unread msg, clears read immediately, persists during visit, dismisses on switch/reload/own-send; `>50` unread holds badge & delays divider/read until `loadedItems[0].seq <= visitFirstUnreadSeq` + first unread enters viewport via `IntersectionObserver`, passing `highestSeenBottomSeq` so msgs arriving while scrolled up stay unread; `<=120px` gentle auto-scroll honoring `prefers-reduced-motion` + immediate read even when `document.hidden === true`; `>120px` preserves `scrollTop`, shows `"Jump to latest"` + waiting count, manual scroll-back & click hide button and clear unread when `!hasUnloadedUnreadAbove`; own send while scrolled up dismisses divider and scrolls to bottom) in `frontend/tests/unit/message-feed-unread-and-scroll.test.tsx` (depends on T044; covers FR-023, FR-024, FR-025, FR-026, FR-027, FR-028, INV-6, SC-006, R-09, R-10)
- [X] T046 [US5] [GREEN] Implement `VisitReadTracker` state machine (deriving new bottom arrivals directly from `items` growth via `prevLastItemIdRef` with zero event-bus coupling), pinned `UnreadDivider`, `JumpToLatestButton`, `IntersectionObserver` viewport read detection (with scroll-rect fallback), `prefers-reduced-motion` gentle auto-scroll, and `highestSeenBottomSeq` tracking across `frontend/src/features/messaging/components/MessageFeed.tsx`, `frontend/src/features/shell/components/ConversationPanel.tsx`, and `frontend/src/features/shell/AppShell.tsx` to pass T045 (depends on T034, T042, T044, T045; covers FR-023, FR-024, FR-025, FR-026, FR-027, FR-028, INV-6, SC-006, R-09, R-10)

**Checkpoint**: User Story 5 (`US-27`) works independently — `"Unread messages"` divider, `>50` unread deferral, background-tab read clearing, stable upward scrolling, `"Jump to latest"` with waiting count, and own-send dismissal are all verified.

---

## Phase 8: Polish, E2E Verification & Cross-Cutting Concerns
**GitHub Issue**: [#60](https://github.com/Valentino-Carmona/RealTimeChat/issues/60)

**Purpose**: Migrate documented `003` E2E selectors, run full Playwright end-to-end verification (`V-01`–`V-10` in `quickstart.md`), and confirm all backend/frontend CI gates are green with zero prohibited controls or synthetic production groups.

- [X] T047 Update intentional `003` E2E test deltas: replace `"Search users"` / `"No users found."` selectors in `frontend/tests/e2e/direct-messages-and-text-core.spec.ts` and remove `"All"`, `"Direct messages"`, `"Groups"`, `"Unread"` from `assertNoProhibitedControls` (`L190-L199`) in `frontend/tests/e2e/responsive-app-shell.spec.ts` (keeping `"New group"`, `"Manage display name"`, and file/select input assertions intact) per `contracts/ui-routes.md` §5 (depends on T042; covers FR-013, FR-017, FR-022, R-14)
- [X] T048 [P] Implement Playwright E2E suite covering `V-01`–`V-08` and `V-10` (multi-context live DM arrival & 0→1 reveal, multi-tab badge clear, hidden-tab read clear, logout/password-reset revocation `4401`, transient reconnect quiet refresh, unified sorting + tie-break + `>50` pagination calling `DELETE /api/v1/__test__/rate-limits` between batches of 20 DMs, `"99+"` cap, quick filters + live `Unread` + reset on reload/`"Back to app"`, combined search dedup + empty-DM asymmetry + zero body match + filter restore, `"Unread messages"` divider + `>50` unread + `"Jump to latest"` + own-send dismiss, `Escape` override on non-empty search, `320px` overflow, `44x44px` touch targets, `display_name` update propagation, `429` notice, 100% English copy, zero synthetic groups/prohibited controls) in `frontend/tests/e2e/realtime-sidebar-and-navigation.spec.ts` (depends on T026, T034, T038, T042, T046; covers US-35, US-24, US-25, US-26, US-27, SC-001–SC-008, FR-029–FR-033)
- [X] T049 Run all backend CI gates (`uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy --strict app tests`, Alembic `upgrade -> downgrade -> upgrade`, `uv run pytest --cov=app --cov-report=term-missing`) and frontend CI gates (`npm run lint`, `npm run typecheck`, `npm run test:coverage`, `npm run build`, `npm run test:e2e`), validating `quickstart.md` `V-01`–`V-10` end-to-end (depends on T047, T048; covers SC-001–SC-008, Constitution Principle VIII)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — starts immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 — **BLOCKS** all user story phases (`US1`–`US5`).
- **Phase 3 (`US1` / `US-35` P1 MVP)**: Depends on Phase 2.
- **Phase 4 (`US2` / `US-24` P1)**: Depends on Phase 2 (and integrates smoothly with `US1`'s `event-handlers.ts` and `realtime_broker`).
- **Phase 5 (`US3` / `US-25` P2)**: Depends on Phase 4 (`GET /api/v1/conversations` & `ShellSidebar`).
- **Phase 6 (`US4` / `US-26` P2)**: Depends on Phase 4 (`ConversationSummaryResponse`) and Phase 5 (`activeFilter` restoration inside `ShellSidebar`/`AppShell`).
- **Phase 7 (`US5` / `US-27` P3)**: Depends on Phase 4 (`first_unread_seq` & `POST .../read`) and Phase 6 (`AppShell` final wiring).
- **Phase 8 (Polish & E2E)**: Depends on Phases 3–7.

### Within Each User Story

1. Write `[RED]` test(s) first and confirm failure.
2. Implement minimal `[GREEN]` production code strictly matching the failing test(s).
3. Stop at each phase **Checkpoint** to confirm independent testability and zero regressions.

---

## Parallel Opportunities

- **Phase 1**: `T002`, `T003`, `T004` touch distinct files (`realtime/types.ts`, `rate_limit.py`, `index.css`) and can run in parallel alongside `T001`.
- **Phase 2**: `T007` (`test_realtime_events.py`) and `T011` (`test_sidebar_cursor_and_preview.py`) run in parallel with `T005` (`test_ws_ticket_store.py`).
- **Phase 3 (`US1`)**: `T023` (frontend `realtime-event-handlers.test.ts`) runs in parallel with backend WS tasks `T017`–`T022`.
- **Phase 4 (`US2`)**: `T031` (`date-format.test.ts`) and `T033` (`shell-sidebar-rows.test.tsx`) run in parallel with backend tasks `T027`–`T030`.
- **Phase 5 (`US3`)**: `T037` (`sidebar-filter-tabs.test.tsx`) runs in parallel with backend tasks `T035`–`T036`.
- **Phase 6 (`US4`)**: `T041` (`combined-sidebar-search.test.tsx`) runs in parallel with backend tasks `T039`–`T040`.
- **Phase 7 (`US5`)**: `T043` (`unread-and-jump-controls.test.tsx`) executes cleanly before `T045`.
- **Phase 8**: `T047` (updating `003` E2E specs) and `T048` (creating `realtime-sidebar-and-navigation.spec.ts`) run in parallel before `T049`.

---

## Implementation Strategy

### MVP First (`Phase 1` + `Phase 2` + `Phase 3` + `Phase 4`)

1. Complete Setup (`T001`–`T004`) and Foundational (`T005`–`T016`).
2. Complete `US1` (`US-35`: `T017`–`T026`) → live real-time delivery, auth isolation, revocation, reconnect, and `007`–`009` seam contracts verified.
3. Complete `US2` (`US-24`: `T027`–`T034`) → unified activity-sorted sidebar with previews, timestamps, `"99+"` badges, pagination, and multi-tab badge clearing.
4. **Stop and validate MVP checkpoint** before layering `US3`–`US5`.

### Incremental Delivery

5. Layer `US3` (`US-25`: `T035`–`T038`) → live quick filters and honest empty states.
6. Layer `US4` (`US-26`: `T039`–`T042`) → combined deduplicated sidebar search and `Escape` guard.
7. Layer `US5` (`US-27`: `T043`–`T046`) → `"Unread messages"` divider, `>50` unread deferral, hidden-tab read clearing, and `"Jump to latest"`.
8. Run Phase 8 (`T047`–`T049`) → full E2E and CI quality gates green.

---

## Requirement & Invariant Coverage Verification

- **User Stories**: `US-35` (`Phase 3`), `US-24` (`Phase 4`), `US-25` (`Phase 5`), `US-26` (`Phase 6`), `US-27` (`Phase 7`) — 5/5 covered.
- **Functional Requirements (`FR-001`–`FR-033`)**: Every FR maps to at least one `[RED] → [GREEN]` pair across Phases 2–7 and E2E verification in Phase 8 — 33/33 covered.
- **Invariants (`INV-1`–`INV-8`)**: `INV-1` (`T005`–`T006`, `T015`–`T020`, `T025`–`T026`, `T029`–`T030`, `T039`–`T040`), `INV-2` (`T007`–`T010`, `T021`–`T026`, `T029`–`T030`), `INV-3` (`T011`–`T014`, `T027`–`T028`, `T033`–`T034`), `INV-4` (`T035`–`T038`), `INV-5` (`T039`–`T042`), `INV-6` (`T013`–`T014`, `T027`–`T030`, `T033`–`T034`, `T043`–`T046`), `INV-7` (`T002`, `T007`–`T008`, `T021`–`T024`, `T033`–`T038`, `T041`–`T042`, `T048`), `INV-8` (`T003`–`T004`, `T029`–`T034`, `T037`–`T046`, `T048`) — 8/8 covered.
- **Success Criteria (`SC-001`–`SC-008`)**: Verified by unit/integration suites and `T048`–`T049` (`quickstart.md` `V-01`–`V-10`) — 8/8 covered.
- **Edge Cases**: All edge cases from `spec.md` (bottom vs scrolled-up, hidden tab, `>50` unread, divider lifecycle, two tabs, search deduplication/empty/lone-`@`/literal chars/self-only/body exclusion, filter restore/reset, `>100` pagination, 0-message DM & 0→1 reveal, tied timestamps, transient reconnect vs revocation, non-participant isolation, `display_name` update, `320px`/`44x44px`/`Escape` override, rate limits, cross-sprint seams) map directly to explicit `[RED] → [GREEN]` tasks and `T048`.

---

## Notes

- All 49 tasks follow `- [ ] TXXX [P?] [USx?] [RED|GREEN?] Description with exact file path`.
- Zero tasks modify `spec.md`, `plan.md`, prior specs (`001`–`003`), or introduce new dependencies/external services.
- Phase 6 (`speckit-taskstoissues`) expects exact `## Phase N: ...` headings, preserved cleanly above (`Phase 1` through `Phase 8`).


---

## Phase 9: Convergence
**GitHub Issue**: [#69](https://github.com/Valentino-Carmona/RealTimeChat/issues/69)

- [X] T050 Handle HTTP 401 on `POST /api/v1/auth/ws-ticket` in `frontend/src/features/realtime/use-realtime-sync.ts` (and update `frontend/tests/unit/use-realtime-sync.test.tsx`) so expired access tokens refresh via `refreshSessionSingleFlight()` during transparent reconnect and revoked sessions clear auth instead of looping reconnects indefinitely per FR-002, FR-006, INV-1 (partial)
