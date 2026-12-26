# Tasks: Direct Messages and Text Core

**Input**: Design documents from `specs/003-direct-messages-and-text-core/`  
**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/rest-api.md](contracts/rest-api.md), [contracts/ui-routes.md](contracts/ui-routes.md), [contracts/feed-integration-seam.md](contracts/feed-integration-seam.md), [quickstart.md](quickstart.md)

**Tests**: Strict Test-Driven Development (`[RED] → [GREEN]`) is enforced across verifiable Foundational logic and all User Stories (`US1`–`US5`). Write each `[RED]` test FIRST and verify it fails before implementing its dependent `[GREEN]` task(s). Existing `001-accounts-and-sessions` unit and Playwright E2E assertions remain untouched; intentional `002-responsive-app-shell` deltas are strictly scoped per [contracts/ui-routes.md](contracts/ui-routes.md) §5.

**Organization**: Tasks are grouped by phase (`Setup`, `Foundational`, `US1` [P1 MVP], `US2` [P1], `US3` [P1], `US4` [P2], `US5` [P2], `Polish & Cross-Cutting Validation`) so every User Story can be verified independently.

## Format: `- [ ] TXXX [P?] [USx?] [RED|GREEN?] Description with exact file path (depends on ...; covers ...)`

- **[P]**: Can run in parallel with sibling tasks operating on distinct files with no pending dependencies (never parallel with its own `[RED]` prerequisite).
- **[USx]**: User Story label (`US1` = `US-10`, `US2` = `US-11`, `US3` = `US-28`, `US4` = `US-29`, `US5` = `US-30`) for story-phase tasks only.
- **[RED] / [GREEN]**: Strict TDD pair markers (`[GREEN]` always declares `depends on` its `[RED]` task).
- **Path Conventions**: Backend FastAPI modular monolith lives under `backend/app/` and `backend/tests/`; Frontend React SPA lives under `frontend/src/` and `frontend/tests/`.

---

## Phase 1: Setup (Tokens, Backward-Compatible Seam Types & Shared Constants)
**GitHub Issue**: [#33](https://github.com/Valentino-Carmona/RealTimeChat/issues/33)

**Purpose**: Prepare semantic WCAG 2.2 AA CSS tokens, backward-compatible `002` conversation summary types, rate-limiting rules, and sensitive log key redaction with zero new dependencies.

- [X] T001 [P] Add WCAG 2.2 AA light and dark semantic CSS tokens (`--bubble-own`, `--bubble-own-foreground`, `--bubble-own-meta`, `--bubble-other`, `--bubble-other-foreground`, `--bubble-other-meta`, `--notice-surface`, `--notice-foreground`, `--separator-surface`, `--separator-foreground`) in `frontend/src/index.css` (covers FR-022, FR-023, FR-024, FR-031, INV-8, R-14)
- [X] T002 [P] Extend `ConversationSummary` backward-compatibly with optional `partnerUsername?: string` and `type?: "dm" | "group"` fields (keeping `{ id, title }` compatible with `002` tests), export `useHasConversationDataProvider()`, and retire the temporary `VITE_ENABLE_SHELL_TEST_SEAM` / `window.__RTC_SHELL_TEST_CONVERSATIONS__` / `rtc:test-conversations-change` bridge from `frontend/src/features/shell/conversation-data.tsx` and `frontend/.env.example` (per `002` `contracts/conversation-data-seam.md` §3 and Phase 5 `I2` Option B) (covers FR-013, FR-030, INV-7, R-11)
- [X] T002a Update `frontend/tests/unit/conversation-data.test.tsx` to remove obsolete `VITE_ENABLE_SHELL_TEST_SEAM` window-seam tests and verify default frozen `[]`, `ConversationDataProvider` precedence, and `useHasConversationDataProvider()` (depends on T002; covers FR-013, INV-7, R-11)
- [X] T003 [P] Add `DIRECTORY_SEARCH_USER_RULE = RateLimitRule(max_attempts=30, window_seconds=60)` and `MESSAGE_SEND_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=10)` constants in `backend/app/core/rate_limit.py` (covers FR-032, INV-9, A-011, R-09)
- [X] T004 [P] Add `"message_body"` to `_SENSITIVE_KEY_PARTS` in `backend/app/core/logging.py` (covers R-13, Constitution Technical Stack)

---

## Phase 2: Foundational (No-Store Headers, ORM Models, Migration `0003` & Test Cleanup)
**GitHub Issue**: [#34](https://github.com/Valentino-Carmona/RealTimeChat/issues/34)

**Purpose**: Core security headers, PostgreSQL tables, Alembic migration `0003`, and integration test truncation cleanup that BLOCK all User Stories.

**⚠️ CRITICAL**: Complete Phase 2 before starting User Story implementation.

### Pair 1: Log redaction & `Cache-Control: no-store` middleware coverage

- [X] T005 [RED] Write failing unit tests verifying `message_body` redaction in structured JSON logs and `Cache-Control: no-store` / `Pragma: no-cache` headers on `/api/v1/users/search` and `/api/v1/conversations*` in `backend/tests/unit/test_config_and_logging.py` (depends on T004; covers FR-001, INV-1, R-13)
- [X] T006 [GREEN] Extend `_NO_STORE_PREFIXES` with `"/api/v1/users/search"` and `"/api/v1/conversations"` in `backend/app/main.py` (depends on T005; covers FR-001, INV-1, R-13)

### Database models, migration `0003` & test database cleanup

- [X] T007 [P] Create SQLAlchemy ORM models `ConversationModel` (`conversations` with `CHECK (type = 'dm')`, `CHECK (dm_user_low_id < dm_user_high_id)`, `UNIQUE (dm_user_low_id, dm_user_high_id)`, `CHECK (last_message_at IS NULL OR last_message_at >= created_at)`, and FK indexes) and `ConversationMemberModel` (`conversation_members` with PK `(conversation_id, user_id)`, `opened_at`, `CHECK (opened_at IS NULL OR opened_at >= joined_at)`, and user index) in `backend/app/modules/conversations/infrastructure/models.py` (covers FR-008, FR-010, FR-011, FR-013, INV-3, data-model.md §2–§3)
- [X] T008 [P] Create SQLAlchemy ORM model `MessageModel` (`messages` with `seq BIGINT GENERATED ALWAYS AS IDENTITY UNIQUE`, `CHECK (char_length(body) BETWEEN 1 AND 2000)`, `CHECK (btrim(body) <> '')`, composite index `idx_messages_conversation_created_seq (conversation_id, created_at DESC, seq DESC)`, and `sender_id` index) in `backend/app/modules/messaging/infrastructure/models.py` (covers FR-015, FR-016, FR-021, INV-4, INV-5, data-model.md §4)
- [X] T009 Import `conversations` and `messaging` ORM models in `backend/alembic/env.py` and create Alembic migration `backend/alembic/versions/0003_direct_messages_and_messages.py` (`down_revision = "0002_hardening_idx_and_checks"`) with complete `upgrade()` and reverse-FK `downgrade()` (`messages` → `conversation_members` → `conversations`, supporting both `downgrade 0002_hardening_idx_and_checks` and `ci.yml`'s `downgrade base`) (depends on T007, T008; covers INV-3, INV-4, INV-5, data-model.md §2–§4)
- [X] T010 Update `TRUNCATE TABLE` cleanup in `backend/tests/conftest.py` to include `messages, conversation_members, conversations` and verify Alembic round-trip (`upgrade head → downgrade 0002_hardening_idx_and_checks → upgrade head`) against real PostgreSQL (depends on T009; covers INV-3, INV-4, SC-002, SC-007)

**Checkpoint**: Foundation ready — `0003` schema round-trips cleanly, `no-store` and log redaction are verified, and User Story phases can begin.

---

## Phase 3: User Story 1 (`US-10`) — Search the open user directory (Priority: P1) 🎯 MVP
**GitHub Issue**: [#35](https://github.com/Valentino-Carmona/RealTimeChat/issues/35)

**Goal**: Allow signed-in users to search any registered user by display name or unique username (case-insensitive partial match, optional leading `@`, literal escaping, self-exclusion, deterministic cap `20`, rate limit `30/60s`, friendly empty state) with zero friend requests.

**Independent Test**: Register `"Marco Diaz"` (`marco_d`), `"Maria Lopez"` (`mlopez`), and `"Sofia"` (`Sofia_2026`); search `"mar"`, `"sofia"`, `"@sofia"`, `"_"`, `"   "`, `"@"`, an unmatched phrase, and self name/username verifying exact matching, casing preservation, space preservation, empty/lone-`@` non-dumping, self-exclusion, `20`-row cap, and `429` throttling.

### Pair 1: Backend directory query normalization, repository & service

- [X] T011 [P] [US1] [RED] Write failing unit tests for directory search query normalization (outer trim, optional single leading `@` username-only mode, empty/whitespace/lone-`@` skipping DB scan, literal escaping of `\`, `%`, `_`, non-wildcard handling of `. * + ? [ ( ^ $`, and `MAX_DIRECTORY_RESULTS = 20`) in `backend/tests/unit/test_directory_search.py` (depends on T003, T010; covers FR-003, FR-004, FR-006, FR-007, INV-2, A-001, R-02)
- [X] T012 [US1] [GREEN] Add `DirectoryUserEntry` dataclass in `backend/app/modules/accounts/domain/entities.py`, `search_directory_users()` and `get_users_by_ids()` in `backend/app/modules/accounts/infrastructure/repository.py`, and `search_directory()` in `backend/app/modules/accounts/application/service.py` enforcing `DIRECTORY_SEARCH_USER_RULE` exclusively in the service layer (right at entry before the empty-query short-circuit, matching `AccountsService`), literal `ESCAPE '\'`, self-exclusion, deterministic sort (`lower(display_name), username_normalized, id ASC`), and cap `20` (depends on T003, T011; covers FR-001, FR-003, FR-004, FR-006, FR-007, FR-030, FR-032, INV-1, INV-2, INV-7, INV-9, R-02, R-09)

### Pair 2: Backend directory search REST endpoint

- [X] T013 [US1] [RED] Write failing PostgreSQL integration tests for `GET /api/v1/users/search` covering `"mar"` matching Marco & Maria, `"sofia"`/`"@sofia"` returning `"Sofia_2026"` original casing, consecutive internal spaces preserved, literal `"_"`/`"%"`/`"\\"` matching, `""`/`"   "`/`"@"` returning `{"items": []}` without dumping users, self-exclusion and self-only empty result, 20-row cap & deterministic order, `q > 100` returning `422`, unauthenticated/revoked `401`, `Cache-Control: no-store`, zero leaked `email`/`password_hash`, and `30/60s` rate-limiting `429` + `Retry-After` in `backend/tests/integration/test_directory_search.py` (depends on T012; covers FR-001–FR-007, FR-030, FR-032, INV-1, INV-2, INV-7, INV-9, SC-001, SC-009, Edge Cases)
- [X] T014 [US1] [GREEN] Add `DirectoryUserEntryResponse` and `DirectorySearchResponse` in `backend/app/modules/accounts/api/schemas.py` and register `GET /api/v1/users/search` (reusing `get_current_user` and delegating directly to `search_directory()` without re-checking `DIRECTORY_SEARCH_USER_RULE` in the router) in `backend/app/modules/accounts/api/router.py` (depends on T013; covers FR-001–FR-007, FR-030, FR-032, INV-1, INV-2, INV-9, contracts/rest-api.md §1)

### Pair 3: Frontend directory search API & accessible component

- [X] T015 [P] [US1] [RED] Write failing unit tests for `DirectorySearch` covering `250ms` debounced query dispatch, empty/whitespace/lone-`@` skipping API calls and exposing idle mode, `"Searching..."` status, rendering `display_name` (`truncate whitespace-pre`) and original-casing `@username` with zero friend-request buttons, `>= 44px` (`min-h-11`) selectable rows, `"No users found."` empty state, neutral `429` retry-later alert, transient error notice, auto-clearing search input upon selecting a result, and `Escape` leaving active conversation selected in `frontend/tests/unit/directory-search.test.tsx` (depends on T002; covers FR-002–FR-007, FR-030–FR-032, INV-2, INV-7–INV-9, AC-1.1–AC-1.4, Edge Cases)
- [X] T016 [US1] [GREEN] Create `frontend/src/features/conversations/types.ts` (`DirectoryUserEntry`, `DirectorySearchResponse`, `ConversationSummaryResponse`, `ConversationListResponse`, `OpenDmResponse`) and `frontend/src/features/conversations/api.ts` (`useDirectorySearch` hook skipping empty/whitespace/lone-`@` queries) (depends on T015; covers FR-002–FR-004, FR-032, INV-2, INV-9)
- [X] T017 [US1] [GREEN] Create `frontend/src/features/conversations/components/DirectorySearch.tsx` with accessible `<input type="search" maxLength={100}>` (`aria-label="Search users"`, placeholder `"Search users by name or @username"`), `250ms` debounce, loading/`"No users found."`/`429`/error states, selectable `min-h-11` user rows preserving spaces and casing, and auto-clear on selection (depends on T015, T016; covers FR-002–FR-007, FR-030–FR-032, INV-2, INV-7–INV-9, contracts/ui-routes.md §2)

**Checkpoint**: User Story 1 (MVP) is complete and independently verifiable — backend `GET /api/v1/users/search` and frontend `DirectorySearch` pass unit and integration tests.

---

## Phase 4: User Story 2 (`US-11`) — Start or reopen a one-on-one direct message (Priority: P1)
**GitHub Issue**: [#36](https://github.com/Valentino-Carmona/RealTimeChat/issues/36)

**Goal**: Deliver unique, idempotent 1-on-1 DMs (`dm_user_low_id < dm_user_high_id`), zero self-chat across all entry paths, neutral `404 conversation_unavailable` isolation, per-member `opened_at` pre-first-message sidebar visibility, real sidebar DM list inside `002`'s `ConversationDataProvider` seam, direct-link resolution, and `A-006` empty-state copy.

**Independent Test**: Start a brand-new DM from user A to user B verifying immediate creation, search bar auto-clear, empty first-message prompt, visibility in A's sidebar only until first message or B's explicit open; reopen existing DM verifying intact history and zero duplicates; trigger concurrent A→B & B→A creation verifying strictly 1 DM row; reject self-chat (`400`) and non-existent/non-participant/malformed IDs (`404` neutral notice).

### Pair 1: Backend `conversations` domain, repository & service

- [X] T018 [P] [US2] [RED] Write failing unit tests for canonical DM pair ordering (`low_id < high_id`, symmetry `{A, B} == {B, A}`), `SelfChatNotAllowedError` (`400 self_chat_not_allowed`), `ConversationUnavailableError` (`404 conversation_unavailable`, `"That conversation is not available."`), and explicit `str`→`UUID` parsing mapping malformed strings to `ConversationUnavailableError` in `backend/tests/unit/test_conversations_domain.py` (depends on T010; covers FR-010–FR-012, INV-1, INV-3, R-03, R-05)
- [X] T019 [US2] [GREEN] Create `backend/app/modules/conversations/domain/entities.py` (`ConversationSummary`, `OpenDmResult`), `backend/app/modules/conversations/domain/errors.py` (`ConversationUnavailableError`, `SelfChatNotAllowedError`), `backend/app/modules/conversations/infrastructure/repository.py` (race-safe `INSERT ... ON CONFLICT (dm_user_low_id, dm_user_high_id) DO NOTHING`, `SELECT`, `conversation_members` upsert setting caller `opened_at = COALESCE(...)` and partner `opened_at = NULL`, `list_visible_dms`, `get_conversation_for_member`, `is_member`), and `backend/app/modules/conversations/application/service.py` (`list_visible_dms`, `open_or_create_dm`, `get_conversation`, `require_participant`) (depends on T007, T012, T018; covers FR-008–FR-013, FR-030, INV-1, INV-3, INV-7, A-007, R-03, R-05)

### Pair 2: Backend `conversations` REST endpoints

- [X] T020 [US2] [RED] Write failing PostgreSQL integration tests for `POST /api/v1/conversations/dm` (`201 created: true` new, `200 created: false` reopen with 0 duplicates, concurrent A→B & B→A via `asyncio.gather` yielding 1 identical row, self-chat `400 self_chat_not_allowed` + DB check rejecting `low == high`, missing/malformed `recipient_id` returning `404 conversation_unavailable`), `GET /api/v1/conversations` (empty DM visible to initiator A only until B opens via directory; deterministic `display_name`/`username` ordering; live `display_name` edit reflected), `GET /api/v1/conversations/{id}` (read-only: does not mutate `opened_at`; non-participant C, missing UUID, and malformed ID returning identical `404 conversation_unavailable`), `Cache-Control: no-store`, and unauthenticated/revoked `401` in `backend/tests/integration/test_conversations.py` (depends on T019; covers FR-001, FR-008–FR-013, FR-030, INV-1, INV-3, INV-7, SC-002, Edge Cases)
- [X] T021 [US2] [GREEN] Create `backend/app/modules/conversations/api/schemas.py` (`OpenDmRequest` with `extra="forbid"` and `recipient_id: str` parsed explicitly via `UUID(...)` mapping `ValueError` to `ConversationUnavailableError` (`404`), `ConversationSummaryResponse`, `ConversationListResponse`, `OpenDmResponse`), `backend/app/modules/conversations/api/router.py` (`GET /api/v1/conversations`, `POST /api/v1/conversations/dm`, `GET /api/v1/conversations/{conversation_id}`), and mount `conversations_router` in `backend/app/main.py` (depends on T020; covers FR-001, FR-008–FR-013, FR-030, INV-1, INV-3, INV-7, contracts/rest-api.md §2–§4)

### Pair 3: Frontend DM hooks, `EmptyStatePanel` copy, sidebar & direct-link resolution

- [X] T022 [P] [US2] [RED] Write failing integration/unit tests verifying `ShellSidebar` hosts `DirectorySearch` above real DM list (rendering `@username` on DM rows, hiding DM list during active search, showing `"No conversations yet"` when 0 DMs and empty search), updating `frontend/tests/unit/app-shell.test.tsx` lines `309` and `1179` (`queryByRole("searchbox").not.toBeInTheDocument()` per `contracts/ui-routes.md` §5), `EmptyStatePanel` directory-only copy (zero `"create a new group"` promise), selecting a directory user calls `POST /api/v1/conversations/dm` → clears search bar → updates cache → opens DM preserving `002` `fromList`/`replace` history rules, `"Loading conversation..."` wait state during initial load, direct-link resolution via `GET /api/v1/conversations/:id`, and `404` redirecting to `/` with dismissible `"That conversation is not available."` in `frontend/tests/unit/app-shell.test.tsx` (depends on T002, T017; covers FR-002, FR-008, FR-009, FR-011–FR-013, FR-028, FR-030, FR-031, INV-1, INV-3, INV-6–INV-8, A-006, AC-2.1–AC-2.3)
- [X] T023 [P] [US2] [GREEN] Extend `frontend/src/features/conversations/api.ts` with `useConversationsQuery`, `useOpenDm` (updating `["conversations"]` cache immediately on open), and `useConversationDetail` hooks (depends on T016, T022; covers FR-008, FR-009, FR-012, FR-013, INV-3, INV-7)
- [X] T024 [P] [US2] [GREEN] Update `frontend/src/features/shell/components/EmptyStatePanel.tsx` copy for `desktop-zero`, `mobile-zero`, and `desktop-unselected` to remove `"or create a new group"` per `A-006` and [contracts/ui-routes.md](contracts/ui-routes.md) §3 while keeping `"No conversations yet"` intact (depends on T022; covers FR-028, INV-6, A-006)
- [X] T025 [P] [US2] [GREEN] Invalidate `["conversations"]` and `["directorySearch"]` queries inside `useUpdateDisplayName().onSuccess` in `frontend/src/features/accounts/api.ts` so updated display names propagate immediately across directory, sidebar, and headers (depends on T022; covers FR-030, INV-7, SC-007)
- [X] T026 [US2] [GREEN] Update `frontend/src/features/shell/components/ShellSidebar.tsx` to accept an optional directory search slot rendered above the DM list, hide the DM list while search is active, and render optional `@username` subtitle (`truncate`) under partner `display_name` (`truncate whitespace-pre`) (depends on T002, T017, T022; covers FR-002, FR-005, FR-013, FR-030, INV-2, INV-7, INV-8)
- [X] T027 [US2] [GREEN] Integrate `DirectorySearch`, `useOpenDm`, `useConversationDetail` fallback (`"Loading conversation..."` wait state, `200 OK` opens shared empty DM, `404` redirects to `/` with unavailable notice), and neutral error alert in `frontend/src/features/shell/AppShell.tsx` (depends on T023, T024, T025, T026; covers FR-008, FR-009, FR-011–FR-013, FR-030, FR-031, INV-1, INV-3, INV-7, INV-8, R-12)
- [X] T028 [US2] [GREEN] Wrap the `AuthGuard` `AppShell` route branch in `frontend/src/app/router.tsx` with a `RealConversationsProvider` backed by `useConversationsQuery` feeding `<ConversationDataProvider>`; detect an already-mounted parent `ConversationDataProvider` via `useHasConversationDataProvider()` and pass children through without re-wrapping (preserving `002`'s `renderAppRouter()` unit tests in `frontend/tests/unit/app-shell.test.tsx`, with zero window test-seam fallback) (depends on T002, T027; covers FR-008, FR-013, INV-3, INV-7, R-11)

**Checkpoint**: User Stories 1 and 2 are both complete and independently verifiable — users can discover anyone, open/reopen unique DMs, and survive reloads without duplicates or self-chats.

---

## Phase 5: User Story 3 (`US-28`) — Compose and send plain-text messages (Priority: P1)
**GitHub Issue**: [#37](https://github.com/Valentino-Carmona/RealTimeChat/issues/37)

**Goal**: Compose and send durable plain-text messages (1–2,000 Unicode code points, emojis, internal newlines, literal formatting symbols, safe `http://`/`https://` links without previews, `Enter`/`Shift+Enter`/`Send`, counter/warnings at `1,800`/`1,950`/`2,000`, oversized paste truncation, session-only in-memory drafts, keyset pagination `50` default, and `20/10s` rate limiting preserving drafts).

**Independent Test**: Send plain text with emojis, `"https://example.com"`, `*hello*`, `# title`, and multi-line `Shift+Enter` drafts; verify literal rendering and safe linkification; verify empty/space/newline blocking; verify typing cap, oversized paste truncation at 2,000 Unicode code points with warning, and server `422` > 2,000; verify in-session draft preservation across switches and clear on send/reload/sign-out; verify `429` throttling preserves draft without false send.

### Pair 1: Backend messaging validators & keyset cursor codec

- [X] T029 [P] [US3] [RED] Write failing unit tests for `validate_message_body` (outer trim preserving internal spaces/newlines, `0`/spaces/tabs/newlines rejected, `1` code point & single emoji valid, exact `2000` code points incl. emojis valid, `2001` rejected, formatting symbols untouched) and `(created_at, seq)` base64url cursor encode/decode (valid round-trip, malformed/non-object/negative-seq/invalid-ISO rejected) in `backend/tests/unit/test_messaging_domain.py` (depends on T010; covers FR-014–FR-016, FR-019, FR-021, INV-4, INV-5, A-003, R-04, R-06)
- [X] T030 [US3] [GREEN] Create `backend/app/modules/messaging/domain/entities.py` (`MessageRecord`, `MessagePage`), `backend/app/modules/messaging/domain/errors.py` (`MessageValidationError`), `backend/app/modules/messaging/domain/validators.py` (`validate_message_body`), and `backend/app/modules/messaging/application/cursor.py` (`encode_message_cursor`, `decode_message_cursor`) (depends on T029; covers FR-014–FR-016, FR-019, FR-021, INV-4, INV-5, R-04, R-06)

### Pair 2: Backend messaging repository, service & REST endpoints

- [X] T031 [US3] [RED] Write failing PostgreSQL integration tests for `GET` and `POST /api/v1/conversations/{conversation_id}/messages` covering send `201`, outer trim + internal newline preservation, literal formatting preservation, `last_message_at` update revealing previously empty DM to partner B in `GET /api/v1/conversations`, empty/whitespace/`2001`-code-point `422`, exact `2000`-code-point emoji `201`, `extra="forbid"` rejecting unexpected attachment/media fields (`422`), uniform `404 conversation_unavailable` for non-participant/missing/malformed IDs, unauthenticated/revoked `401`, `Cache-Control: no-store`, newest-page-first pagination (`limit=50`, `limit=2` over 5 messages, same-timestamp `seq` tie-breaker, `has_more`, `next_cursor`, malformed cursor `422`), `20/10s` rate limiting `429` + `Retry-After`, and asserting message body text never appears in captured JSON logs in `backend/tests/integration/test_messaging.py` (depends on T021, T030; covers FR-001, FR-012–FR-016, FR-018, FR-019, FR-021, FR-027, FR-030, FR-032, INV-1, INV-3–INV-7, INV-9, SC-003, SC-007, SC-009, Edge Cases)
- [X] T032 [US3] [GREEN] Create `backend/app/modules/messaging/infrastructure/repository.py` (keyset page query joining `users.display_name`, transactional insert + `UPDATE conversations SET last_message_at = GREATEST(...)`), `backend/app/modules/messaging/application/service.py` (reusing `app.modules.accounts.domain.errors.RateLimitedError`, enforcing `MESSAGE_SEND_USER_RULE` immediately after `get_current_user` and before `require_participant`, validating `body`, and omitting `body` from logs), `backend/app/modules/messaging/api/schemas.py` (`SendMessageRequest` with `extra="forbid"`, `MessageItemResponse`, `MessagePageResponse`), `backend/app/modules/messaging/api/router.py` (`GET`/`POST /api/v1/conversations/{conversation_id}/messages` parsing `str`→`UUID` with `404` fallback), and mount `messaging_router` in `backend/app/main.py` (depends on T008, T031; covers FR-001, FR-012–FR-016, FR-018, FR-021, FR-030, FR-032, INV-1, INV-3–INV-5, INV-7, INV-9, contracts/rest-api.md §5–§6)
- [X] T032a [US3] Create test-only `backend/app/modules/messaging/api/test_router.py` implementing `POST /api/v1/__test__/seed-messages` (mounted in `backend/app/main.py` strictly when `app_env == "test"` and `email_provider == "stub"`, returning `404` otherwise, inserting explicit UTC `created_at` rows and updating `conversations.last_message_at`), plus integration test coverage verifying seeded multi-day rows and non-test unmounted `404` guard in `backend/tests/integration/test_messaging.py` (depends on T032; covers SC-005, SC-007, contracts/rest-api.md Test-Only Internal Hook, quickstart.md V-05/V-07)

### Pair 3: Frontend code-point validation & session-only draft store

- [X] T033 [P] [US3] [RED] Write failing unit tests for Unicode code-point counting/slicing (multi-byte emojis, ZWJ sequences, exact `2000` limit, `capPastedText` truncation), blank-after-trim check, counter threshold bands (`< 1800` hidden, `1800..1949` subtle, `1950..1999` warning, `2000` limit reached), and `draft-store` (per-conversation preservation, clear on send, global `clearAllDrafts()`, zero `localStorage` writes) in `frontend/tests/unit/message-validation.test.ts` (covers FR-014–FR-016, INV-4, A-003, A-004, R-06, R-11)
- [X] T034 [US3] [GREEN] Create `frontend/src/features/messaging/validation.ts` (`MAX_MESSAGE_LENGTH = 2000`, `COUNTER_SHOW_THRESHOLD = 1800`, `COUNTER_WARN_THRESHOLD = 1950`, `countCodePoints`, `sliceCodePoints`, `capPastedText`, `isMessageBlank`, `getCounterState`) and `frontend/src/features/messaging/draft-store.ts` (in-memory Zustand store with `getDraft`, `setDraft`, `clearDraft`, `clearAllDrafts`) (depends on T033; covers FR-014–FR-016, INV-4, A-003, A-004, R-06, R-11)

### Pair 4: Frontend safe JSX linkifier (zero previews)

- [X] T035 [P] [US3] [RED] Write failing unit tests for `linkifyPlainText` covering explicit `http://` and `https://` URLs (`target="_blank"`, `rel="noopener noreferrer"`), multiple links in one message, query/fragment strings, trailing sentence punctuation excluded (`. , ! ? ; : ' "` and unmatched `)` `]` `}`), balanced parentheses preserved (`https://en.wikipedia.org/wiki/Foo_(bar)`), formatting symbols (`*hello*`, `_it_`, `~s~`, `` `c` ``, `# title`) staying literal text nodes, bare `www.example.com` and bare domains staying inert plain text, unsafe schemes (`javascript:`, `data:`, `vbscript:`) staying inert plain text, and image/video URLs rendering zero `<img>`/`<video>`/`<iframe>`/preview cards in `frontend/tests/unit/linkify.test.tsx` (covers FR-019, FR-020, FR-029, INV-4, INV-6, SC-004, R-07)
- [X] T036 [US3] [GREEN] Implement `frontend/src/features/messaging/linkify.tsx` using pure React JSX tokenization and `new URL()` protocol allowlist (`http:`, `https:`) with zero `dangerouslySetInnerHTML` and zero preview fetches (depends on T035; covers FR-019, FR-020, FR-029, INV-4, INV-6, R-07)

### Pair 5: Frontend messaging API hooks, `MessageComposer` & sign-out draft cleanup

- [X] T037 [US3] [RED] Write failing unit tests for `MessageComposer` covering plain-text & emoji typing, `Shift+Enter` inserting newline without sending, `Enter` & visible `Send` button (`min-h-11`, `min-w-11`) sending valid draft and clearing composer, empty/space/newline sends blocked, IME `isComposing` Enter ignored, `1,800`/`1,950`/`2,000` counter & `aria-live="polite"` milestone announcements, typing past `2,000` code points blocked, oversized plain-text paste capped to exactly `2,000` code points with `"Maximum 2,000 characters reached."`, per-conversation draft surviving unmount/remount switch, transient send error & `429` preserving draft without false send, and `Escape` leaving active conversation selected in `frontend/tests/unit/message-composer.test.tsx` (depends on T034; covers FR-014–FR-018, FR-031, FR-032, INV-4, INV-8, INV-9, AC-3.1–AC-3.5, A-004, A-009)
- [X] T038 [P] [US3] [GREEN] Create `frontend/src/features/messaging/types.ts` (`MessageItemResponse`, `MessagePageResponse`, `ConversationKind`, `FeedItem`, `UserMessageFeedItem`, `SystemNoticeFeedItem`) and `frontend/src/features/messaging/api.ts` (`useMessagesInfiniteQuery` newest-page-first, `useSendMessage` appending committed message immediately and invalidating `["conversations"]` on 1st message) (depends on T034, T037; covers FR-013, FR-018, FR-021, INV-3, INV-4, INV-7)
- [X] T039 [US3] [GREEN] Create `frontend/src/features/messaging/components/MessageComposer.tsx` (auto-growing plain `<textarea>` with no `maxLength`, `Enter`/`Shift+Enter`/`Send` `>= 44x44px`, `useDraftStore`, Unicode code-point cap + paste truncation, `1,800`/`1,950`/`2,000` feedback, inline neutral error & `429` alert preserving draft, zero prohibited controls) (depends on T034, T037; covers FR-014–FR-018, FR-028, FR-031, FR-032, INV-4, INV-6, INV-8, INV-9, contracts/ui-routes.md §4)
- [X] T039a [P] [US3] [RED] Add failing unit test assertions verifying `useDraftStore.getState().clearAllDrafts()` is called on sibling-tab `BroadcastChannel` sign-out (`AuthBootstrap` `onSignedOut` in `frontend/tests/unit/app-shell.test.tsx`) and on current-tab sign-out (`useLogout().onSettled` in `frontend/tests/unit/logout-and-guard.test.tsx`) (depends on T034; covers FR-014, INV-4, SC-003)
- [X] T040 [P] [US3] [GREEN] Call `useDraftStore.getState().clearAllDrafts()` inside `handleSignedOut` in `frontend/src/app/App.tsx` so sibling-tab sign-out clears all in-memory drafts (depends on T034, T039a; covers FR-014, INV-4, SC-003)
- [X] T041 [US3] [GREEN] Call `useDraftStore.getState().clearAllDrafts()` inside `useLogout().onSettled` in `frontend/src/features/accounts/api.ts` so explicit current-tab sign-out clears all in-memory drafts (depends on T025, T034, T039a; covers FR-014, INV-4, SC-003)

**Checkpoint**: User Story 3 is complete and independently verifiable — backend message APIs, validators, pagination cursor, linkifier, drafts, and composer all pass tests.

---

## Phase 6: User Story 4 (`US-29`) — View messages in pure WhatsApp visual anatomy (Priority: P2)
**GitHub Issue**: [#38](https://github.com/Valentino-Carmona/RealTimeChat/issues/38)

**Goal**: Render conversations chronologically top-to-bottom with local calendar day separators (`"Today"`, `"Yesterday"`, `"21 December 2026"`), 24-hour `hourCycle: "h23"` time on every bubble with hover/focus tooltip & touch/keyboard detail popover, own right / other left alignment, sender name omitted in DMs and own bubbles, reusable group sender-label & centered system-notice seam (`contracts/feed-integration-seam.md`), initial scroll-to-bottom, and `"Load older messages"` pagination with stable reading position.

**Independent Test**: Verify real multi-day DM feed ordering (`seq` tie-breaker), day separators, 24-hour `HH:MM` and full date/time inspection (`Escape` closes popover without deselecting DM), omitted sender names in DMs/own bubbles, and `"Load older messages"` scroll stability; verify group left-aligned sender `display_name` and centered `system_notice` variants via Vitest against `<MessageFeed>`.

### Pair 1: Local calendar day separators & 24-hour `h23` time formatting

- [X] T042 [P] [US4] [RED] Write failing unit tests for `date-format.ts` covering `"Today"`, `"Yesterday"`, `"21 December 2026"` across local midnight boundaries, 24-hour `HH:MM` formatting including midnight `"00:05"` (never `"24:05"`) and `"14:05"`, full inspectable string `"21 December 2026, 14:05"`, and local calendar day grouping keys in `frontend/tests/unit/date-format.test.ts` (covers FR-023, FR-024, INV-5, A-002, R-10)
- [X] T043 [US4] [GREEN] Implement `frontend/src/features/messaging/date-format.ts` using native `Intl.DateTimeFormat("en-GB", { ..., hourCycle: "h23" })` (`getLocalDayKey`, `formatDaySeparatorLabel`, `formatBubbleTime`, `formatFullDateTime`) (depends on T042; covers FR-023, FR-024, INV-5, A-002, R-10)

### Pair 2: Reusable `<MessageFeed>`, `<MessageBubble>`, `<DaySeparator>`, `<SystemNotice>` & group seam

- [X] T044 [US4] [RED] Write failing component tests covering real DM anatomy (oldest-top/newest-bottom order, own right without sender name, partner left without sender name, empty prompt `"No messages yet. Say hello to start the conversation."`, multi-day separators, exact `HH:MM`, desktop hover/focus tooltip and touch/keyboard tap/`Enter` detail popover, `Escape` closing popover while stopping propagation so active DM stays open, `"Load older messages"` button + scroll-height anchor preservation) AND reusable group seam (`conversationType="group"`: left-aligned other messages showing space-preserved `display_name`, right-aligned own omitting sender name, centered distinct `system_notice` without bubble timestamp) in `frontend/tests/unit/message-feed.test.tsx` (depends on T036, T038, T043; covers FR-021–FR-026, FR-030, FR-031, INV-5, INV-7, INV-8, SC-005, contracts/feed-integration-seam.md)
- [X] T045 [P] [US4] [GREEN] Create `frontend/src/features/messaging/components/DaySeparator.tsx` rendering centered horizontal date pill (`"Today"`, `"Yesterday"`, `"21 December 2026"`) using `--separator-surface` / `--separator-foreground` tokens (depends on T001, T044; covers FR-023, INV-5, INV-8)
- [X] T046 [P] [US4] [GREEN] Create `frontend/src/features/messaging/components/SystemNotice.tsx` rendering centered visually distinct group system notice using `--notice-surface` / `--notice-foreground` tokens with zero bubble timestamp or prohibited controls (depends on T001, T044; covers FR-022, FR-026, INV-5, INV-6, INV-8)
- [X] T047 [US4] [GREEN] Create `frontend/src/features/messaging/components/MessageBubble.tsx` rendering own right / other left bubbles (`--bubble-own*` / `--bubble-other*`), optional sender `display_name` (`truncate whitespace-pre`, strictly when `showSenderName === true`), `linkifyPlainText(body)` with `whitespace-pre-wrap break-words`, accessible 24-hour time button with hover/focus tooltip and tap/keyboard detail popover (`Escape` closes and calls `stopPropagation()`), and zero prohibited actions (depends on T001, T036, T043, T044; covers FR-019, FR-020, FR-022, FR-024, FR-025, FR-028–FR-031, INV-4–INV-8)
- [X] T048 [US4] [GREEN] Create `frontend/src/features/messaging/components/MessageFeed.tsx` implementing `MessageFeedProps` (`contracts/feed-integration-seam.md`), grouping consecutive items by local calendar day, scrolling to bottom on initial load, exposing `"Load older messages"` + `scrollTop <= 40` trigger, and preserving reading position via `useLayoutEffect` scroll-height delta compensation on prepend (depends on T044, T045, T046, T047; covers FR-021–FR-026, INV-5, INV-7, SC-005, SC-007)

### Pair 3: Mount `<MessageFeed>` & `<MessageComposer>` inside `ConversationPanel` & `AppShell`

- [X] T049 [US4] [RED] Extend `frontend/tests/unit/app-shell.test.tsx` with failing tests verifying `ConversationPanel` displays partner `@username` subtitle below `<h1>` (preserving `002` mobile focus on `<h1>` and `← Back` focus restoration), renders real DM messages via `<MessageFeed>` (`conversationType="dm"`, zero synthetic groups), shows brand-new DM empty prompt on 0-message DMs, and wires `<MessageComposer>` send + `"Load older messages"` pagination (depends on T027, T039, T048; covers FR-008, FR-014, FR-017, FR-018, FR-021–FR-026, FR-030, FR-031, INV-5, INV-7, INV-8)
- [X] T050 [US4] [GREEN] Update `frontend/src/features/shell/components/ConversationPanel.tsx` to display optional `@username` subtitle (`truncate`), accept feed body and composer slots inside the active conversation container, and preserve `002` mobile `← Back`, `titleHeadingRef` focus, and `h-dvh` overflow safety (depends on T048, T049; covers FR-008, FR-021–FR-026, FR-030, FR-031, INV-5, INV-7, INV-8)
- [X] T051 [US4] [GREEN] Connect `useMessagesInfiniteQuery` and `useSendMessage` inside `frontend/src/features/shell/AppShell.tsx` passing real DM messages (`conversationType="dm"`), `emptyPrompt="No messages yet. Say hello to start the conversation."`, pagination props, and `<MessageComposer>` into `ConversationPanel` (depends on T038, T039, T049, T050; covers FR-008, FR-014, FR-017, FR-018, FR-021, FR-026, FR-030, INV-4, INV-5, INV-7)

**Checkpoint**: User Story 4 is complete and independently verifiable — real DMs render with pure WhatsApp anatomy end-to-end and the reusable group/system-notice seam passes unit verification.

---

## Phase 7: User Story 5 (`US-30`) — Enforce strict text-only boundaries on disallowed media (Priority: P2)
**GitHub Issue**: [#39](https://github.com/Valentino-Carmona/RealTimeChat/issues/39)

**Goal**: Cleanly reject pasted, dragged, dropped, multi-file, and mixed text+media payloads (leaving existing draft untouched on mixed paste, preventing browser navigation on drop) with polite notice `"Only text messages are supported."`, and ensure zero prohibited or out-of-scope controls exist anywhere.

**Independent Test**: Attempt image-only paste, mixed text+image paste over existing draft, document drag/drop onto composer and feed, and multi-file drop confirming atomic rejection, zero uploads/insertions, zero navigation away, and `"Only text messages are supported."`; confirm zero prohibited controls exist across sidebar, header, and composer.

### Pair 1: Atomic clipboard paste media rejection

- [X] T052 [P] [US5] [RED] Extend `frontend/tests/unit/message-composer.test.tsx` with failing tests verifying image-only paste calls `preventDefault()`, leaves draft unchanged, and invokes `onMediaRejected`; mixed text+image paste over existing non-empty draft rejects the entire paste atomically without modifying the draft; pure text paste still inserts and caps at 2,000 code points; and zero prohibited inputs/buttons (file, attachment, voice, sticker, GIF, call, reaction, pin, disappearing, reply/thread, rich-text toolbar) exist in `MessageComposer` (depends on T039; covers FR-027, FR-028, INV-6, AC-5.1, AC-5.2, Edge Cases)
- [X] T053 [US5] [GREEN] Add `onPaste` media inspection (`clipboardData.files.length > 0` or any `clipboardData.items` with `kind === "file"`) inside `frontend/src/features/messaging/components/MessageComposer.tsx`, calling `event.preventDefault()` atomically before plain-text logic and invoking `onMediaRejected` (depends on T052; covers FR-027, FR-028, INV-6, R-08)

### Pair 2: Panel-wide drag/drop rejection & prohibited-controls guard

- [X] T054 [P] [US5] [RED] Extend `frontend/tests/unit/app-shell.test.tsx` with failing tests verifying dragging/dropping an image, document, audio clip, video file, or multiple files onto either the composer or anywhere inside `ConversationPanel` calls `preventDefault()` on `dragover` and `drop`, displays a single dismissible polite `role="status"` notice `"Only text messages are supported."`, creates zero uploads/messages, and asserting zero prohibited controls (including zero disabled filter chips or dead `"New group"` buttons) across sidebar, header, and active DM panel (depends on T051; covers FR-027, FR-028, INV-6, AC-5.1, AC-5.2, Edge Cases)
- [X] T055 [US5] [GREEN] Add panel-wide `onDragEnter`, `onDragOver`, and `onDrop` handlers inspecting `dataTransfer.types` (`"Files"`), `dataTransfer.files`, and `dataTransfer.items` plus the dismissible polite `"Only text messages are supported."` alert banner (wired to `MessageComposer`'s `onMediaRejected`) in `frontend/src/features/shell/components/ConversationPanel.tsx` (depends on T053, T054; covers FR-027, FR-028, INV-6, R-08)

**Checkpoint**: User Story 5 is complete and independently verifiable — all media rejection paths and absent-control guarantees pass tests.

---

## Phase 8: Polish, E2E Journeys & Cross-Cutting Validation
**GitHub Issue**: [#40](https://github.com/Valentino-Carmona/RealTimeChat/issues/40)

**Purpose**: Reconcile documented `002` E2E test deltas, run the complete `V-01`–`V-09` Playwright E2E suite against real PostgreSQL, and pass every backend and frontend CI gate.

- [X] T055a [P] Remove `VITE_ENABLE_SHELL_TEST_SEAM` env var and the obsolete seam-stripping `grep` step from `.github/workflows/ci.yml` as the `002` window test seam is retired in `003` (depends on T002, T028; covers INV-7, contracts/ui-routes.md §5)
- [X] T056 [P] Update `frontend/tests/e2e/responsive-app-shell.spec.ts` to retire `window.__RTC_SHELL_TEST_CONVERSATIONS__` / `rtc:test-conversations-change`, migrate `V-02`–`V-07` to real PostgreSQL-backed DMs (via `POST /api/v1/conversations/dm` and `POST /api/v1/__test__/seed-messages`), allow directory search `<input type="search">` and active-DM `<textarea>` while forbidding file inputs and prohibited controls, and update empty-state copy assertions at lines `293` and `308` removing `"create a new group"` per `A-006` (keeping line `290` untouched) without weakening any `002` layout/history/focus/`Escape`/unavailable-notice assertions (depends on T024, T028, T032a, T051, T055; covers FR-028, FR-031, INV-6, INV-8, A-006, contracts/ui-routes.md §5)
- [X] T057 [P] Create Playwright E2E suite `frontend/tests/e2e/direct-messages-and-text-core.spec.ts` implementing `V-01`–`V-09` from [quickstart.md](quickstart.md) against real PostgreSQL (directory discovery & self-exclusion, unique DM & pre-first-message visibility & concurrent creation & self-chat rejection, plain-text/emoji/multi-line/2,000-code-point/paste-truncation/drafts, safe `http://`/`https://` linkification & zero previews, real multi-day DM anatomy seeded via `POST /api/v1/__test__/seed-messages` + 24-hour tooltip/popover + `Escape` handling, paste/mixed-paste/drag-drop/multi-file rejection & zero prohibited controls, 120-message pagination seeded via `POST /api/v1/__test__/seed-messages` + `display_name` update propagation, `1280x720`/`390x844`/`320x640` overflow/focus/English checks plus dynamic desktop ↔ mobile resize preserving open DM and unsent composer draft, and `429` rate-limiting draft preservation with `DELETE /api/v1/__test__/rate-limits` cleanup) (depends on T032a, T055; covers US-10, US-11, US-28, US-29, US-30, SC-001–SC-009, V-01–V-09)
- [X] T058 Execute full backend quality gates (`uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy --strict app tests`, Alembic `upgrade head → downgrade 0002_hardening_idx_and_checks → upgrade head`, `uv run pytest --cov=app --cov-report=term-missing`) confirming 100% pass and coverage >= 85% (depends on T032, T032a; covers Constitution Principle VIII, SC-001–SC-003, SC-007, SC-009)
- [X] T059 Execute full frontend quality gates (`npm run lint`, `npm run typecheck`, `npm run test:coverage`, `npm run build`, and `npm run test:e2e` across `001`, updated `002`, and new `003` Playwright suites) completing `quickstart.md` `V-01`–`V-09` validation (depends on T055a, T056, T057, T058; covers Constitution Principle VIII, SC-001–SC-009, quickstart.md)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — `T001`–`T004` run in parallel (`T002` → `T002a`).
- **Foundational (Phase 2)**: Depends on Phase 1 (`T004` → `T005` → `T006`; `T007` + `T008` → `T009` → `T010`). BLOCKS all User Stories.
- **US1 — Open user directory (`US-10`, Phase 3, P1 MVP)**: Depends on Phase 2 (`T003`, `T010`).
- **US2 — Unique 1-on-1 DMs (`US-11`, Phase 4, P1)**: Backend (`T018`–`T021`) depends on Phase 2 (`T007`, `T010`) and `T012` (`get_users_by_ids`); Frontend (`T022`–`T028`) integrates `US1` (`T016`, `T017`).
- **US3 — Plain-text composing & sending (`US-28`, Phase 5, P1)**: Backend (`T029`–`T032`, `T032a`) depends on Phase 2 (`T008`, `T010`) and `T021` (`require_participant`); Frontend utilities (`T033`–`T036`) can run in parallel with `US1`/`US2` once Phase 2 finishes; `T041` depends on `T025` to serialize edits to `frontend/src/features/accounts/api.ts`.
- **US4 — Pure WhatsApp visual anatomy (`US-29`, Phase 6, P2)**: `date-format` (`T042`–`T043`) runs independently after Phase 1; `<MessageFeed>` (`T044`–`T048`) depends on `T001`, `T036`, `T038`, `T043`; `ConversationPanel`/`AppShell` wiring (`T049`–`T051`) depends on `T027`, `T039`, `T048`.
- **US5 — Strict text-only media rejection (`US-30`, Phase 7, P2)**: Paste rejection (`T052`–`T053`) depends on `T039`; panel drag/drop rejection (`T054`–`T055`) depends on `T051`, `T053`.
- **Polish & E2E Validation (Phase 8)**: Depends on `T024`, `T028`, `T032`, `T032a`, `T051`, `T055`.

### Parallel Opportunities

- **Phase 1**: `T001`, `T002`, `T003`, `T004` touch 4 distinct files — execute concurrently (`T002a` follows `T002`).
- **Phase 2**: `T007` and `T008` (separate ORM modules) run in parallel alongside `T005`→`T006`.
- **Cross-story after Phase 2**:
  - Backend `US1` (`T011`–`T014`) + Frontend `US3` pure helpers (`T033`–`T036`) + Frontend `US4` `date-format` (`T042`–`T043`) operate on completely disjoint files.
  - Within `US2`: `T023`, `T024`, `T025` run in parallel after `T022`.
  - Within `US3`: `T033`/`T035` run in parallel; `T038`/`T039a` run in parallel after their prerequisites, followed by `T040` (and `T041` after `T025`).
  - Within `US4`: `T045`/`T046` run in parallel after `T044`.
  - Within `US5`: `T052` (composer tests) and `T054` (panel tests) run in parallel once `T051` is green.
  - Within Phase 8: `T055a`, `T056`, and `T057` run in parallel.

---

## Implementation Strategy

### MVP First (Phase 1 → Phase 2 → Phase 3 `US1`)

1. Complete Setup (`T001`–`T004`) and Foundational (`T005`–`T010`).
2. Complete `US1` (`T011`–`T017`) and verify directory search independently (`GET /api/v1/users/search` + `DirectorySearch`).

### Incremental Delivery

1. Add `US2` (`T018`–`T028`) → unique DM creation, reopening, pre-first-message visibility, and direct-link safety verified.
2. Add `US3` (`T029`–`T041`) → durable plain-text sending, safe linkification, Unicode cap/paste truncation, drafts, and rate limiting verified.
3. Add `US4` (`T042`–`T051`) → pure WhatsApp feed anatomy, 24-hour time inspection, pagination scroll stability, and group/system-notice seam verified.
4. Add `US5` (`T052`–`T055`) → atomic media rejection (paste, mixed paste, drag/drop) and zero prohibited controls verified.
5. Finish Phase 8 (`T056`–`T059`) → full `V-01`–`V-09` Playwright E2E and all CI quality gates green.

---

## Notes

- Total tasks: **63** (`5` Setup, `6` Foundational, `7` US1, `11` US2, `15` US3, `10` US4, `4` US5, `5` Polish).
- Strict TDD pairs: **18 `[RED]`** test tasks paired with **30 `[GREEN]`** implementation tasks (`T005→T006`, `T011→T012`, `T013→T014`, `T015→T016/T017`, `T018→T019`, `T020→T021`, `T022→T023..T028`, `T029→T030`, `T031→T032`, `T033→T034`, `T035→T036`, `T037→T038/T039`, `T039a→T040/T041`, `T042→T043`, `T044→T045..T048`, `T049→T050/T051`, `T052→T053`, `T054→T055`).
- Zero new backend or frontend dependencies; zero new external services; zero speculative future-sprint tables or endpoints.
- Do **not** skip any `Checkpoint` or weaken existing `001`/`002` assertions outside the documented `contracts/ui-routes.md` §5 deltas.


---

## Phase 9: Convergence
**GitHub Issue**: [#49](https://github.com/Valentino-Carmona/RealTimeChat/issues/49)

- [X] T060 Key `<MessageFeed>` by `activeConversation.id` in `frontend/src/features/shell/AppShell.tsx` (rendering it only when `activeConversation` is active) and add a unit test verifying switching between two cached conversations resets scroll to the newest messages at the bottom per FR-021 (partial)
- [ ] T061 Add panel-wide `onPaste` media rejection in `frontend/src/features/shell/components/ConversationPanel.tsx` (skipping events already handled by `MessageComposer` via `event.defaultPrevented`) and add a unit test verifying pasting non-text media outside the composer inside the conversation window displays `"Only text messages are supported."` per FR-027 (partial)
