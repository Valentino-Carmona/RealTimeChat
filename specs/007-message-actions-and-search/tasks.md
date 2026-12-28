# Tasks: Message Actions and Search

**Input**: Design documents from `specs/007-message-actions-and-search/` (`spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/rest-api.md`, `contracts/websocket-protocol.md`, `contracts/ui-routes.md`, `quickstart.md`)  
**Prerequisites**: `001`–`006` implemented on disk (Alembic head `0008_blocking_and_privacy.py`); `.specify/memory/constitution.md` (v1.1.0)

**Tests**: Strict Test-Driven Development (`[RED] → [GREEN]` pairs) is MANDATORY across Foundational and every User Story per Constitution Principle VIII and the workflow specification. Write every `[RED]` test first, verify it fails before implementation, then implement the minimal `[GREEN]` code to make it pass without breaking existing `001`–`006` suites.

**Organization**: Tasks are grouped by priority-ordered User Story (`US1` = `US-31`, `US2` = `US-32`, `US3` = `US-33`, `US4` = `US-34`) to enable independent implementation and verification.

## Format: `- [ ] TXXX [P?] [USx?] [RED|GREEN?] Description with exact file path (depends on TXXX; covers FR-xxx / INV-x / Edge Case)`

- **[P]**: Can run in parallel (distinct files, no pending dependencies; never placed on a `[GREEN]` task relative to its `[RED]` predecessor)
- **[USx]**: Maps to User Story phase (`US1` = `US-31`, `US2` = `US-32`, `US3` = `US-33`, `US4` = `US-34`)
- **[RED] / [GREEN]**: Strict TDD test-first and implementation pairs

---

## Phase 1: Setup (Shared Infrastructure)
**GitHub Issue**: [#102](https://github.com/Valentino-Carmona/RealTimeChat/issues/102)

**Purpose**: Additive semantic CSS tokens and rate-limit rules shared across all `007` user stories (zero new dependencies, zero external services).

- [X] T001 [P] Add WCAG 2.2 AA light and dark semantic CSS custom properties (`--search-highlight`, `--search-highlight-foreground`, `--jump-highlight`) in `frontend/src/index.css` (covers FR-026, INV-9)
- [X] T002 [P] Add user-keyed rate-limit rules `MESSAGE_EDIT_USER_RULE` (`20/60s`), `MESSAGE_DELETE_USER_RULE` (`20/60s`), and `MESSAGE_SEARCH_USER_RULE` (`30/60s`) in `backend/app/core/rate_limit.py` (covers FR-025, INV-9, A-005)

---

## Phase 2: Foundational (Blocking Prerequisites)
**GitHub Issue**: [#103](https://github.com/Valentino-Carmona/RealTimeChat/issues/103)

**Purpose**: Database schema evolution (`0009_message_actions_and_search.py`), shared domain entities/errors/validators, WebSocket event payload extensions, conversation summary capability/deleted-preview projections, and frontend type foundations.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T003 [RED] Write Alembic round-trip (`upgrade -> downgrade -1 -> upgrade`) and PostgreSQL constraint tests verifying `edited_at`, `deleted_at`, `quoted_message_id`, `ck_messages_body_active_or_deleted`, `ck_messages_edited_after_created`, `ck_messages_deleted_after_created`, `ck_messages_no_self_quote`, and partial index `idx_messages_quoted_message_id` in `backend/tests/integration/test_migration_0009.py` (covers INV-1, INV-2, INV-7)
- [X] T004 [GREEN] Create Alembic migration `0009_message_actions_and_search.py` (`down_revision = "0008_blocking_and_privacy"`) in `backend/alembic/versions/0009_message_actions_and_search.py` and update `MessageModel` columns, check constraints, and partial index in `backend/app/modules/messaging/infrastructure/models.py` (depends on T003; covers INV-1, INV-2, INV-7)
- [X] T005 [P] [RED] Write unit tests for `QuotedMessageRecord`, extended `MessageRecord.is_deleted`, `EditMessageOutcome`, `DeleteMessageOutcome`, `MessageSearchMatch`, `MessageSearchResult`, domain errors (`MessageNotFoundError`, `MessageModificationForbiddenError`, `MessageAlreadyDeletedError`, `MessageWindowExpiredError`, `InvalidQuotedMessageError`), fixed 15-minute UTC window boundary helper, and literal `LIKE` escaping helper in `backend/tests/unit/test_message_actions_domain.py` (covers FR-001, FR-004, FR-006, FR-010, FR-011, FR-012, FR-014, INV-1, INV-2, INV-4, INV-6)
- [X] T006 [GREEN] Implement messaging domain entities in `backend/app/modules/messaging/domain/entities.py`, domain errors in `backend/app/modules/messaging/domain/errors.py`, and 15-minute UTC window + literal `LIKE` escaping helpers in `backend/app/modules/messaging/domain/validators.py` (depends on T005; covers FR-001, FR-004, FR-006, FR-010, FR-011, FR-012, FR-014, INV-1, INV-2, INV-4, INV-6)
- [X] T007 [P] [RED] Write unit tests for `QuotedMessagePayload` on `MessageItemPayload`, additive `last_message_is_deleted` and `can_modify_messages` on `ConversationSnapshotPayload`, and `MessageEditedPayload`/`MessageDeletedPayload` serialization in `backend/tests/unit/test_realtime_events.py` (covers FR-013, FR-015, FR-017, INV-8)
- [X] T008 [GREEN] Extend `backend/app/modules/realtime/domain/events.py` with `QuotedMessagePayload`, optional `quoted_message` on `MessageItemPayload`, and additive `last_message_is_deleted` and `can_modify_messages` on `ConversationSnapshotPayload` (depends on T007; covers FR-013, FR-015, FR-017, INV-8)
- [X] T009 [RED] Write integration tests verifying `ParticipantVisibility.is_read_only`, `ConversationSummary.last_message_is_deleted` (mapping deleted latest messages to `"This message was deleted"`), and neutral `can_modify_messages` (`False` when `is_blocked_between` is true with 0% block disclosure) in `backend/tests/integration/test_conversations.py` (depends on T004; covers FR-006, FR-012, FR-013, INV-4, INV-8)
- [X] T010 [GREEN] Extend `ParticipantVisibility` and `ConversationSummary` in `backend/app/modules/conversations/domain/entities.py`, update LATERAL latest-message and `can_modify_messages` SQL projections in `backend/app/modules/conversations/infrastructure/repository.py`, propagate new fields in `backend/app/modules/conversations/application/service.py`, and add additive fields to `ConversationSummaryResponse` in `backend/app/modules/conversations/api/schemas.py` (depends on T004, T008, T009; covers FR-006, FR-012, FR-013, INV-4, INV-8)
- [X] T011 [P] [RED] Write frontend unit tests for additive messaging/conversation/realtime types, `isWithinEditDeleteWindow(createdAtIso, nowMs)` boundary checks, `toConversationSummary` mapping (`lastMessageIsDeleted`, `canModifyMessages`), `toCachedSummary` snapshot propagation (`last_message_is_deleted`, `can_modify_messages`), and `useDraftStore` `replyTargets` state & helpers (`setReplyTarget`, `clearReplyTarget`, `updateReplyTargetSnippet`, `clearAllDrafts`) in `frontend/tests/unit/message-validation.test.ts` (covers FR-002, FR-004, FR-011, FR-013, FR-018, INV-1, INV-7)
- [X] T012 [GREEN] Update frontend types, validation helpers, summary mappers, `toCachedSummary` snapshot propagation (`last_message_is_deleted`, `can_modify_messages`), and `useDraftStore` `replyTargets` state & helpers in `frontend/src/features/messaging/types.ts`, `frontend/src/features/messaging/validation.ts`, `frontend/src/features/messaging/draft-store.ts`, `frontend/src/features/conversations/types.ts`, `frontend/src/features/conversations/api.ts`, `frontend/src/features/shell/conversation-data.tsx`, `frontend/src/features/realtime/types.ts`, and `frontend/src/features/realtime/event-handlers.ts` (depends on T011; covers FR-002, FR-004, FR-011, FR-013, FR-018, INV-1, INV-7)

**Checkpoint**: Foundation ready — migration `0009` applied, domain/realtime/conversation contracts extended, and frontend types aligned. User story implementation can now proceed.

---

## Phase 3: User Story 1 - Edit own messages within 15 minutes (Priority: P1) 🎯 MVP
**GitHub Issue**: [#104](https://github.com/Valentino-Carmona/RealTimeChat/issues/104)

*Maps to `US-31` (5 SP, High).*

**Goal**: Allow message authors to edit their own non-deleted messages within 15 minutes of server-recorded UTC `created_at` with `"Edited"` label, live multi-device/partner sync, identical-text no-op handling, plain-text validation rollback, and authoritative 15-minute/authorship/read-only/discreet-blocked-DM enforcement.

**Independent Test**: Sign in as User A (2 tabs) and User B in an active DM; edit a message within 15 minutes verifying chronological position, `"Edited"` label, live sync across tabs and partner, sidebar preview update, identical-text no-op, empty/2,001-char rejection with rollback, >15-minute rejection (including after an earlier edit), and neutral refusal for non-authors, read-only conversations, and blocked DMs (`V-01`, `V-02`, `V-04`, `V-09`).

- [X] T013 [US1] [RED] Write backend integration tests for `PATCH /api/v1/conversations/{conversation_id}/messages/{message_id}` covering valid edit within 15 min (`edited_at` set, `created_at` immutable, live `message_edited` WS broadcast across tabs and partner, latest-message sidebar preview update, non-latest edit keeping preview unchanged), identical trimmed text no-op (no `edited_at`, no WS event), empty/whitespace/>2,000-char rejection with rollback (`422`), exact 15-min boundary & non-extending window after prior edit (`409 message_window_expired`), non-author (`403`), read-only seam (`403`), discreet blocked-DM lock for both blocker and blocked user (`403 message_modification_forbidden` with 0% block disclosure), auth/non-participant isolation (`401`/`404`), and rate limiting (`429` + `Retry-After`) in `backend/tests/integration/test_message_actions_and_search.py` (depends on T002, T006, T010; covers FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-013, FR-024, FR-025, INV-1, INV-3, INV-4, INV-6, INV-8, INV-9, Edge Cases: late open-box edit, exact 15-min boundary, identical edit, blocked-DM discreetness)
- [X] T014 [US1] [GREEN] Implement row-locked `edit_message` in `backend/app/modules/messaging/infrastructure/repository.py`, `edit_message` orchestration + post-commit `message_edited` WS publish in `backend/app/modules/messaging/application/service.py`, `EditMessageRequest` and additive `MessageItemResponse` fields in `backend/app/modules/messaging/api/schemas.py`, and `PATCH /{conversation_id}/messages/{message_id}` in `backend/app/modules/messaging/api/router.py` (depends on T013; covers FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-013, FR-024, FR-025, INV-1, INV-3, INV-4, INV-6, INV-8, INV-9)
- [X] T015 [P] [US1] [RED] Write frontend unit tests for `applyRealtimeServerEvent` handling live `message_edited` (updating `["messages", id]` cache, referencing quote snippets, active draft reply target snippet, and sidebar preview only when `updated_preview !== null`) and `applyUserBlockedToCache` / `applyUserUnblockedToCache` (`can_modify_messages: false` on block and invalidating/refetching `CONVERSATIONS_QUERY_KEY` on unblock for mutual-block accuracy) in `frontend/tests/unit/realtime-message-lifecycle.test.ts` (depends on T012; covers FR-003, FR-006, FR-012, FR-013, FR-017, FR-024, INV-4, INV-8)
- [X] T016 [US1] [GREEN] Wire live `message_edited` cache reconciliation in `frontend/src/features/realtime/event-handlers.ts`, update `applyUserBlockedToCache` / `applyUserUnblockedToCache` (`can_modify_messages` update/invalidation) in `frontend/src/features/blocking/api.ts`, and add `useEditMessage` mutation hook in `frontend/src/features/messaging/api.ts` (depends on T015; covers FR-003, FR-006, FR-012, FR-013, FR-017, FR-024, INV-4, INV-8)
- [X] T017 [P] [US1] [RED] Write frontend unit tests for `MessageActionMenu` (dynamic 15-min window evaluation on open, author-only & `canModifyMessages` gating, keyboard Arrow/`Escape` focus restoration) and `InlineMessageEditor` (pre-filled text, 2,000-code-point counter/paste cap, atomic media-paste rejection, identical trimmed text no-op, `Enter`/`Shift+Enter`/`Escape` cancel leaving main composer draft untouched, inline `role="alert"` error preserving prior text, subtle `"Edited"` label in `MessageBubble`) in `frontend/tests/unit/message-actions.test.tsx` (depends on T012; covers FR-002, FR-003, FR-004, FR-005, FR-006, FR-007, FR-025, FR-026, INV-1, INV-3, INV-4, INV-9, Edge Cases: Cancel/Escape draft preservation, identical edit, 320px/44px/Escape)
- [X] T018 [US1] [GREEN] Create `frontend/src/features/messaging/components/MessageActionMenu.tsx` and `frontend/src/features/messaging/components/InlineMessageEditor.tsx`, and integrate inline editing, `"Edited"` metadata label, and `Escape` overlay guard across `frontend/src/features/messaging/components/MessageBubble.tsx`, `frontend/src/features/messaging/components/MessageFeed.tsx`, and `frontend/src/features/shell/AppShell.tsx` (depends on T016, T017; covers FR-002, FR-003, FR-004, FR-005, FR-006, FR-007, FR-025, FR-026, INV-1, INV-3, INV-4, INV-9)

**Checkpoint**: User Story 1 (`US-31`) is fully functional, live-synchronized, and independently testable end-to-end (MVP increment).

---

## Phase 4: User Story 2 - Delete own messages within 15 minutes (Priority: P1)
**GitHub Issue**: [#105](https://github.com/Valentino-Carmona/RealTimeChat/issues/105)

*Maps to `US-32` (3 SP, High).*

**Goal**: Allow message authors to permanently delete their own non-deleted messages within 15 minutes of `created_at` after explicit confirmation, erasing original text in PostgreSQL, replacing the bubble in place with `"This message was deleted"`, suppressing `"You: "` in deleted sidebar previews, locking the message as terminal, and syncing live across all active sessions.

**Independent Test**: Initiate Delete and cancel (Cancel/backdrop/`Escape`) verifying no-op; confirm Delete within 15 minutes verifying immediate `"This message was deleted"` in place for all viewers, sidebar preview `"This message was deleted"` without `"You: "` prefix, terminal rejection on subsequent edit/delete, >15-minute rejection, and neutral refusal for non-authors, read-only conversations, and blocked DMs (`V-02`, `V-03`, `V-04`, `V-09`).

- [X] T019 [US2] [RED] Extend `backend/tests/integration/test_message_actions_and_search.py` with integration tests for `DELETE /api/v1/conversations/{conversation_id}/messages/{message_id}` covering valid deletion within 15 min (DB `body == ''`, `edited_at IS NULL`, `deleted_at IS NOT NULL`, API `body == "This message was deleted"`, `is_deleted == True`, live `message_deleted` WS broadcast, latest-message sidebar preview `"This message was deleted"` with `last_message_is_deleted == True`), terminal lock rejecting subsequent `PATCH`/`DELETE` (`409 message_already_deleted`), 15-min expiry (`409 message_window_expired`), non-author / read-only seam / discreet blocked-DM lock (`403 message_modification_forbidden`), auth/non-participant isolation (`401`/`404`), and rate limiting (`429` + `Retry-After`) (depends on T014; covers FR-001, FR-008, FR-009, FR-010, FR-011, FR-012, FR-013, FR-024, FR-025, INV-1, INV-2, INV-4, INV-6, INV-8, INV-9, Edge Cases: late delete, terminal state, latest-message delete preview, blocked-DM discreetness)
- [X] T020 [US2] [GREEN] Implement row-locked `delete_message` in `backend/app/modules/messaging/infrastructure/repository.py`, `delete_message` orchestration + post-commit `message_deleted` WS publish in `backend/app/modules/messaging/application/service.py`, `DeleteMessageResponse` in `backend/app/modules/messaging/api/schemas.py`, and `DELETE /{conversation_id}/messages/{message_id}` in `backend/app/modules/messaging/api/router.py` (depends on T019; covers FR-001, FR-008, FR-009, FR-010, FR-011, FR-012, FR-013, FR-024, FR-025, INV-1, INV-2, INV-4, INV-6, INV-8, INV-9)
- [X] T021 [P] [US2] [RED] Extend `frontend/tests/unit/realtime-message-lifecycle.test.ts` and `frontend/tests/unit/shell-sidebar-rows.test.tsx` with unit tests for live `message_deleted` cache reconciliation (in-place `"This message was deleted"`, clearing `editedAt`, updating referencing quotes to `is_deleted: true` / `body_snippet: null`, clearing active reply target in `useDraftStore`, setting `last_message_is_deleted: true` on sidebar preview) and `ShellSidebar` omitting `"You: "` prefix when `lastMessageIsDeleted === true` while keeping `"You: "` on own non-deleted messages (depends on T016; covers FR-009, FR-013, FR-017, FR-024, INV-2, INV-8, Clarification #3)
- [X] T022 [US2] [GREEN] Wire live `message_deleted` cache reconciliation in `frontend/src/features/realtime/event-handlers.ts`, add `useDeleteMessage` mutation hook in `frontend/src/features/messaging/api.ts`, and update `frontend/src/features/shell/components/ShellSidebar.tsx` to suppress `"You: "` prefix when `conversation.lastMessageIsDeleted` is true (depends on T021; covers FR-009, FR-013, FR-017, FR-024, INV-2, INV-8)
- [X] T023 [P] [US2] [RED] Extend `frontend/tests/unit/message-actions.test.tsx` with unit tests for `DeleteMessageDialog` (focus trap, Cancel/backdrop/`Escape` no-op with focus restoration, confirm invoking delete, `role="alert"` error handling) and deleted `MessageBubble` anatomy (neutral `"This message was deleted"`, timestamp preserved, `"Edited"` hidden, action menu absent) (depends on T018; covers FR-008, FR-009, FR-010, FR-011, FR-012, FR-025, FR-026, INV-2, INV-9, Edge Cases: Cancel/Escape confirmation, focus trap)
- [X] T024 [US2] [GREEN] Create `frontend/src/features/messaging/components/DeleteMessageDialog.tsx` and wire Delete action, confirmation modal, error alert, `Escape` guard, and terminal deleted bubble rendering across `frontend/src/features/messaging/components/MessageBubble.tsx`, `frontend/src/features/messaging/components/MessageFeed.tsx`, and `frontend/src/features/shell/AppShell.tsx` (depends on T022, T023; covers FR-008, FR-009, FR-010, FR-011, FR-012, FR-025, FR-026, INV-2, INV-9)

**Checkpoint**: User Stories 1 (`US-31`) AND 2 (`US-32`) are both independently complete and verified; terminal deletion is ready for `US-33` quoted-reply deletion updates.

---

## Phase 5: User Story 3 - Reply by quoting a specific message (Priority: P2)
**GitHub Issue**: [#106](https://github.com/Valentino-Carmona/RealTimeChat/issues/106)

*Maps to `US-33` (5 SP, Medium; depends on `US-32` for live deletion updates).*

**Goal**: Allow active participants (and discreetly isolated blocked users) to reply quoting any visible non-deleted message, displaying `"You"` vs live `display_name` + snippet above the composer and reply bubble, supporting draft cancellation and per-conversation preservation, smooth cross-page jump-and-highlight (never exposing cleared/hidden history), and live updates when the original is edited or deleted.

**Independent Test**: Select Reply on a message, dismiss the composer preview verifying typed draft text remains standalone; select Reply again, switch conversations and back verifying target preservation; send quoted reply verifying `"You"` vs live `display_name` and snippet; click preview to auto-load older page, scroll, and highlight original; edit then delete original verifying live quote updates; verify deleted/invisible originals cannot be quoted or leaked (`V-05`, `V-06`).

- [X] T025 [US3] [RED] Extend `backend/tests/integration/test_message_actions_and_search.py` with integration tests for quoted replies covering `POST .../messages` with `quoted_message_id` (`201`, `quoted_message` projection with live `display_name` reflecting `US-04` rename, `message_created` WS payload with per-viewer `quoted_message`), rejecting already-deleted / cross-conversation / non-existent / cleared-cutoff `quoted_message_id` (`400 invalid_quoted_message`), discreet blocked-DM quoted replies by blocked user (`visible_only_to_user_id == sender_id`, never delivered to blocker during or after block), `GET .../messages` returning updated `body_snippet` after original edit and `is_deleted: true, body_snippet: null` after original delete, and `is_visible_to_viewer: false, body_snippet: null` when original precedes viewer's DM clear cutoff (depends on T020; covers FR-001, FR-010, FR-014, FR-015, FR-016, FR-017, FR-024, INV-2, INV-6, INV-7, INV-8, Clarifications #2 & #4, Edge Cases: quoting deleted message, editing/deleting quoted original, cleared-original visibility)
- [X] T026 [US3] [GREEN] Extend `SendMessageRequest` with optional `quoted_message_id`, add `QuotedMessageResponse` to `backend/app/modules/messaging/api/schemas.py`, implement quoted-target validation & per-viewer `LEFT JOIN` projection in `backend/app/modules/messaging/infrastructure/repository.py`, and propagate per-viewer `QuotedMessagePayload` in `backend/app/modules/messaging/application/service.py` and `backend/app/modules/messaging/api/router.py` (depends on T025; covers FR-001, FR-010, FR-014, FR-015, FR-016, FR-017, FR-024, INV-2, INV-6, INV-7, INV-8)
- [X] T027 [P] [US3] [RED] Write frontend unit tests in `frontend/tests/unit/quoted-replies.test.tsx` covering `QuotedReplyBanner` (`"You"` vs `display_name`, Cancel reply button leaving text draft intact, switch preservation, Clear/Hide/Block/send cleanup), `QuotedMessagePreview` (`"You"` vs live `display_name`, clickable jump button, deleted state `"This message was deleted"`, unavailable state `"Original message unavailable"` with zero hidden text), and `applyRealtimeServerEvent` preserving `quoted_message` (and additive lifecycle fields `edited_at`, `is_deleted`, `deleted_at`) on live `message_created` events (depends on T024; covers FR-014, FR-015, FR-016, FR-017, FR-018, FR-024, FR-026, INV-7, INV-8, INV-9, Clarifications #4 & #5, Edge Cases: dismiss draft preservation, switch preservation, deleted/unavailable quote)
- [X] T028 [US3] [GREEN] Create `frontend/src/features/messaging/components/QuotedReplyBanner.tsx` and `frontend/src/features/messaging/components/QuotedMessagePreview.tsx`, update `applyMessageCreatedToMessagesCache` in `frontend/src/features/realtime/event-handlers.ts` to preserve `quoted_message` and additive lifecycle fields (`edited_at`, `is_deleted`, `deleted_at`), update `useSendMessage` in `frontend/src/features/messaging/api.ts`, clear reply targets on Clear/Hide/Block in `frontend/src/features/conversations/api.ts` and `frontend/src/features/blocking/api.ts`, and wire Reply menu action, composer banner, bubble quote preview, and cross-page jump-and-highlight (`fetchNextPage` loop + 2s `data-highlighted="true"` + unavailable-original polite status notice) across `frontend/src/features/messaging/components/MessageComposer.tsx`, `frontend/src/features/messaging/components/MessageBubble.tsx`, `frontend/src/features/messaging/components/MessageFeed.tsx`, and `frontend/src/features/shell/AppShell.tsx` (depends on T026, T027; covers FR-014, FR-015, FR-016, FR-017, FR-018, FR-024, FR-026, INV-7, INV-8, INV-9)

**Checkpoint**: User Story 3 (`US-33`) is independently complete and verified end-to-end alongside `US-31` and `US-32`.

---

## Phase 6: User Story 4 - Search messages within the currently open conversation (Priority: P2)
**GitHub Issue**: [#107](https://github.com/Valentino-Carmona/RealTimeChat/issues/107)

*Maps to `US-34` (5 SP, Medium; closes `US-13` S2 for cleared DMs and defines group visibility handoff).*

**Goal**: Provide single-conversation case-insensitive literal substring search inside the currently open conversation with exact `"X of Y"` match counting, deterministic Next/Previous stepping across older visible pages, pure-JSX `<mark>` highlighting, strict exclusion of cleared/deleted/blocked-isolated/other-conversation messages, clear zero-match handling, and preserved non-global sidebar search.

**Independent Test**: Search words/phrases (including special characters) across multi-page history verifying `"1 of 3"` counter, Next/Previous auto-loading and highlighting, zero-match notice, deleted-message & placeholder exclusion, cleared-DM exclusion for clearing user only, blocked-isolated scoping, switch/Back search auto-close, and zero message-body matches in sidebar search (`V-07`, `V-08`, `V-09`).

- [X] T029 [US4] [RED] Extend `backend/tests/integration/test_message_actions_and_search.py` with integration tests for `GET /api/v1/conversations/{conversation_id}/messages/search` covering case-insensitive literal substring matching (including `%`, `_`, `\`, `*`, `.`, `+`, `?`, `[`, `(`, `^`, `$`), newest-first deterministic ordering (`created_at DESC, seq DESC`), empty/whitespace query returning `0` matches, `>200`-char query returning `422`, strict exclusion of deleted messages and `"This message was deleted"`, strict exclusion of cleared DM messages (`US-13` S2) while partner still sees all matches, strict exclusion of blocked-isolated messages from blocker while visible to blocked sender, zero cross-conversation leakage, auth/non-participant isolation (`401`/`404`), rate limiting (`429` + `Retry-After`), and verification that `GET /api/v1/search` never returns message body matches (depends on T020; covers FR-001, FR-019, FR-020, FR-021, FR-022, FR-023, FR-025, INV-5, INV-6, INV-9, Edge Cases: literal special chars, empty/whitespace, deleted/placeholder exclusion, cleared DM, blocked-isolated search)
- [X] T030 [US4] [GREEN] Implement `search_messages` reusing `apply_message_visibility_cutoff` + `deleted_at IS NULL` + literal `LIKE ... ESCAPE '\'` in `backend/app/modules/messaging/infrastructure/repository.py`, `search_messages` with `MESSAGE_SEARCH_USER_RULE` in `backend/app/modules/messaging/application/service.py`, `MessageSearchMatchResponse` / `MessageSearchResponse` in `backend/app/modules/messaging/api/schemas.py`, and `GET /{conversation_id}/messages/search` in `backend/app/modules/messaging/api/router.py` (depends on T029; covers FR-001, FR-019, FR-020, FR-021, FR-022, FR-023, FR-025, INV-5, INV-6, INV-9)
- [X] T031 [P] [US4] [RED] Write frontend unit tests in `frontend/tests/unit/conversation-search.test.tsx` covering pure-JSX `linkifyPlainText` with `highlightQuery` (`<mark data-search-match="true">` preserving clickable `http://`/`https://` links, literal formatting symbols, and special regex characters), `ConversationSearchBar` (`250ms` debounce, empty/whitespace no-op, `"1 of 3"` counter, cyclic Next/Previous stepping, `"No matches found"` with disabled buttons, `429`/network error alert, Close/`Escape` clearing highlights and restoring focus), and automatic search reset on conversation switch / mobile Back (depends on T012; covers FR-019, FR-020, FR-021, FR-022, FR-023, FR-025, FR-026, INV-5, INV-9, Clarification #5, Edge Cases: zero matches, close cleanup, switch reset, Escape isolation)
- [X] T032 [US4] [GREEN] Extend `frontend/src/features/messaging/linkify.tsx` with pure-JSX literal search highlighting, add `useMessageSearchQuery` in `frontend/src/features/messaging/api.ts`, create `frontend/src/features/messaging/components/ConversationSearchBar.tsx`, add search-query invalidation on live `message_created`/`message_edited`/`message_deleted` in `frontend/src/features/realtime/event-handlers.ts`, and wire header Search toggle, `ConversationSearchBar`, cross-page match loading/scrolling, active-match highlighting, and switch/Back auto-close across `frontend/src/features/shell/components/ConversationPanel.tsx`, `frontend/src/features/messaging/components/MessageBubble.tsx`, `frontend/src/features/messaging/components/MessageFeed.tsx`, and `frontend/src/features/shell/AppShell.tsx` (depends on T028, T030, T031; covers FR-019, FR-020, FR-021, FR-022, FR-023, FR-025, FR-026, INV-5, INV-9)

**Checkpoint**: All four User Stories (`US-31`–`US-34`) are independently complete and integrated.

---

## Phase 7: Polish & Cross-Cutting Concerns
**GitHub Issue**: [#108](https://github.com/Valentino-Carmona/RealTimeChat/issues/108)

**Purpose**: Full end-to-end Playwright verification across desktop and `320px` mobile viewports, WCAG 2.2 AA & multi-tab checks, and execution of all `quickstart.md` quality gates.

- [X] T033 [RED] Write Playwright end-to-end test suite covering `quickstart.md` scenarios `V-01` through `V-10` (15-min edit/delete, live multi-tab & partner sync, sidebar `"You: "` suppression on deleted latest message, 15-min expiry via `POST /api/v1/__test__/seed-messages`, discreet blocked-DM lock, quoted reply draft/cancel/switch/cross-page jump/live edit & delete updates, in-conversation search across pages/cleared DM/deleted exclusion/zero global sidebar body search, `320px` mobile zero overflow, WCAG 2.2 AA `44x44px` targets, focus trap & `Escape` isolation, and zero prohibited controls) in `frontend/tests/e2e/message-actions-and-search.spec.ts` (depends on T032; covers US-31, US-32, US-33, US-34, SC-001, SC-002, SC-003, SC-004, SC-005, SC-006)
- [X] T034 [GREEN] Resolve any integration, responsive layout, focus-management, or cross-browser defects exposed by `frontend/tests/e2e/message-actions-and-search.spec.ts` across affected `backend/` and `frontend/` files without weakening assertions (depends on T033; covers SC-001, SC-002, SC-003, SC-004, SC-005, SC-006)
- [X] T035 Execute complete `specs/007-message-actions-and-search/quickstart.md` validation gate (Alembic `upgrade head -> downgrade -1 -> upgrade head`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy --strict app tests`, `uv run pytest --cov=app`, `npm run lint`, `npm run typecheck`, `npm run test:coverage`, and full `npm run test:e2e` across `001`–`007` suites) confirming 100% green checks and zero regressions (depends on T034; covers SC-001, SC-002, SC-003, SC-004, SC-005, SC-006, Constitution Principle VIII)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1: `T001`–`T002`)**: No dependencies — start immediately in parallel.
- **Foundational (Phase 2: `T003`–`T012`)**: Depends on Setup; BLOCKS all User Stories.
- **User Story 1 (`US-31`, Phase 3: `T013`–`T018`)**: Depends on Phase 2 — establishes `MessageActionMenu` and `test_message_actions_and_search.py`.
- **User Story 2 (`US-32`, Phase 4: `T019`–`T024`)**: Depends on Phase 3 (extends `MessageActionMenu`, `MessageBubble`, and `test_message_actions_and_search.py`) — establishes terminal deletion required by `US-33`.
- **User Story 3 (`US-33`, Phase 5: `T025`–`T028`)**: Depends on Phase 4 (`US-32` deletion updates referencing quoted previews).
- **User Story 4 (`US-34`, Phase 6: `T029`–`T032`)**: Backend (`T029`–`T030`) can start as soon as `T020` completes; frontend (`T031`–`T032`) integrates cleanly after `T028` (`MessageBubble` / `MessageFeed` / `AppShell`).
- **Polish & Cross-Cutting (Phase 7: `T033`–`T035`)**: Depends on Phases 3–6 completing.

### Parallel Opportunities

- **Phase 1**: `T001` (`frontend/src/index.css`) and `T002` (`backend/app/core/rate_limit.py`) run in parallel.
- **Phase 2**: Once `T003` starts, `T005` (backend domain unit tests), `T007` (realtime event unit tests), and `T011` (frontend validation/type unit tests) run in parallel across distinct files.
- **Within User Story 1**: `T015` (realtime lifecycle unit tests) and `T017` (UI action-menu/editor unit tests) run in parallel while backend `T013`–`T014` execute.
- **Within User Story 2**: `T021` (realtime/sidebar unit tests) and `T023` (delete dialog/bubble unit tests) run in parallel alongside backend `T019`–`T020`.
- **Within User Story 3 & 4**: Frontend `[RED]` unit tests (`T027`, `T031`) run in parallel with backend integration `[RED]`/`[GREEN]` pairs (`T025`–`T026`, `T029`–`T030`).

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 (`T001`–`T002`) and Phase 2 (`T003`–`T012`).
2. Complete Phase 3 (`US-31`: `T013`–`T018`).
3. **STOP and VALIDATE**: Run backend integration tests + frontend unit tests for 15-minute message editing (`V-01`, `V-02`, `V-04`).

### Incremental Delivery

1. Phase 1 + Phase 2 → Schema `0009` and shared contracts ready.
2. Phase 3 (`US-31`) → 15-minute editing live-synced (MVP).
3. Phase 4 (`US-32`) → 15-minute terminal deletion + neutral sidebar preview.
4. Phase 5 (`US-33`) → Quoted replies with cross-page jump-and-highlight and live edit/delete updates.
5. Phase 6 (`US-34`) → Visibility-safe single-conversation search closing `US-13` S2.
6. Phase 7 (`T033`–`T035`) → Full Playwright E2E (`V-01`–`V-10`) and complete `quickstart.md` CI parity gate.


---

## Phase 8: Convergence
**GitHub Issue**: [#116](https://github.com/Valentino-Carmona/RealTimeChat/issues/116)

- [X] T036 [CRITICAL] Enforce `visible_only_to_user_id` isolation on `QuotedMessagePayload` in `MessagingService.send_message` (`backend/app/modules/messaging/application/service.py` and `backend/app/modules/messaging/infrastructure/repository.py`) with a post-unblock live WebSocket integration test per Constitution III (partial)
- [X] T037 Exclude participants whose DM clear cutoff (`cleared_at`, `cleared_before_seq`) hides the edited or deleted message from `recipient_ids` in `MessagingRepository._resolve_latest_for_viewers` (`backend/app/modules/messaging/infrastructure/repository.py`) with a cleared-DM live WebSocket integration test per FR-003, FR-009, INV-8 (partial)
- [X] T038 Reset `last_message_is_deleted: false` in `useSendMessage.onSuccess` conversation cache updates (`frontend/src/features/messaging/api.ts`) so newly sent messages after a deleted latest message immediately preserve the `"You: "` sidebar prefix per FR-013 (partial)
- [X] T039 Hydrate viewer-scoped `quoted_message` on the `MessageRecord` returned by `MessagingRepository.edit_message` (`backend/app/modules/messaging/infrastructure/repository.py`) when editing a message that quotes an earlier message per contracts/rest-api.md §1.1 (partial)
- [X] T040 Add `whitespace-pre` to quote author labels in `frontend/src/features/messaging/components/QuotedReplyBanner.tsx` and `frontend/src/features/messaging/components/QuotedMessagePreview.tsx` to preserve internal spaces in `display_name` per contracts/ui-routes.md §4.1 (partial)
