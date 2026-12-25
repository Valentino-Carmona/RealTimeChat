# Quickstart Validation Guide: Responsive App Shell

**Branch**: `002-responsive-app-shell` | **Date**: 2026-12-25 | **Spec**: [spec.md](spec.md)

Runnable end-to-end validation guide for `002-responsive-app-shell` (`US-23`, 3 SP). Data structures and route/seam rules live in [data-model.md](data-model.md), [contracts/ui-routes.md](contracts/ui-routes.md), and [contracts/conversation-data-seam.md](contracts/conversation-data-seam.md).

---

## 1. Prerequisites

- Repository bootstrapped with `001-accounts-and-sessions` (PostgreSQL 17 via Docker Compose, `uv` backend, Node.js 22 LTS frontend).
- `docker`, `uv`, `node`, `npm`, and Playwright Chromium installed (matching `.github/workflows/ci.yml`).
- No new dependencies, migrations, or backend environment variables are required for `002-responsive-app-shell`.

---

## 2. Setup & Quality Gates

Start PostgreSQL and ensure migrations are up to date (required for full E2E auth journeys):

```bash
docker compose up -d postgres
cd backend
APP_ENV=test EMAIL_PROVIDER=stub \
  DATABASE_URL=postgresql+asyncpg://realtimechat:realtimechat@127.0.0.1:5432/realtimechat \
  DATABASE_MIGRATION_URL=postgresql+asyncpg://realtimechat:realtimechat@127.0.0.1:5432/realtimechat \
  uv run alembic upgrade head
```

Run frontend static checks, unit tests, and production bundle verification (with `VITE_ENABLE_SHELL_TEST_SEAM` **unset**, verifying zero test seam leaks into production):

```bash
cd frontend
npm ci
npm run lint
npm run typecheck
npm run test
npm run build
```

Run Playwright E2E against the live test-mode backend and E2E-flagged frontend bundle (note: matches `.github/workflows/ci.yml` `e2e` job):

```bash
# Terminal 1 (backend in test mode)
cd backend
APP_ENV=test EMAIL_PROVIDER=stub \
  DATABASE_URL=postgresql+asyncpg://realtimechat:realtimechat@127.0.0.1:5432/realtimechat \
  DATABASE_MIGRATION_URL=postgresql+asyncpg://realtimechat:realtimechat@127.0.0.1:5432/realtimechat \
  JWT_SECRET_KEY=local-e2e-jwt-secret-key-at-least-32-chars \
  CORS_ALLOWED_ORIGINS=http://127.0.0.1:5173 \
  FRONTEND_BASE_URL=http://127.0.0.1:5173 \
  SESSION_INACTIVITY_DAYS=30 \
  TRUST_PROXY_HEADERS=false \
  uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000

# Terminal 2 (frontend built with E2E seam enabled)
cd frontend
VITE_API_BASE_URL=http://127.0.0.1:8000 \
  VITE_ENABLE_SHELL_TEST_SEAM=true \
  npm run build
npm run preview -- --host 127.0.0.1 --port 5173 --strictPort

# Terminal 3 (Playwright suite: 001 regression + 002 shell)
cd frontend
PLAYWRIGHT_BASE_URL=http://127.0.0.1:5173 \
  PLAYWRIGHT_API_BASE_URL=http://127.0.0.1:8000 \
  npm run test:e2e
```

---

## 3. End-to-End Validation Scenarios (`US-1`–`US-3`, `SC-001`–`SC-006`)

| ID | Story / Criteria | Steps | Expected Outcome |
| --- | --- | --- | --- |
| **V-01** | `US3` (`AC-3.1`, `AC-3.2`), `SC-003`, `SC-006` | Register a brand-new user with zero seam data on desktop (`1280x720`) and mobile (`390x844`, `320x640`). | Desktop shows split view: sidebar `<h2>No conversations yet</h2>` (no duplicate paragraph) + right panel `<h1>Start a conversation</h1>` with calm guidance on directory search and group creation. Mobile shows single-pane `<h1>No conversations yet</h1>` + calm guidance. Zero duplicate `"Account settings"` / `"Manage display name"` shortcuts, zero demo chats, zero dead search/filter/group controls, zero horizontal overflow. |
| **V-02** | `US1` (`AC-1.1`, `AC-1.2`), `US3` (`AC-3.3`), `SC-001`, `SC-003` | Inject sample conversations via the seam ([contracts/conversation-data-seam.md](contracts/conversation-data-seam.md)) on desktop (`1280x720`). Load `/`, select Conversation A, switch to B, re-select B, press browser Back, and test `Escape` outside a text input (inside-text-input `Escape` is verified strictly in unit test `T011`, since `INV-5` forbids text inputs in the Sprint 1 shell). | Unselected `/` shows sidebar list + right panel `<h1>Select a conversation</h1>`. Selecting A displays both panes simultaneously with no overlap, active `aria-current="page"`, and URL `/conversations/a`. Switching A → B replaces history entry; re-selecting B causes zero flicker/push; single browser Back returns straight to `/`. `Escape` outside a text input returns to `/`; `Escape` when unselected is a no-op. |
| **V-03** | `US2` (`AC-2.1`–`AC-2.3`), `SC-002`, `SC-006` | On mobile (`390x844` and `320x640`) with injected conversations, open `/`, tap A, switch/open, verify focus, tap on-screen `←` Back, reopen A, press browser Back. Then cold-load `/conversations/b` directly and tap `←` Back. | Initial `/` shows only single-pane list (`scrollWidth <= clientWidth`). Tapping A hides list (unmounted), shows minimal header with `←` Back (`>= 44x44px`) immediately preceding `<h1>` title, and focuses `<h1>` automatically (no browser fullscreen API). On-screen `←` Back returns to `/` in 1 step and restores focus to A's row. Browser Back returns to `/` in 1 step. Cold direct-link `←` Back returns to `/` inside RealTimeChat without exiting. |
| **V-04** | Edge Cases, `SC-004` | Resize viewport dynamically desktop (`1280x720`) ↔ mobile (`390x844`) both with Conversation A selected and unselected. | Selection state (`activeConversation` or `null`) is preserved cleanly in both directions; zero horizontal overflow at every step. |
| **V-05** | Edge Cases (`FR-011`), `SC-004` | Navigate directly to `/conversations/does-not-exist`, reload `/conversations/bad%20id`, navigate to `/conversations/a/b`, and trigger `rtc:test-conversations-change` removing a currently open conversation. | Every case redirects to `/` (`replace`) showing dismissible neutral `<Alert variant="info">` `"That conversation is not available."` with zero cryptic errors or existence leakage. Dismiss button (`>= 44x44px`) hides the notice; manual reload of `/` does not resurrect it. |
| **V-06** | `FR-001`, `FR-002`, `FR-017`–`FR-019`, `SC-005` | Check unauthenticated access to `/conversations/a`; check loading state copy (`"Checking your session..."`); test 50-char unspaced + emoji display name with internal double space (`"Alex  Rivera"`); navigate to `/settings`, update display name, click `"Back to app"`; sign out from header and from a sibling tab while a conversation is open. | Zero shell/chat data while loading or unauthenticated (redirects to `/login`). Long names and titles truncate cleanly without overflow at `320px`, preserving consecutive internal spaces in header `<p>`. `"Back to app"` always lands on `/` (unselected) showing updated `display_name` with `@username` unchanged. Sign-out (same tab or sibling tab) and Back button expose zero cached shell or conversation data. |
| **V-07** | `001` Regression + `SC-006` | Run full `accounts-and-sessions.spec.ts` and `accessibility.spec.ts` unmodified, plus `responsive-app-shell.spec.ts` a11y checks (single `<main>`, single visible `<h1>`, contrast `>= 4.5:1`, visible focus ring, touch targets `>= 44px`, English-only copy). | 100% pass rate with zero changes to existing `001` test assertions. |

---

## 4. Production Build Verification Note

Confirm the production bundle (`npm run build` **without** `VITE_ENABLE_SHELL_TEST_SEAM`) does not reference `__RTC_SHELL_TEST_CONVERSATIONS__` (enforced automatically by the `frontend` job in `.github/workflows/ci.yml` on every pull request):

```bash
# Bash / CI (Ubuntu 24.04)
cd frontend
grep -r "__RTC_SHELL_TEST_CONVERSATIONS__" dist/ || echo "OK: test seam stripped from production bundle"
```

```powershell
# PowerShell (local Windows)
if (Get-ChildItem -Path 'frontend\dist' -File -Recurse | Select-String -Pattern '__RTC_SHELL_TEST_CONVERSATIONS__' -Quiet) { throw 'Test seam leaked into dist/' } else { 'OK: test seam stripped from production bundle' }
```

Expected: zero matches (`OK: test seam stripped from production bundle`). On Render Static Site, configure only `VITE_API_BASE_URL` (never set `VITE_ENABLE_SHELL_TEST_SEAM`).

---

## 5. References

- Feature spec & clarifications: [spec.md](spec.md)
- Phase 0 design decisions: [research.md](research.md)
- Client data model & state transitions: [data-model.md](data-model.md)
- Routes, copy, layout & a11y contract: [contracts/ui-routes.md](contracts/ui-routes.md)
- Conversation-data integration seam contract: [contracts/conversation-data-seam.md](contracts/conversation-data-seam.md)
- Upstream `001` plan & UI routes: [../001-accounts-and-sessions/plan.md](../001-accounts-and-sessions/plan.md), [../001-accounts-and-sessions/contracts/ui-routes.md](../001-accounts-and-sessions/contracts/ui-routes.md)
