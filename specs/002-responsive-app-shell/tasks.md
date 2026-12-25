# Tasks: Responsive App Shell

**Input**: Design documents from `specs/002-responsive-app-shell/`  
**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/ui-routes.md](contracts/ui-routes.md), [contracts/conversation-data-seam.md](contracts/conversation-data-seam.md), [quickstart.md](quickstart.md)

**Tests**: Strict Test-Driven Development (`[RED] → [GREEN]`) is enforced across all Foundational logic and User Stories (`US1`–`US3`). Write each `[RED]` test FIRST and verify it fails before implementing its dependent `[GREEN]` task. Do **not** modify any existing `001-accounts-and-sessions` unit or Playwright E2E test assertions.

**Organization**: Tasks are grouped by phase (`Setup`, `Foundational`, `US1` [P1 MVP], `US2` [P1], `US3` [P2], `Polish & Cross-Cutting Validation`) so every User Story can be verified independently.

## Format: `- [ ] TXXX [P?] [USx?] [RED|GREEN?] Description with exact file path (depends on ...; covers ...)`

- **[P]**: Can run in parallel with sibling tasks operating on distinct files (never parallel with its own `[RED]` prerequisite).
- **[USx]**: User Story label (`US1`, `US2`, `US3`) for story-phase tasks only.
- **[RED] / [GREEN]**: Strict TDD pair markers (`[GREEN]` always depends on its `[RED]` task).
- **Path Conventions**: Frontend SPA lives under `frontend/src/` and `frontend/tests/`; CI lives under `.github/workflows/ci.yml`. `backend/` and `SettingsPage.tsx` remain untouched.

---

## Phase 1: Setup (Configuration & E2E Seam Environment)
**GitHub Issue**: [#19](https://github.com/Valentino-Carmona/RealTimeChat/issues/19)

**Purpose**: Document and wire the build-time-gated `VITE_ENABLE_SHELL_TEST_SEAM` flag solely for E2E verification while keeping production builds free of test hooks.

- [ ] T001 Document the optional E2E-only `VITE_ENABLE_SHELL_TEST_SEAM` variable (commented out / unset by default for production) in `frontend/.env.example` (covers FR-016, INV-5)
- [ ] T002 [P] Add `VITE_ENABLE_SHELL_TEST_SEAM: "true"` exclusively to the `e2e` job `env:` block in `.github/workflows/ci.yml` and add a post-build step in the `frontend` job failing if `__RTC_SHELL_TEST_CONVERSATIONS__` appears anywhere in `dist/` (covers FR-016, INV-5, SC-003)

---

## Phase 2: Foundational (Blocking Hooks & Conversation-Data Seam)
**GitHub Issue**: [#20](https://github.com/Valentino-Carmona/RealTimeChat/issues/20)

**Purpose**: Build and TDD-verify the two shared primitives required by every User Story: `useViewportMode` (`A-001` = `768px` / Tailwind `md`) and `ConversationDataProvider` / `useConversations()` (`contracts/conversation-data-seam.md`).

**⚠️ CRITICAL**: Complete Phase 2 before starting User Story implementation.

- [ ] T003 [P] [RED] Write failing unit tests for `useViewportMode` covering `767px` (`"mobile"`), `768px` (`"desktop"`), dynamic `matchMedia` change events, listener cleanup on unmount, and `window.innerWidth` resize fallback when `window.matchMedia` is absent in `frontend/tests/unit/use-viewport-mode.test.tsx` (covers FR-003, FR-006, FR-009, INV-2, A-001)
- [ ] T004 [P] [GREEN] Implement `useViewportMode` hook backed by `window.matchMedia("(min-width: 768px)")` with `window.innerWidth >= 768` fallback and cleanup in `frontend/src/features/shell/use-viewport-mode.ts` (depends on T003; covers FR-003, FR-006, FR-009, INV-2, A-001)
- [ ] T005 [P] [RED] Write failing unit tests for `ConversationDataProvider` and `useConversations` covering default frozen `[]` when unprovided, provider context override, `VITE_ENABLE_SHELL_TEST_SEAM` normalization (rejecting non-arrays, missing/blank `id` or `title`, deduplicating duplicate `id`s keeping first entry), and live `"rtc:test-conversations-change"` updates in `frontend/tests/unit/conversation-data.test.tsx` (covers FR-015, FR-016, INV-5)
- [ ] T006 [P] [GREEN] Implement `ConversationSummary`, `ConversationDataProvider`, `useConversations`, and build-time-gated `VITE_ENABLE_SHELL_TEST_SEAM` window seam (reading `import.meta.env.VITE_ENABLE_SHELL_TEST_SEAM === "true"` inside the hook/helper — never hoisted to a module-top-level constant — so `vi.stubEnv` works cleanly in `T005` while Vite still dead-code-eliminates production builds; includes global `ImportMetaEnv`/`Window` type augmentation) in `frontend/src/features/shell/conversation-data.tsx` (depends on T005; covers FR-015, FR-016, INV-5)

**Checkpoint**: Foundation ready — `useViewportMode` and `ConversationDataProvider` pass unit tests and User Story phases can begin.

---

## Phase 3: User Story 1 — Desktop split view displays sidebar and active conversation together (Priority: P1) 🎯 MVP
**GitHub Issue**: [#21](https://github.com/Valentino-Carmona/RealTimeChat/issues/21)

**Goal**: Deliver the simultaneous desktop split view (`>= 768px`), persistent `AppShell` layout route, authoritative header identity continuity, URL-synced active selection with zero chat-to-chat history stack, idempotent re-selection, `Escape` deselection, unavailable-conversation redirect with dismissible neutral notice, `AuthGuard` / multi-tab sign-out protection, and `HomePage.tsx` / `SettingsPage.tsx` backward compatibility.

**Independent Test**: Supply sample conversations via `ConversationDataProvider` on a desktop viewport (`>= 768px`), select a conversation to confirm both sidebar and right panel render side by side with active `aria-current="page"`, switch to a second conversation verifying history replacement (`fromList` preserved, single Back returns to `/`), re-select the active conversation idempotently, test `Escape` outside vs. inside text inputs, navigate to unknown/malformed/removed conversation IDs verifying redirect + dismissible neutral notice, verify `/settings` display-name update returns to `/`, and verify unauthenticated/loading/sign-out states expose zero private data.

### Pair 1: Desktop split layout, identity header & truncation

- [ ] T007 [US1] [RED] Write failing unit tests for desktop (`>= 768px`) split layout rendering `<aside aria-label="Conversations">` and `<main>` simultaneously with zero overlap, sidebar `<header>` displaying `user.display_name` as the first `<p>` with `truncate whitespace-pre` (preserving consecutive internal spaces and 50-code-point/emoji/unspaced strings), immutable `@username` preserving original casing, `<nav aria-label="Account actions">` with `flex-wrap`, `"Account settings"` link (`/settings`), `"Sign out"` button (showing `"Signing out..."` while pending), `<nav aria-label="Conversation list">` with `aria-current="page"` on active row, minimal `"No conversations yet"` heading (`<h2>` on desktop, `<h1>` on mobile) when `conversations.length === 0`, right-panel `<h1>` showing active conversation title (with no Back button on desktop), `>= 44px` control heights (`min-h-11`), English-only labels, and zero fake/prohibited controls in `frontend/tests/unit/app-shell.test.tsx` (depends on T004, T006; covers FR-003, FR-004, FR-017, FR-018, FR-020, FR-023, INV-2, INV-4, INV-5, AC-1.1, Edge Case: long display names & titles)
- [ ] T008 [P] [US1] [GREEN] Create `ShellSidebar` with account `<header>` (`min-w-0`, `truncate whitespace-pre` on first `<p>`, `truncate` on `@username`, `flex-wrap` on `<nav aria-label="Account actions">`, `shrink-0` `Account settings` link & `Sign out` button), minimal `"No conversations yet"` heading (`<h2>` on desktop, `<h1>` on mobile) when `conversations.length === 0` so `001` unit suites remain green at the Phase 3 checkpoint (Phase 5 adds `EmptyStatePanel` calm guidance), and conversation list `<nav aria-label="Conversation list">` using `min-h-11` button rows and optional `onRegisterItemRef` callback in `frontend/src/features/shell/components/ShellSidebar.tsx` (depends on T007; covers FR-003, FR-004, FR-017, FR-018, FR-020, FR-023, INV-2, INV-4, INV-5)
- [ ] T009 [P] [US1] [GREEN] Create `ConversationPanel` rendering `<main aria-label="Active conversation">` with minimal `<header>`, truncating `<h1>` title (`tabIndex={-1}`, optional `titleHeadingRef` & optional mobile Back button slot), and open flex-1 panel body container ready for `003` (zero fake messages or composer) in `frontend/src/features/shell/components/ConversationPanel.tsx` (depends on T007; covers FR-003, FR-004, FR-018, FR-020, FR-023, INV-2, INV-6)
- [ ] T010 [US1] [GREEN] Create `AppShell` wiring `useViewportMode`, `useConversations`, `useAuthStore`, and `useLogout` (accepting optional `onSignOut` and `isSigningOut` props) to render the desktop split layout (`h-dvh`, `overflow-hidden`) including `ShellSidebar`'s minimal `"No conversations yet"` heading when `conversations.length === 0` in `frontend/src/features/shell/AppShell.tsx` (depends on T004, T006, T007, T008, T009; covers FR-003, FR-004, FR-017, FR-020, INV-2, INV-4, AC-1.1)

### Pair 2: Zero-stack URL/history sync, `Escape` handling & unavailable-conversation notice

- [ ] T011 [US1] [RED] Extend `frontend/tests/unit/app-shell.test.tsx` with failing tests verifying: selecting from `/` pushes `/conversations/:id` with `encodeURIComponent` and `{ fromList: true }`, switching `A → B` uses `replace: true` preserving `fromList` (history depth `<= 1`, one Back returns to `/`), re-selecting active `B → B` is a no-op with zero `navigate` calls or flicker, `Escape` outside text inputs deselects cleanly while `Escape` inside a test-only `<input>`, `<textarea>`, `<select>`, `contentEditable`, IME composing, or unselected state is a no-op (verifying inside-input `Escape` strictly here since `INV-5` forbids shell inputs in Sprint 1), and unknown/malformed/dynamically-removed conversation IDs — including a **second** unavailable redirect after dismissing the first notice — redirect to `/` (`replace`) showing dismissible neutral `<Alert variant="info" role="status">` `"That conversation is not available."` (`44x44px` `"Dismiss notice"` button, cleared on dismiss or valid selection, router state cleared so reload does not resurrect it) in `frontend/tests/unit/app-shell.test.tsx` (depends on T010; covers FR-005, FR-010, FR-011, FR-022, INV-3, INV-6, AC-1.2, Edge Cases: re-select active, unknown/unavailable link, Escape key)
- [ ] T012 [US1] [GREEN] Implement `ShellLocationState`, `handleSelectConversation`, `handleBackToList` (recording `pendingRestoreConversationIdRef` **only** when `viewportMode === "mobile"` and clearing it on desktop unselected state), `Escape` `keydown` listener, unavailable-conversation redirect `useEffect`, `StrictMode`-safe `location.key`-keyed notice latch (`handledNoticeKeyRef`, reset when `location.state?.unavailableConversation` clears so repeated unavailable redirects after dismissal re-display the notice) with dismissible neutral notice banner (clearing router state via `replace`), and `<Outlet />` slot (for child redirect routes only) inside `frontend/src/features/shell/AppShell.tsx` (depends on T011; covers FR-005, FR-010, FR-011, FR-022, INV-3, INV-6, AC-1.2)

### Pair 3: Router integration, `HomePage` compatibility wrapper, auth guard & `SettingsPage` round trip

- [ ] T013 [US1] [RED] Extend `frontend/tests/unit/app-shell.test.tsx` with failing tests verifying: unauthenticated access to `/` and `/conversations/a` redirects to `/login` with zero shell/chat data, `status === "loading"` displays only `"Checking your session..."`, `/conversations` redirects cleanly to `/` with no notice, `/conversations/a/b` redirects to `/` with the unavailable notice, signing out from header or sibling-tab `BroadcastChannel("rtc_auth")` (mounting `<AuthBootstrap>` matching `App.tsx`, with refresh fetch stubbed when `rtc_refresh_token` is set) while on `/conversations/a` clears active state and redirects to `/login`, navigating `/conversations/a` → `/settings` → saving updated `display_name` → clicking `"Back to app"` always lands on `/` (unselected) showing updated `display_name` with `@username` unchanged, and `HomePage` preserves `HomePageProps` compatibility in `frontend/tests/unit/app-shell.test.tsx` (depends on T012; covers FR-001, FR-002, FR-010, FR-011, FR-019, INV-1, INV-3, INV-4, Edge Cases: unauthenticated direct access, multi-tab sign-out, Account settings round trip)
- [ ] T014 [P] [US1] [GREEN] Update `frontend/src/features/accounts/pages/HomePage.tsx` to delegate to `<AppShell onSignOut={onSignOut} isSigningOut={isSigningOut} />` while keeping the `HomePage` export and `HomePageProps` interface unchanged (leave `SettingsPage.tsx` untouched) in `frontend/src/features/accounts/pages/HomePage.tsx` (depends on T012, T013; covers FR-017, FR-019, INV-4)
- [ ] T015 [P] [US1] [GREEN] Update `frontend/src/app/router.tsx` to mount `AppShell` as a persistent layout route inside `AuthGuard` wrapping `/` (`element={null}`), `/conversations` (`<Navigate to="/" replace />`), `/conversations/:conversationId` (`element={null}`), and `/conversations/*` (declarative `<Navigate to="/" replace state={{ unavailableConversation: true }} />` avoiding any unselected `/` flash), noting `<Outlet />` hosts redirect routes only, and leaving `/settings`, `/login`, `/register`, `/forgot-password`, `/reset-password`, and `*` untouched in `frontend/src/app/router.tsx` (depends on T012, T013; covers FR-001, FR-002, FR-010, FR-011, FR-019, INV-1, INV-3)

**Checkpoint**: User Story 1 (MVP) is complete and independently verifiable on desktop — existing `001` unit tests importing `HomePage` remain compatible and desktop split navigation works end-to-end.

---

## Phase 4: User Story 2 — Mobile layout switches naturally between conversation list and single-pane conversation with Back control (Priority: P1)
**GitHub Issue**: [#22](https://github.com/Valentino-Carmona/RealTimeChat/issues/22)

**Goal**: Deliver the WhatsApp-style single-pane mobile experience (`< 768px`, down to `320px`) with zero horizontal overflow, `←` Back button (`>= 44x44px`) immediately preceding the focusable `<h1>` title, automatic open focus placement, Back focus restoration, cold direct-link `←` Back staying inside RealTimeChat, and dynamic desktop ↔ mobile resize selection preservation.

**Independent Test**: On a mobile viewport (`< 768px`, including `320px` width) with injected conversations, confirm `/` mounts strictly the single-pane list view with zero active conversation panel, tap a conversation to confirm list unmounts and active view shows `←` Back (`>= 44x44px`) immediately preceding focused `<h1>` (never calling `requestFullscreen`), tap `←` Back verifying one-step return and focus restoration, verify browser Back and cold direct-link `←` Back both return to `/` without exiting, and resize `desktop ↔ mobile` confirming active and unselected states stay preserved.

### Pair 1: Single-pane mobile view duality, `←` Back button & narrow `320px` header layout

- [ ] T016 [US2] [RED] Extend `frontend/tests/unit/app-shell.test.tsx` with failing tests for mobile (`< 768px`) single-pane view duality: unselected `/` mounts strictly `<main aria-label="Conversations">` with account header (`display_name`, `@username`, `"Account settings"`, `"Sign out"`), visible `<h1>Conversations</h1>` when populated, and zero active panel; opening a conversation unmounts the list and mounts strictly `<main aria-label="Active conversation">` with a `←` Back button (`aria-label="Back"`, `min-h-11 min-w-11`) immediately preceding `<h1 tabIndex={-1}>` in DOM order, without invoking `requestFullscreen`; header layout asserts responsive overflow-prevention classes (`min-w-0`, `shrink-0`, `truncate`, `flex-wrap`) suitable for `320px` width (real geometric `scrollWidth <= clientWidth` verification runs in Playwright `T023`) in `frontend/tests/unit/app-shell.test.tsx` (depends on T014, T015; covers FR-006, FR-007, FR-018, FR-020, FR-023, INV-2, INV-6, AC-2.1, AC-2.2, Edge Case: narrow mobile 320px)
- [ ] T017 [US2] [GREEN] Implement single-pane mobile rendering (`viewportMode === "mobile"` mounts strictly either list `<main>` or active `<main>`), responsive narrow-screen header stacking/truncation (`min-w-0`, `shrink-0`, `flex-col` / `flex-wrap` on `<nav aria-label="Account actions">` so `"Account settings"` + `"Sign out"`/`"Signing out..."` never clip at `320px`), and the mobile-only `←` Back `<Button variant="ghost" size="icon" aria-label="Back">` immediately preceding `<h1>` across `frontend/src/features/shell/components/ShellSidebar.tsx`, `frontend/src/features/shell/components/ConversationPanel.tsx`, and `frontend/src/features/shell/AppShell.tsx` (depends on T016; covers FR-006, FR-007, FR-018, FR-020, FR-023, INV-2, INV-6, AC-2.1, AC-2.2)

### Pair 2: Mobile focus placement/restoration, cold direct-link Back & dynamic resize preservation

- [ ] T018 [US2] [RED] Extend `frontend/tests/unit/app-shell.test.tsx` with failing tests for: automatic keyboard focus placement onto `<h1 tabIndex={-1}>` when opening a conversation on mobile (and when resizing desktop → mobile with an active conversation), restoring focus to the originating conversation button via ref registry when activating mobile on-screen `←` Back (falling back to the list container `tabIndex={-1}` if that item is no longer present), confirming desktop `Escape` does not leave a stale focus-restore ID across a later resize to mobile, cold direct-link entry `/conversations/b` where tapping `←` Back returns to `/` via `replace` (never exiting the app), switching `A → B` on mobile returning straight to `/` in one step via `←` Back or browser Back, and dynamic `desktop ↔ mobile` viewport resize preserving both active and unselected states in `frontend/tests/unit/app-shell.test.tsx` (depends on T017; covers FR-008, FR-009, FR-021, INV-3, INV-6, AC-2.2, AC-2.3, Edge Cases: dynamic resize, cold direct link, browser Back vs on-screen Back)
- [ ] T019 [US2] [GREEN] Implement `titleHeadingRef` mobile open focus placement effect, `itemRefs` (`Map<string, HTMLButtonElement | null>`) + `listContainerRef` focus restoration on mobile Back/`Escape` (recording `pendingRestoreConversationIdRef` **only** when `viewportMode === "mobile"` and clearing on desktop unselected state), and resize-safe state preservation in `frontend/src/features/shell/AppShell.tsx`, `frontend/src/features/shell/components/ConversationPanel.tsx`, and `frontend/src/features/shell/components/ShellSidebar.tsx` (depends on T018; covers FR-008, FR-009, FR-021, INV-3, INV-6, AC-2.2, AC-2.3)

**Checkpoint**: User Stories 1 and 2 are both independently functional across desktop and mobile down to `320px`.

---

## Phase 5: User Story 3 — Calm, helpful empty states for zero conversations and unselected desktop views (Priority: P2)
**GitHub Issue**: [#23](https://github.com/Valentino-Carmona/RealTimeChat/issues/23)

**Goal**: Deliver authentic, calm, non-duplicated English empty states for desktop zero-conversation, mobile zero-conversation, and desktop unselected (`>= 1` conversation) views with zero demo chats, zero duplicate `"Account settings"` / `"Manage display name"` shortcuts inside empty states, and zero disabled/dead controls.

**Independent Test**: Render `AppShell` with `[]` on desktop and mobile and with sample conversations unselected on desktop; verify exact landmark/heading hierarchy (`<h2>No conversations yet</h2>` + `<h1>Start a conversation</h1>` on desktop 0-chat, `<h1>No conversations yet</h1>` on mobile 0-chat, `<h1>Select a conversation</h1>` on desktop unselected), zero repeated paragraphs across desktop panes, zero duplicate settings/display-name actions inside empty states, and zero fake search/filter/group/media controls.

### Pair 1: Empty states (`desktop-zero`, `mobile-zero`, `desktop-unselected`) & authentic scope enforcement

- [ ] T020 [US3] [RED] Extend `frontend/tests/unit/app-shell.test.tsx` with failing tests verifying: desktop with `0` conversations renders sidebar `<h2>No conversations yet</h2>` (concise only, zero duplicate paragraph) plus right panel `<h1>Start a conversation</h1>` with calm guidance on searching the directory or creating a new group; mobile with `0` conversations renders single-pane `<h1>No conversations yet</h1>` plus calm guidance; desktop with `>= 1` conversations unselected renders `<h1>Select a conversation</h1>` with calm guidance on selecting a conversation, searching the directory, or creating a new group; strictly one `<main>` and one visible `<h1>` per state; and across all empty states asserts zero duplicate `"Account settings"` or `"Manage display name"` controls inside the empty state, zero disabled search inputs, zero filter chips (`All`, `Direct messages`, `Groups`, `Unread`), zero `"New group"` buttons, zero prohibited media controls, and zero demo chats in `frontend/tests/unit/app-shell.test.tsx` (depends on T019; covers FR-012, FR-013, FR-014, FR-015, FR-020, FR-023, INV-2, INV-5, INV-6, AC-3.1, AC-3.2, AC-3.3, Edge Case: desktop zero conversations)
- [ ] T021 [US3] [GREEN] Create `EmptyStatePanel` implementing calm, honest English empty states with headings verbatim and calm English guidance matching `contracts/ui-routes.md` §3 and `A-005` (zero duplicate settings shortcuts, zero dead controls) in `frontend/src/features/shell/components/EmptyStatePanel.tsx` (depends on T020; covers FR-012, FR-013, FR-014, FR-015, FR-023, INV-2, INV-5)
- [ ] T022 [US3] [GREEN] Wire `EmptyStatePanel` into `frontend/src/features/shell/components/ShellSidebar.tsx` and `frontend/src/features/shell/AppShell.tsx` for desktop 0-chat, mobile 0-chat, and desktop unselected states ensuring strictly one `<main>` and one visible `<h1>` per state (depends on T021; covers FR-012, FR-013, FR-014, FR-015, FR-020, INV-2, INV-5, INV-6, AC-3.1, AC-3.2, AC-3.3)

**Checkpoint**: All three User Stories (`US1`, `US2`, `US3`) are complete and pass all unit tests.

---

## Phase 6: Polish, Cross-Cutting E2E & Quickstart Validation
**GitHub Issue**: [#24](https://github.com/Valentino-Carmona/RealTimeChat/issues/24)

**Purpose**: Verify every `SC`, `INV`, `FR`, Edge Case, `001` regression suite, WCAG 2.2 AA invariant, and production tree-shaking guarantee in real Chromium and CI gates.

- [ ] T023 [P] Create Playwright E2E suite covering `V-01`–`V-07` from `quickstart.md` across desktop (`1280x720`) and mobile (`390x844` and `320x640`)—including zero-chat empty states, desktop split selection/switching/idempotency/`Escape` outside text inputs (inside-text-input `Escape` is verified strictly in unit test `T011`, since `INV-5` forbids fake shell inputs in Sprint 1), mobile single-pane open/heading focus/`←` Back focus restoration/browser Back/cold direct link, dynamic desktop ↔ mobile resize preservation, unknown/malformed/nested/dynamically-removed conversation redirect + dismissible notice, 50-char/emoji/double-space display-name truncation with `scrollWidth <= clientWidth` at `320px`, `SettingsPage` display-name round trip returning to `/`, unauthenticated/loading/multi-tab sign-out zero-leakage checks, WCAG 2.2 AA (single `<main>`, single `<h1>`, contrast `>= 4.5:1`, visible focus ring, `>= 44x44px` touch targets), and English-only copy—in `frontend/tests/e2e/responsive-app-shell.spec.ts` (depends on T022; covers FR-001–FR-023, INV-1–INV-6, SC-001–SC-006, Edge Cases)
- [ ] T024 [P] Run frontend static checks, unit tests, and production bundle build (`npm run lint`, `npm run typecheck`, `npm run test`, `npm run build` with `VITE_ENABLE_SHELL_TEST_SEAM` **unset**) in `frontend/` and confirm `__RTC_SHELL_TEST_CONVERSATIONS__` does not appear anywhere in `frontend/dist/` (mirroring the CI assertion added in `T002`) (depends on T001, T002, T022; covers INV-5, SC-003, SC-006, Constitution Principle VIII)
- [ ] T025 Execute `quickstart.md` E2E validation (`VITE_ENABLE_SHELL_TEST_SEAM=true` build + `vite preview` + live test-mode backend + PostgreSQL 17) running `frontend/tests/e2e/responsive-app-shell.spec.ts` alongside unmodified `001` suites (`frontend/tests/e2e/accounts-and-sessions.spec.ts`, `frontend/tests/e2e/accessibility.spec.ts`), confirming 100% pass rate with zero weakened assertions (depends on T023, T024; covers SC-001–SC-006, Constitution Principle VIII)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup: `T001`–`T002`)**: No dependencies; can run immediately in parallel.
- **Phase 2 (Foundational: `T003`–`T006`)**: No dependency on Phase 1 (can run in parallel with Phase 1); **BLOCKS** Phases 3–6.
- **Phase 3 (`US1` [P1] MVP: `T007`–`T015`)**: Depends on Phase 2 (`T004`, `T006`).
- **Phase 4 (`US2` [P1]: `T016`–`T019`)**: Depends on Phase 3 (`T014`, `T015`) because mobile views extend `AppShell`, `ShellSidebar`, and `ConversationPanel`.
- **Phase 5 (`US3` [P2]: `T020`–`T022`)**: Depends on Phase 4 (`T019`) because `EmptyStatePanel` integrates into both desktop and mobile `AppShell`/`ShellSidebar` branches.
- **Phase 6 (Polish & Validation: `T023`–`T025`)**: Depends on Phase 5 (`T022`) and Phase 1 (`T001`, `T002`).

### Within Each Phase (Strict TDD Order)

- Every `[RED]` task MUST be written and observed failing before its dependent `[GREEN]` task(s).
- `T003 → T004` | `T005 → T006`
- `T007 → (T008, T009) → T010` | `T011 → T012` | `T013 → (T014, T015)`
- `T016 → T017` | `T018 → T019`
- `T020 → T021 → T022`

### Parallel Opportunities

- **Setup**: `T001` (`frontend/.env.example`) and `T002` (`.github/workflows/ci.yml`) touch distinct files and run in parallel.
- **Foundational**: `T003` (`use-viewport-mode.test.tsx`) and `T005` (`conversation-data.test.tsx`) run in parallel; `T004` and `T006` can run in parallel once their respective `[RED]` tests fail.
- **US1**: After `T007` fails, `T008` (`ShellSidebar.tsx`) and `T009` (`ConversationPanel.tsx`) run in parallel. After `T013` fails, `T014` (`HomePage.tsx`) and `T015` (`router.tsx`) run in parallel.
- **Phase 6**: `T023` (`responsive-app-shell.spec.ts`) can be authored in parallel with `T024` (static gates & production bundle check) before `T025` runs the full E2E suite.

---

## Implementation Strategy

### MVP First (Phase 1 + Phase 2 + Phase 3 = `US1`)

1. Complete Phase 1 (`T001`–`T002`) and Phase 2 (`T003`–`T006`).
2. Complete Phase 3 (`T007`–`T015`) — desktop split view, history invariants, unavailable notice, `AuthGuard` & `HomePage` compatibility.
3. **Checkpoint**: Run `npm run test` to confirm `US1` and all `001` unit tests pass.

### Incremental Delivery (`US2` → `US3` → Full E2E Verification)

1. Complete Phase 4 (`T016`–`T019`) — mobile single-pane navigation, `←` Back focus placement/restoration, cold direct links, resize preservation (`320px+`).
2. Complete Phase 5 (`T020`–`T022`) — authentic calm empty states across desktop and mobile with zero duplicate/fake controls.
3. Complete Phase 6 (`T023`–`T025`) — production bundle seam-stripping check, CI lint/typecheck/unit/build gates, and full Playwright E2E validation (`quickstart.md` `V-01`–`V-07` + unmodified `001` suites).

---

## Notes & Traceability Summary

- **Total tasks**: `25` (`2` Setup, `4` Foundational, `9` `US1`, `4` `US2`, `3` `US3`, `3` Polish/E2E/Validation)
- **Strict `[RED] → [GREEN]` pairs**: `8` logical pairs (`8` `[RED]` tasks → `12` `[GREEN]` tasks)
- **Coverage**: `3/3` User Stories (`US1`–`US3`, decomposing `US-23`), `23/23` Functional Requirements (`FR-001`–`FR-023`), `6/6` Invariants (`INV-1`–`INV-6`), `6/6` Success Criteria (`SC-001`–`SC-006`), `11/11` Edge Cases
- **Out of scope preserved**: Zero backend endpoints, zero DB migrations, zero new dependencies, zero modifications to `SettingsPage.tsx` or any `001` test assertions.
