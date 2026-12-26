# Implementation Plan: Responsive App Shell

**Branch**: `002-responsive-app-shell` | **Date**: 2026-12-25 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/002-responsive-app-shell/spec.md` (covering `US-23` decomposed into `US1`–`US3`, 3 SP, Sprint 1)

## Summary

`002-responsive-app-shell` replaces `001-accounts-and-sessions`'s minimal authenticated landing view (`INV-10`) with the responsive, accessible main application shell for signed-in RealTimeChat users (`US-23`). Desktop viewports (`>= 768px`, Tailwind `md` breakpoint) display the left conversation sidebar and right active conversation panel simultaneously; mobile viewports (`< 768px`, down to `320px`) switch cleanly between the single-pane conversation list and a WhatsApp-style single-pane active conversation with a `44x44px` `←` Back control and automatic heading focus. Zero-conversation accounts and unselected desktop views display calm, honest English empty states without duplicate settings shortcuts, fake demo chats, or dead controls.

The design is strictly **frontend-only** (zero backend endpoints, zero database migrations, zero new dependencies, zero external services). It mounts a cohesive `features/shell/` module as a persistent React Router v7 layout route inside `001`'s `AuthGuard`, enforces a zero-chat-to-chat navigation history stack with one-step Back navigation (including cold direct links), redirects invalid/unavailable conversation routes to `/` with a dismissible neutral notice, exposes a build-time-gated conversation-data integration seam strictly for automated verification (compiling out to `[]` in production), and keeps `HomePage.tsx` and `SettingsPage.tsx` 100% backward-compatible with all existing `001` unit and Playwright E2E tests.

## Technical Context

**Language/Version**: TypeScript 5.7+ (`strict: true`, `noUncheckedIndexedAccess: true`, `noUnusedLocals: true`, `noUnusedParameters: true`) on Node.js 22 LTS (verified from `frontend/package.json`, `frontend/tsconfig.json`, `.github/workflows/ci.yml`)  
**Primary Dependencies** (zero additions — all verified in `frontend/package.json`): React `19.0.0`, `react-dom` `19.0.0`, `react-router-dom` `7.2.0`, Vite `6.1.0`, Tailwind CSS `4.0.6` (`@tailwindcss/vite`), `lucide-react` `0.475.0`, `@radix-ui/react-slot` `1.1.2`, `@radix-ui/react-label` `2.1.2`, `class-variance-authority` `0.7.1`, `clsx` `2.1.1`, `tailwind-merge` `3.0.1`, `@tanstack/react-query` `5.66.0`, `zustand` `5.0.3`  
**Storage**: N/A for `002-responsive-app-shell` (frontend-only; zero PostgreSQL tables, zero Alembic migrations, zero new browser storage keys beyond `001`'s `rtc_refresh_token`)  
**Testing**: `ESLint` 9 (`npm run lint`), `tsc --noEmit` (`npm run typecheck`), `Vitest` 3.0.5 + React Testing Library 16.2.0 + `jsdom` 26 (`npm run test`), and `Playwright` 1.50.1 (`npm run test:e2e`, Chromium)  
**Target Platform**: Modern desktop and mobile web browsers (`320px` width up to wide desktop); deployed as static assets on **Render Static Site** (SPA fallback `/* -> /index.html`, `Referrer-Policy: no-referrer`)  
**Project Type**: Frontend feature module inside existing full-stack monorepo (`backend/` untouched; `frontend/` updated; `.github/workflows/ci.yml` updates `e2e` job env and `frontend` post-build seam check)  
**Performance Goals**: Instant client-side route transitions with zero sidebar remount/flicker (`AppShell` persistent layout route), zero layout shift or overflow (`scrollWidth <= clientWidth`) from `320px` to wide desktop, zero extra network requests on navigation  
**Constraints**:
- Strictly frontend-only: zero backend endpoints or database schema changes in Sprint 1
- Zero new dependencies or external services
- 100% backward compatibility with `001-accounts-and-sessions` routes, `AuthGuard`, `SettingsPage`, `HomePage` export/props, and all existing `001` unit and E2E tests
- Production builds MUST strip the conversation-data test seam (`VITE_ENABLE_SHELL_TEST_SEAM` unset) so real production users always observe `[]`
- WCAG 2.2 AA accessibility, `>= 4.5:1` text contrast, `>= 44x44px` touch targets, `h-dvh`, single `<main>` + single visible `<h1>` per state, 100% English UI strings
- `.agents/skills/shadcn/SKILL.md` explicitly NOT applicable (per `.specify/memory/constitution.md`)  
**Scale/Scope**: 1 backlog story (`US-23`, 3 SP) decomposed into 3 spec stories (`US1`–`US3`), 23 functional requirements (`FR-001`–`FR-023`), 6 invariants (`INV-1`–`INV-6`), 6 success criteria (`SC-001`–`SC-006`), 11 edge cases; extends `001`'s 6 routes with `/conversations`, `/conversations/:conversationId`, and `/conversations/*`.

> **Environment Note (verified 2026-12-25)**: Active branch is `002-responsive-app-shell` with clean working tree. `frontend/` matches `001-accounts-and-sessions` plan structure; `frontend/src/features/shell/` does not exist yet.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Pre-Design & Post-Design Gate Evaluation (`.specify/memory/constitution.md` v1.1.0)

| Principle | Pre-Design | Post-Design | Evidence / Notes |
| --- | --- | --- | --- |
| **I. Strict Text-Only Scope & Explicit Exclusions** | PASS | PASS | Zero media, avatars, previews, attachments, reactions, stories, calls, or prohibited controls. Zero fake search inputs, filter chips, or dead `"New group"` buttons (`INV-5`, `contracts/ui-routes.md`). |
| **II. Pure WhatsApp Message Anatomy & Accessible UI** | PASS | PASS | Responsive split layout (`>= 768px`) and WhatsApp-style single-pane mobile view (`< 768px`) with `←` Back control (`>= 44x44px`), calm empty states, WCAG 2.2 AA (contrast, landmarks, single `<h1>`, focus placement/restoration, `Escape`), 100% English UI; `.agents/skills/shadcn/SKILL.md` explicitly excluded. |
| **III. Authoritative Domain Invariants & Privacy Boundaries** | PASS | PASS | Preserves `001`'s authoritative `display_name` (internal spaces visible, truncated cleanly) and immutable `@username` (original casing), zero leakage on unauthenticated or unavailable-conversation routes (`INV-1`, `INV-3`), zero fabricated data in production. No backend domain invariants modified. |
| **IV. Resource-Efficient Modern Stack (Render & Neon Free Tiers)** | PASS | PASS | Reuses exact existing React 19 + TS strict + Vite + Tailwind CSS v4 + shadcn-style Radix primitives + React Router v7 + Zustand + TanStack Query stack. Zero new dependencies, zero extra server RAM, zero backend/DB load. |
| **V. Modular Monolith & Clean Architectural Boundaries** | PASS | PASS | Adds cohesive `frontend/src/features/shell/` module (mirroring `features/accounts/`), cleanly isolating layout, viewport hook, and `ConversationDataProvider` seam (ready for `003` swap-in). Preserves `HomePage.tsx` wrapper without touching `SettingsPage.tsx` or `backend/`. |
| **VI. Security, Cross-Origin Multi-Device Auth & Real Transactional Email** | PASS | PASS | Reuses `001`'s `AuthGuard`, `AuthBootstrap`, `BroadcastChannel`, and `pageshow` `bfcache` handlers unmodified. Unknown/malformed conversation IDs redirect with neutral message and zero existence leakage. Test seam is compile-time gated (`VITE_ENABLE_SHELL_TEST_SEAM`) and stripped from production bundles. |
| **VII. Reliability, Multi-Device Consistency & Honest Offline Recovery** | PASS | PASS | Multi-tab sign-out immediately unmounts `AppShell` and clears transient conversation/notice state (`FR-002`). URL-synchronized selection guarantees deterministic reloads and zero history loops. (Offline messaging queue remains scoped to `012-offline-recovery`.) |
| **VIII. Test-Backed Quality Gates & Spec-Driven Delivery** | PASS | PASS | Reuses full existing CI gates (`ESLint`, `tsc --noEmit`, `Vitest`, `Playwright E2E`, plus untouched backend gates). Adds dedicated unit tests and `responsive-app-shell.spec.ts` E2E tests covering `V-01`–`V-07`. Zero unresolved doubts requiring `grill-me`. |

**Gate status**: **PASS (Pre-Design 8/8, Post-Design 8/8)**. No constitutional violations exist.

---

## Phase 0 & Phase 1 Artifacts

- **Phase 0 Research**: [research.md](research.md) — 9 decisions (`R-01`–`R-09`) in strict `Decision / Rationale / Alternatives considered` format resolving breakpoint (`A-001` = `768px` / `md`), persistent layout routing, zero-stack history & cold direct-link Back handling, unavailable-conversation redirect/notice, build-time-gated conversation-data seam, single-`<main>`/single-`<h1>` landmark matrix, mobile focus placement/restoration & `Escape` handling, `h-dvh`/truncation overflow safety, and verification strategy.
- **Phase 1 Data Model**: [data-model.md](data-model.md) — Frontend view/navigation entities (`Signed-In Shell Context`, `Conversation Summary`, `Shell Navigation State`), derived layout matrix, transition diagram, validation rules, and zero-DB-impact statement.
- **Phase 1 Contracts**:
  - [contracts/ui-routes.md](contracts/ui-routes.md) — Delta route & guard matrix over `001`, history-stack contract, exact English copy & prohibited-element matrix, and WCAG 2.2 AA rules.
  - [contracts/conversation-data-seam.md](contracts/conversation-data-seam.md) — `ConversationDataProvider` / `useConversations()` interface, E2E-only `VITE_ENABLE_SHELL_TEST_SEAM` window seam, and forward-compatibility boundary for `003`.
- **Phase 1 Validation Guide**: [quickstart.md](quickstart.md) — Prerequisites, setup & CI gate commands, `V-01`–`V-07` E2E scenarios mapped to `US`/`SC`, and production tree-shaking verification check.

---

## Full Requirement & Edge-Case Traceability

### User Stories (`US1`–`US3`) → Design Map

- **`US1` (Desktop split view — `AC-1.1`, `AC-1.2`)** → `research.md` `R-01`–`R-03`, `R-06`, `data-model.md` §3, `contracts/ui-routes.md` §1–§2, `quickstart.md` `V-02`
- **`US2` (Mobile single-pane & Back — `AC-2.1`–`AC-2.3`)** → `research.md` `R-01`–`R-03`, `R-06`–`R-08`, `data-model.md` §3, `contracts/ui-routes.md` §2–§4, `quickstart.md` `V-03`
- **`US3` (Calm empty states — `AC-3.1`–`AC-3.3`)** → `research.md` `R-05`–`R-06`, `contracts/ui-routes.md` §3, `contracts/conversation-data-seam.md`, `quickstart.md` `V-01`–`V-02`

### Functional Requirements (`FR-001`–`FR-023`) → Plan / Artifact Map

| FR | Requirement Summary | Design Location |
| --- | --- | --- |
| `FR-001` | Active-session access restriction + `"Checking your session..."` loading status | `data-model.md` §1, `contracts/ui-routes.md` §1/§3 (reuses `001` `AuthGuard` & `AuthLoadingScreen`) |
| `FR-002` | Sign-out (header / expiry / revocation / sibling tab) clears state & redirects to `/login` | `data-model.md` §1/§3, `contracts/ui-routes.md` §1 (`001` `BroadcastChannel` + `pageshow`) |
| `FR-003` | Desktop split view side by side (0 and `>= 1` conversations) | `research.md` `R-01`/`R-06`, `data-model.md` §3, `contracts/ui-routes.md` §4 |
| `FR-004` | Desktop selection keeps sidebar visible, marks active, fills right panel | `research.md` `R-02`/`R-06`, `data-model.md` §3, `contracts/ui-routes.md` §1/§3 |
| `FR-005` | Desktop switch replaces history entry; re-select active is idempotent | `research.md` `R-03`, `data-model.md` §3, `contracts/ui-routes.md` §2 |
| `FR-006` | Mobile (`>= 320px`) single-pane WhatsApp view (never fullscreen API), 0 overflow | `research.md` `R-01`/`R-06`/`R-08`, `contracts/ui-routes.md` §3–§4 |
| `FR-007` | Mobile open shows `←` Back (`>= 44x44px`) immediately before title heading | `research.md` `R-06`/`R-07`, `contracts/ui-routes.md` §3–§4 |
| `FR-008` | Mobile `←` Back & browser Back return to list in 1 step (incl. cold direct link) | `research.md` `R-03`, `data-model.md` §3, `contracts/ui-routes.md` §2 |
| `FR-009` | Preserve selection state across dynamic desktop ↔ mobile resizes & orientation changes | `research.md` `R-01`/`R-02`, `data-model.md` §3, `quickstart.md` `V-04` |
| `FR-010` | Sync selection with URL/history for deterministic reload & zero history loops | `research.md` `R-02`/`R-03`, `data-model.md` §3, `contracts/ui-routes.md` §1–§2 |
| `FR-011` | Unknown/malformed/unavailable conversation redirects to unselected state + dismissible neutral notice | `research.md` `R-04`, `data-model.md` §3, `contracts/ui-routes.md` §1–§3 |
| `FR-012` | Desktop 0-chat empty state: sidebar `"No conversations yet"`, right panel calm guidance only (no dupes) | `research.md` `R-06`, `data-model.md` §3, `contracts/ui-routes.md` §3 |
| `FR-013` | Mobile 0-chat empty state: `"No conversations yet"` + calm guidance (no dupes) | `research.md` `R-06`, `data-model.md` §3, `contracts/ui-routes.md` §3 |
| `FR-014` | Desktop unselected (`>= 1` chats) calm guidance explaining selection/search/group | `research.md` `R-06`, `data-model.md` §3, `contracts/ui-routes.md` §3 |
| `FR-015` | Zero fake demo chats, zero dead/disabled search/filter/group/settings-dupe/media controls | `research.md` `R-05`, `contracts/ui-routes.md` §3, `contracts/conversation-data-seam.md` §4 |
| `FR-016` | Clean conversation-data integration seam for automated verification | `research.md` `R-05`, `data-model.md` §2, `contracts/conversation-data-seam.md` |
| `FR-017` | Header renders `display_name` (internal spaces preserved), immutable `@username`, `Account settings`, `Sign out` | `research.md` `R-06`/`R-08`, `data-model.md` §1, `contracts/ui-routes.md` §3 |
| `FR-018` | Truncate 50-char/emoji/unspaced display names & long titles cleanly down to `320px` | `research.md` `R-08`, `data-model.md` §1–§2, `contracts/ui-routes.md` §4 |
| `FR-019` | `SettingsPage` display-name update + `"Back to app"` always lands on `/` with updated name | `research.md` `R-02`, `data-model.md` §1/§3, `contracts/ui-routes.md` §1 |
| `FR-020` | WCAG 2.2 AA landmarks, focus rings, `>= 4.5:1` contrast, `>= 44x44px` touch targets | `research.md` `R-06`/`R-08`, `contracts/ui-routes.md` §4, `quickstart.md` `V-07` |
| `FR-021` | Mobile open focuses conversation title `<h1>`; on-screen `←` Back restores focus to list/item | `research.md` `R-07`, `data-model.md` §3, `contracts/ui-routes.md` §4 |
| `FR-022` | `Escape` outside text input deselects active conversation; ignored in inputs; no-op when unselected | `research.md` `R-07`, `data-model.md` §3, `contracts/ui-routes.md` §4 |
| `FR-023` | 100% English user-facing UI strings | `contracts/ui-routes.md` §3, `quickstart.md` `V-07` |

### Invariants (`INV-1`–`INV-6`) & Success Criteria (`SC-001`–`SC-006`)

- `INV-1` → `data-model.md` §1/§3, `contracts/ui-routes.md` §1 (`001` `AuthGuard`)
- `INV-2` → `research.md` `R-01`/`R-06`/`R-08`, `data-model.md` §3, `contracts/ui-routes.md` §4
- `INV-3` → `research.md` `R-02`/`R-03`/`R-04`, `data-model.md` §3, `contracts/ui-routes.md` §2
- `INV-4` → `research.md` `R-06`/`R-08`, `data-model.md` §1, `contracts/ui-routes.md` §3
- `INV-5` → `research.md` `R-05`, `data-model.md` §2, `contracts/conversation-data-seam.md`
- `INV-6` → `research.md` `R-06`/`R-07`, `contracts/ui-routes.md` §4
- `SC-001`–`SC-006` → Measurable design targets verified directly by `V-01`–`V-07` in [quickstart.md](quickstart.md) and existing `001` CI gates (`R-09`).

### Edge Cases → Concrete Technical Decisions

| Edge Case (`spec.md`) | Technical Decision |
| --- | --- |
| Dynamic desktop ↔ mobile resize / orientation | `useViewportMode()` toggles layout mode; URL `/conversations/:id` preserves `activeConversation` identically (`R-01`, `R-02`) |
| Mobile browser Back vs `←` Back vs cold direct links | `location.state.fromList` drives `navigate(-1)` vs `navigate("/", { replace: true })`; `A -> B` preserves `fromList` via `replace: true` (`R-03`) |
| Unknown / malformed / unavailable / removed conversation | `useEffect` redirects to `/` (`replace`) with `unavailableConversation: true`; `/conversations/*` redirects identically; notice latched once & dismissible (`R-04`) |
| Desktop view with zero conversations | Split layout kept; sidebar `<h2>No conversations yet</h2>`, right panel `<h1>Start a conversation</h1>` + distinct calm guidance (`R-06`) |
| Long display names (50 chars, emojis, unspaced) & long titles | `min-w-0` + `truncate whitespace-pre` on `display_name`; `truncate` on `@username` and titles; `shrink-0` on action buttons (`R-08`) |
| Re-selecting already-active conversation | Early return without calling `navigate()` (`R-03`) |
| Sign-out from header or sibling tab while active | `AuthGuard` + `001` `BroadcastChannel` / `storage` / `pageshow` unmounts `AppShell`, drops refs/state, redirects to `/login` (`R-02`, `data-model.md` §1) |
| Narrow mobile (`320px`) & wide desktop | `h-dvh`, zero horizontal overflow, responsive header stacking below narrow widths, `min-h-11`/`min-w-11` (`44px`) touch targets (`R-08`) |
| Account settings round trip | `SettingsPage` unchanged; `<Link to="/">Back to app</Link>` always resets to unselected root with updated `display_name` from `useAuthStore` (`R-02`, `data-model.md` §1) |
| `Escape` key handling | Listener active only when `activeConversation != null`; skips text inputs / `isContentEditable` / IME composing (`R-07`) |
| Unauthenticated direct access & initial session check | `AppShell` sits inside `AuthGuard`; `status === "loading"` renders `"Checking your session..."` with zero shell/chat data (`001` continuity) |

### Clarifications Traceability (Session 2026-12-25)

All 5 Q&As and both repository-evidence notes in `spec.md` §`Clarifications` are incorporated verbatim: preserved consecutive internal spaces in `display_name` (`R-06`, `R-08`), `"Checking your session..."` loading guard (`contracts/ui-routes.md` §1/§3), zero chat-to-chat stack & cold direct-link `←` Back (`R-03`), dismissible neutral unavailable notice (`R-04`), mobile focus on conversation title `<h1>` with single-pane viewport semantics never using browser fullscreen (`R-01`, `R-07`), `"Back to app"` resetting to `/` (`R-02`), and zero duplicate settings/display-name shortcuts inside empty states (`R-06`, `contracts/ui-routes.md` §3).

## Project Structure

### Documentation (this feature)

```text
specs/002-responsive-app-shell/
├── spec.md                              # Source specification (untouched)
├── checklists/
│   └── requirements.md                  # Phase 1 checklist (untouched)
├── plan.md                              # This file (/speckit-plan output)
├── research.md                          # Phase 0 output (R-01 to R-09)
├── data-model.md                        # Phase 1 output (client entities & transitions)
├── quickstart.md                        # Phase 1 output (validation & CI guide)
└── contracts/                           # Phase 1 output
    ├── ui-routes.md                     # Route/guard delta, copy, layout & WCAG 2.2 AA
    └── conversation-data-seam.md        # Provider/useConversations & E2E-only seam contract
```

### Source Code (repository root — affected paths only)

```text
RealTimeChat/
├── .github/
│   └── workflows/
│       └── ci.yml                       # Add VITE_ENABLE_SHELL_TEST_SEAM: "true" in e2e job env + post-build seam-stripping check in frontend job
└── frontend/
    ├── .env.example                     # Optional commented note documenting E2E-only flag (default unset)
    ├── src/
    │   ├── app/
    │   │   └── router.tsx               # Mount AppShell layout route for /, /conversations, /conversations/:conversationId, /conversations/*
    │   ├── features/
    │   │   ├── accounts/
    │   │   │   └── pages/
    │   │   │       └── HomePage.tsx     # Thin compatibility wrapper delegating to <AppShell /> (SettingsPage.tsx untouched)
    │   │   └── shell/                   # New cohesive feature module for 002-responsive-app-shell
    │   │       ├── conversation-data.tsx # ConversationSummary, ConversationDataProvider, useConversations, build-gated E2E seam
    │   │       ├── use-viewport-mode.ts # matchMedia("(min-width: 768px)") hook with resize/jsdom fallback
    │   │       ├── AppShell.tsx         # Persistent layout shell, URL/history sync, unavailable redirect/notice, Escape & focus mgmt
    │   │       └── components/
    │   │           ├── ShellSidebar.tsx # Account header (display_name, @username, Account settings, Sign out) + list or empty state
    │   │           ├── EmptyStatePanel.tsx # Calm English empty states (desktop 0-chat right panel & desktop unselected)
    │   │           └── ConversationPanel.tsx # Active conversation header (mobile ← Back + focusable <h1>) + open body seam for 003
    └── tests/
        ├── unit/
        │   ├── conversation-data.test.tsx
        │   ├── use-viewport-mode.test.tsx
        │   └── app-shell.test.tsx       # Desktop/mobile duality, history stack, unavailable notice, Escape, focus, zero fake controls
        └── e2e/
            └── responsive-app-shell.spec.ts # V-01..V-07 Playwright flows (1280x720, 390x844, 320x640, resize, Back, a11y)
```

**Structure Decision**: Extends the existing `frontend/src/features/` slice convention established by `001-accounts-and-sessions` (`features/accounts/` → add `features/shell/`). Leaves `backend/`, `docker-compose.yml`, `SettingsPage.tsx`, `AuthGuard`, `auth-store.ts`, and all `001` tests completely untouched. In `.github/workflows/ci.yml`, adds `VITE_ENABLE_SHELL_TEST_SEAM: "true"` strictly to the `e2e` job and adds a post-build check in the `frontend` job confirming `__RTC_SHELL_TEST_CONVERSATIONS__` does not appear in `dist/`.

## Complexity Tracking

No Constitution Check violations require justification. The sole added seam (`ConversationDataProvider` + build-time-gated `VITE_ENABLE_SHELL_TEST_SEAM`) directly satisfies `FR-016`, `INV-5`, and the Sprint 1 frontend-only technical constraint while keeping production builds free of synthetic data.
