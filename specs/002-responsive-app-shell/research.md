# Research & Technical Decisions: Responsive App Shell

**Branch**: `002-responsive-app-shell` | **Date**: 2026-12-25 | **Spec**: [spec.md](spec.md)

All technical decisions below resolve `A-001` and design trade-offs strictly from repository evidence (`frontend/`, `specs/001-accounts-and-sessions/`, `.github/workflows/ci.yml`), `.specify/memory/constitution.md` (v1.1.0), and `specs/002-responsive-app-shell/spec.md`. Zero new dependencies or external services are introduced.

---

## R-01: Desktop vs. Mobile Breakpoint (`A-001`)

Decision: Use **`768px`** (Tailwind CSS v4 default `md` breakpoint, `(min-width: 768px)`) as the single authoritative threshold separating `desktop` split mode (`>= 768px`) from `mobile` single-pane mode (`< 768px`). Implement a small `useViewportMode()` hook backed by `window.matchMedia("(min-width: 768px)")` with a `window.innerWidth >= 768` fallback (and `resize` listener) when `matchMedia` is absent (such as in Vitest `jsdom`).

Rationale: Resolves `A-001` while aligning with Tailwind CSS v4's built-in `md` breakpoint and preserving zero new CSS tokens or dependencies. Widths `320px–767px` stay comfortably in WhatsApp-style single-pane mobile mode (`FR-006`, `INV-2`), while `768px+` accommodates a `320px` sidebar (`w-80`, expanding to `lg:w-[360px]` at `1024px+`) next to a readable `>= 448px` conversation panel without crowding or horizontal overflow (`SC-001`, `SC-006`). Driving rendering from `useViewportMode()` guarantees strictly one pane is mounted on mobile so hidden list items cannot receive keyboard focus or pollute the accessibility tree (`FR-006`, `FR-021`, `INV-6`) and ensures single `main`/`h1` landmark invariants hold in both modes (`001` `accessibility.spec.ts`).

Alternatives considered:
- *CSS-only hiding (`hidden md:flex`)*: Rejected because both panes stay mounted in the DOM simultaneously on mobile, creating duplicate `<main>`/`<h1>` landmarks and breaking `001`'s `accessibility.spec.ts` assertions (`main` count `=== 1`, `h1` count `=== 1`) as well as risking stray tab focus into a hidden pane on mobile (`INV-6`).
- *`lg` (`1024px`) breakpoint*: Rejected because landscape tablets and narrow desktop windows (`768px–1023px`) comfortably support simultaneous split viewing and `md:` is the ecosystem convention for Tailwind/shadcn split layouts.
- *`sm` (`640px`) breakpoint*: Rejected because `640px–767px` forces cramped panes that risk truncating header controls (`Account settings`, `Sign out`, `display_name`) prematurely.

---

## R-02: Route Structure & Persistent Layout Route

Decision: Keep `AppShell` mounted as a persistent React Router v7 layout route inside `AuthGuard`, wrapping `/` (unselected shell root), `/conversations` (redirect to `/`, `replace`), `/conversations/:conversationId` (active conversation), and `/conversations/*` (malformed nested conversation path redirect to `/` with unavailable notice). Keep `HomePage.tsx` exported from `@/features/accounts/pages/HomePage` as a thin compatibility wrapper rendering `<AppShell onSignOut={onSignOut} isSigningOut={isSigningOut} />`. Leave `/settings`, `/login`, `/register`, `/forgot-password`, `/reset-password`, and `*` (`FallbackRedirect`) untouched.

Rationale: Anchors active conversation selection directly in the browser URL (`FR-010`, `INV-3`) so full-page reloads are deterministic and direct links work cleanly. Mounting `AppShell` as a parent layout route keeps the sidebar DOM, scroll position, and focus-restoration `useRef` mounted across `/` ↔ `/conversations/:id` transitions without flicker (`FR-005`, `FR-021`). Keeping `HomePage.tsx` exported with identical `HomePageProps` preserves 100% compatibility with all existing `001` Vitest unit tests (`login-and-guards.test.tsx`, `logout-and-guard.test.tsx`, `register-page.test.tsx`, `settings-page.test.tsx`) and Playwright tests without altering a single existing assertion. Using `useParams().conversationId` with `encodeURIComponent` when constructing links keeps arbitrary IDs URL-safe. Keeping `/settings` separate preserves `001`'s `SettingsPage` and ensures `"Back to app"` (`<Link to="/">`) always returns to the unselected shell root (`FR-019`, Clarification Session 2026-12-25).

Alternatives considered:
- *Query parameter (`/?conversation=:id`)*: Rejected because path segments (`/conversations/:conversationId`) cleanly separate conversation routes from `*` fallback routes, align with standard RESTful SPA routing in React Router v7, and allow future nested routes in Sprints 2–8 without rewriting links.
- *Client-only Zustand state without URL sync*: Rejected because it violates `FR-010` (full-page reload determinism, direct links, and browser/phone Back integration).
- *Remounting `AppShell` per child route*: Rejected because it causes sidebar flicker, discards scroll position, and drops in-memory mobile focus-restoration references across Back transitions (`FR-005`, `FR-021`).
- *Deleting `HomePage.tsx`*: Rejected because four `001` unit test files import `{ HomePage } from "@/features/accounts/pages/HomePage"` directly.

---

## R-03: Zero Chat-to-Chat History Stack & Cold Direct-Link Back Navigation

Decision: Implement deterministic one-step Back navigation using React Router `location.state`:
- Selecting a conversation from the unselected list (`selected_id == null -> A`): `navigate("/conversations/" + encodeURIComponent(id), { state: { fromList: true } })` (pushes one entry).
- Switching from active conversation `A` to `B` (`A -> B`): `navigate("/conversations/" + encodeURIComponent(b), { replace: true, state: { fromList: currentState?.fromList === true } })` (replaces entry; history depth stays `<= 1`).
- Re-selecting active conversation `A` (`A -> A`): immediate early return (zero `navigate` call, zero flicker, zero history entry).
- Activating mobile on-screen `←` Back or `Escape` outside a text input: if `location.state?.fromList === true`, invoke `navigate(-1)` (pops straight to `/` without growing forward history); otherwise (cold direct-link entry), invoke `navigate("/", { replace: true })` (always returns to the unselected list inside RealTimeChat instead of exiting the app).

Rationale: Directly satisfies `INV-3`, `FR-005`, `FR-008`, `FR-010`, and Clarification Session 2026-12-25 (`AC-1.2`, `AC-2.3`). Preserving `fromList` across `A -> B` replacement guarantees consistent one-step Back behavior whether the user opened one conversation or switched across ten. Because browsers preserve `history.state` on reload, refreshing `/conversations/a` retains accurate `fromList` semantics.

Alternatives considered:
- *Always pushing history entries on every click (`replace: false`)*: Rejected because it builds a chat-to-chat stack requiring multiple Back presses to reach the conversation list (`INV-3` violation).
- *Always calling `navigate(-1)` on mobile Back*: Rejected because a cold direct link has no prior RealTimeChat list entry, so `navigate(-1)` exits the application instead of returning to the list (`FR-008`).
- *Always calling `navigate("/", { replace: true })` on mobile Back*: Rejected because when the user came from `/`, replacing `/conversations/a` with `/` leaves a stale duplicate `/` entry behind it in browser history, forcing two browser Back presses to leave the root view.

---

## R-04: Unavailable-Conversation Redirect & Dismissible Notice

Decision: Inside `AppShell`'s effect (never during render), whenever `conversationId` is present in the URL and does not strictly match any item's `id` in the loaded `conversations` list (including `[]` for Sprint 1 production users, malformed IDs, or an active conversation removed dynamically), redirect via `navigate("/", { replace: true, state: { unavailableConversation: true } })`. Handle `/conversations/*` with a declarative `<Navigate to="/" replace state={{ unavailableConversation: true }} />` route element so nested invalid paths redirect immediately without flashing unselected `/`. On `/`, capture `location.state?.unavailableConversation === true` into local state guarded by a `location.key`-based `useRef` (`handledNoticeKeyRef`, matching React 19 `StrictMode` double-effect safety while resetting whenever `location.state?.unavailableConversation` clears or a new `location.key` arrives so repeated unavailable redirects after dismissal display the notice again), clear the router state (`navigate("/", { replace: true, state: null })`) so a later manual reload does not resurrect a dismissed notice, and display a dismissible neutral `<Alert variant="info" role="status" aria-live="polite">` (`"That conversation is not available."`) with a `44x44px` close button (`aria-label="Dismiss notice"`). Automatically clear the notice when the user selects any valid conversation.

Rationale: Satisfies `FR-011`, `INV-1`, `INV-3`, `SC-004`, and Clarification Session 2026-12-25. Never renders the requested ID, error stack, or existence hint (`existence_leakage == 0`, `leaked_private_data == 0`). Reuses the existing accessible `Alert` (`variant="info"`, `#1e40af` on `#eff6ff`, contrast > 8:1) and `Button` (`size="icon"`, `min-h-11 min-w-11` = `44x44px`) primitives from `frontend/src/components/ui/`.

Alternatives considered:
- *Silent redirect without user feedback*: Rejected by owner decision in `spec.md` §`Clarifications` (Option B selected over silent redirect).
- *Dedicated 404 error page for invalid conversation IDs*: Rejected because it leaves the user stranded outside the shell and creates a risk of leaking distinct messaging for "not found" vs "forbidden".
- *Leaving `unavailableConversation: true` in URL query string (e.g., `/?notice=unavailable`)*: Rejected because refreshing `/` or sharing the URL would re-show the notice persistently after dismissal.

---

## R-05: Injectable Frontend Conversation-Data Integration Seam (`FR-016`, `INV-5`)

Decision: Create `frontend/src/features/shell/conversation-data.tsx` exporting:
1. `ConversationSummary` (`{ readonly id: string; readonly title: string }`),
2. `ConversationDataProvider` (React Context accepting `readonly ConversationSummary[]`), and
3. `useConversations(): readonly ConversationSummary[]`.

When no `ConversationDataProvider` wraps `AppShell`:
- In production builds (whenever `import.meta.env.VITE_ENABLE_SHELL_TEST_SEAM !== "true"`), `useConversations()` returns a frozen empty array `EMPTY_CONVERSATIONS` (`[]`). Vite statically replaces the env flag and dead-code-eliminates any test-hook branch from the production bundle.
- Only when `VITE_ENABLE_SHELL_TEST_SEAM === "true"` (set solely in `.github/workflows/ci.yml`'s `e2e` job and local E2E runs; never in production Render Static Site builds), `useConversations()` reads and validates `window.__RTC_SHELL_TEST_CONVERSATIONS__` (requiring non-empty string `id` and `title` on each item, defaulting to `[]` when unset) and listens for the `"rtc:test-conversations-change"` `CustomEvent` so Playwright tests can also simulate an active conversation becoming unavailable at runtime (`FR-011`).

Vitest unit tests inject conversations directly via `<ConversationDataProvider value={...}>`.

Rationale: Strictly honors the Sprint 1 technical constraint (frontend-only, zero backend endpoints, zero DB schema changes, zero new dependencies) and `INV-5` (0% possibility of synthetic/demo chats appearing to real production users, even via browser console tampering). Preserves a clean vertical swap-in boundary for `003-direct-messages-and-text-core`, which will supply live TanStack Query results through `ConversationDataProvider` without rewriting `AppShell`. Defaults to `[]` even in E2E builds so every existing `001` Playwright test continues to observe an authentic empty state.

Alternatives considered:
- *Backend `/api/v1/__test__/conversations` endpoint*: Rejected because Sprint 1 technical constraints explicitly forbid adding backend endpoints or schema changes for `002-responsive-app-shell`.
- *URL query parameter or `localStorage` hook active in production builds*: Rejected because it ships synthetic-data injection logic to production and conflicts with `INV-5` (`visible_conversations(user) == []` for every real production user).
- *Hardcoded conditional demo array when `NODE_ENV !== "production"`*: Rejected because it breaks `001` tests that expect `[]` by default and fails when Playwright runs against `vite build` + `vite preview` (which builds in production mode).

---

## R-06: Semantic Landmarks, Single-`h1` Hierarchy & WCAG 2.2 AA Continuity (`FR-020`, `INV-6`)

Decision: Enforce strictly **one `<main>`** and **one visible `<h1>`** per rendered state across both viewport modes so WCAG 2.2 AA and `001`'s `accessibility.spec.ts` pass cleanly without modifying existing assertions:

| Viewport & State | Sidebar / List Region | Active Panel Region | Visible `<h1>` | `"No conversations yet"` element |
| --- | --- | --- | --- | --- |
| Desktop, 0 conversations | `<aside aria-label="Conversations">` (`<header>` + empty state) | `<main aria-label="Conversation">` | `"Start a conversation"` (right panel) | `<h2>` in sidebar (concise only, zero duplicate paragraph) |
| Desktop, `>= 1` conversations, unselected | `<aside aria-label="Conversations">` (`<header>` + `<nav aria-label="Conversation list">`) | `<main aria-label="Conversation">` | `"Select a conversation"` (right panel) | Not rendered |
| Desktop, active conversation | `<aside aria-label="Conversations">` (`<header>` + `<nav aria-label="Conversation list">`, `aria-current="page"`) | `<main aria-label="Active conversation">` | `{conversation.title}` (right panel header, no Back control) | Not rendered |
| Mobile, 0 conversations | `<main aria-label="Conversations">` (`<header>` + empty state) | Not mounted | `"No conversations yet"` (list pane) | `<h1>` in list pane |
| Mobile, `>= 1` conversations, unselected | `<main aria-label="Conversations">` (`<header>` + `<h1>Conversations</h1>` + `<nav aria-label="Conversation list">`) | Not mounted | `"Conversations"` (list pane) | Not rendered |
| Mobile, active conversation | Not mounted | `<main aria-label="Active conversation">` | `{conversation.title}` (immediately after `←` Back button, `tabIndex={-1}`) | Not rendered |

Preserve `<header>`'s first `<p>` as `user.display_name` with `truncate whitespace-pre` so internal spaces remain visually preserved (`Clarification 2026-12-25`, `001` `V-05`). Give all interactive controls (including the mobile `←` Back button, dismiss notice button, and conversation row buttons) at least `44px` height/width (`min-h-11`, `min-w-11` for icon buttons). Use existing verified semantic color tokens from `frontend/src/index.css` (`bg-background`, `bg-card`, `bg-accent`, `text-foreground`, `text-muted-foreground`, `bg-info-surface`, `text-info-text`, `ring`).

Rationale: Guarantees WCAG 2.2 AA compliance (`FR-020`, `FR-023`, `SC-006`) and preserves 100% compatibility with `001` tests (`page.locator("header p").first()`, `page.getByRole("heading", { name: "No conversations yet" })`, `main` count `=== 1`, `h1` count `=== 1`, contrast `>= 4.5:1`, mobile touch targets `>= 44px`). Ensures zero duplicate paragraphs between desktop sidebar and right panel (`FR-012`).

Alternatives considered:
- *Two `<main>` landmarks on desktop*: Rejected because HTML/ARIA permits only one visible `<main>` landmark per document and `001` `accessibility.spec.ts` asserts `main` count `=== 1`.
- *Hidden `<aside>` on mobile when conversation is open*: Rejected because keeping the list mounted adds invisible focus/heading clutter and breaks single-`h1` semantics.
- *Repeating `"No conversations yet"` and its full paragraph inside both desktop panes*: Rejected by `FR-012` ("without repeating identical paragraphs across both panes").

---

## R-07: Mobile Focus Placement, Restoration & `Escape` Handling (`FR-021`, `FR-022`)

Decision:
- **Mobile open focus placement**: When `viewportMode === "mobile"` and `activeConversation` transitions to non-null (on initial cold open on mobile, on tapping a list row, or on resizing from desktop with a conversation open to mobile), schedule focus onto `titleHeadingRef.current?.focus()` (`<h1 ref={titleHeadingRef} tabIndex={-1}>`), leaving the `←` Back button immediately preceding it in DOM/reading/tab order.
- **Mobile Back focus restoration**: When the user activates the on-screen `←` Back control (or `Escape` on mobile), record `pendingRestoreConversationIdRef.current = activeConversation.id` **only when `viewportMode === "mobile"`** before navigating back (and clear `pendingRestoreConversationIdRef.current = null` whenever `viewportMode === "desktop"` and `activeConversation === null`, preventing a stale desktop `Escape` from yanking focus after a later resize to mobile). When the list view mounts/renders with `viewportMode === "mobile"` and `activeConversation == null`, focus the conversation row element matching `[data-conversation-id="<id>"]` (using a `Map<string, HTMLButtonElement | null>` ref registry to avoid CSS-selector injection with arbitrary IDs!), falling back to the list container (`listContainerRef.current?.focus()`, `tabIndex={-1}`) if that row is no longer present, then clear the ref.
- **`Escape` key handler**: Listen to `window` `keydown` while `activeConversation != null`. Return early when `event.defaultPrevented`, `event.isComposing`, or the event target is a text input (`HTMLInputElement`, `HTMLTextAreaElement`, `HTMLSelectElement`, or `isContentEditable`). Otherwise call `event.preventDefault()` and invoke the exact same `handleBackToList()` callback used by the mobile `←` Back button.

Rationale: Meets `FR-021`, `FR-022`, `INV-6`, `SC-002`, and `SC-006` cleanly with native DOM refs and zero extra focus-trap libraries. Using a ref map instead of `document.querySelector` avoids brittle escaping for arbitrary conversation IDs.

Alternatives considered:
- *Focusing the `←` Back button on mobile open*: Rejected by owner clarification in `spec.md` §`Clarifications` (Option A explicitly places focus on the conversation title heading, with `←` Back preceding it).
- *Leaving focus on `<body>` after mobile Back*: Rejected because keyboard and screen-reader users lose their place in the conversation list (`FR-021`).
- *Global `Escape` handler that closes conversations even when typing*: Rejected because it violates `FR-022` and breaks future search/composer `Escape` behavior.

---

## R-08: Long Strings, Identity Display & Zero Horizontal Overflow (`FR-017`, `FR-018`, `INV-2`, `INV-4`)

Decision: Build the shell root container as a flex viewport shell (`flex h-dvh w-full overflow-hidden bg-background text-foreground`) with `min-w-0` on every flex child housing text (`display_name`, `@username`, conversation titles, header titles). Apply `truncate whitespace-pre` on `display_name` (visually preserving internal consecutive spaces, e.g., `"Alex  Rivera"`), `truncate` on `@username` and conversation titles, and `shrink-0` on icons, `Account settings`, `Sign out`, and mobile `←` Back buttons. On narrow mobile (`320px`), allow the shell `<header>` identity row and action row to stack cleanly (`flex-col gap-2` or compact flex wrap) and apply `flex-wrap` to `<nav aria-label="Account actions">` so neither `Account settings` nor `Sign out` (or `"Signing out..."` while pending) clips or pushes past `320px` while retaining `44px` minimum touch targets.

Rationale: Guarantees `horizontal_overflow(w) == 0` for every viewport width `w >= 320px` (`INV-2`, `SC-006`), even with 50-code-point unspaced display names or multi-code-point emoji sequences (`FR-018`), and prevents `truncate` inside flexbox from collapsing/overflowing due to implicit `min-width: auto`. Using `h-dvh` respects dynamic mobile browser toolbars without causing vertical page bounce when opening WhatsApp-style single-pane views.

Alternatives considered:
- *`h-screen` (`100vh`)*: Rejected because mobile Safari/Chrome address bars cause vertical overflow and clipped bottoms under `100vh`.
- *Wrapping 50-character unspaced strings vertically inside the header*: Rejected because it breaks header height stability and pushes the conversation list down on `320px` screens; CSS `text-overflow: ellipsis` (`truncate`) satisfies `FR-018` cleanly.

---

## R-09: Verification Strategy & Backward Compatibility (`Constitution Principle VIII`)

Decision: Keep all existing `001` backend and frontend CI checks untouched and add targeted `002` verification:
- **Frontend unit tests (`Vitest` + React Testing Library)**:
  - `frontend/tests/unit/use-viewport-mode.test.tsx`: breakpoint duality (`767px` vs `768px`), dynamic resize listener, fallback when `matchMedia` is absent.
  - `frontend/tests/unit/app-shell.test.tsx`: desktop split rendering (0 and `>= 1` conversations), mobile single-pane switching, history-stack invariance (`fromList`, `A -> B` replacement, idempotent `A -> A`, cold direct-link Back returning to `/`), unavailable-conversation redirect + dismissible notice (and non-resurrection on reload), `Escape` handling (outside vs inside text input vs unselected no-op), mobile focus placement on `<h1>` and focus restoration on `←` Back, display-name internal-space preservation & truncation classes, `Account settings` round-trip resetting to `/`, unauthenticated & loading states, and zero fake/duplicate controls.
- **Frontend E2E tests (`Playwright`)**:
  - `frontend/tests/e2e/responsive-app-shell.spec.ts`: exercises desktop (`1280x720`) and mobile (`390x844` and `320x640`) real-browser flows using `window.__RTC_SHELL_TEST_CONVERSATIONS__` (via `VITE_ENABLE_SHELL_TEST_SEAM=true` in `ci.yml` `e2e` job only), including `0` horizontal overflow measurements (`document.documentElement.scrollWidth <= document.documentElement.clientWidth`), dynamic resize preserving active conversation, browser Back vs on-screen `←` Back, cold direct link, dynamic active-conversation removal triggering unavailable notice, `Account settings` display-name update returning to `/`, multi-tab sign-out clearing active conversation, focus checks, contrast & `44px` touch target checks, and English-only assertions.
- **CI update (`.github/workflows/ci.yml`)**: add `VITE_ENABLE_SHELL_TEST_SEAM: "true"` strictly to the `e2e` job `env:` block (never to `frontend` production build verification or Render Static Site env), and add a post-build assertion step in the `frontend` job failing if `__RTC_SHELL_TEST_CONVERSATIONS__` appears anywhere in `dist/`.

Rationale: Proves every `US`, `AC`, `INV`, `FR`, `SC`, and edge case in real Chromium across desktop and `320px` mobile without weakening or modifying any `001` test and while keeping production builds completely free of test seams.

Alternatives considered:
- *Mocking React Router or viewport hooks exclusively in unit tests (skipping Playwright)*: Rejected by Constitution Principle VIII and `SC-002`/`SC-004`/`SC-006`, which require verifying real browser history, resize behavior, computed focus, contrast, and `320px` horizontal overflow in Playwright.
- *Setting `VITE_ENABLE_SHELL_TEST_SEAM=true` in the `frontend` job*: Rejected because the `frontend` job verifies the production bundle build, which must strip the test seam completely.
