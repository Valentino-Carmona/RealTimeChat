# Quickstart Validation Guide: Direct Messages and Text Core (`003-direct-messages-and-text-core`)

**Date**: 2026-12-26  
**Branch**: `003-direct-messages-and-text-core`  
**References**: [data-model.md](data-model.md) · [contracts/rest-api.md](contracts/rest-api.md) · [contracts/ui-routes.md](contracts/ui-routes.md) · [contracts/feed-integration-seam.md](contracts/feed-integration-seam.md)

This guide defines the executable validation workflow proving Sprint 2 (`003-direct-messages-and-text-core`) works end-to-end against real PostgreSQL and Chromium.

---

## Prerequisites

- Docker running locally with PostgreSQL 17 (`docker-compose.yml`)
- Python 3.13+ and `uv` (`backend/pyproject.toml`)
- Node.js 22 LTS and `npm` (`frontend/package.json`)
- Playwright Chromium installed (`npx playwright install chromium`)

---

## Setup & Migration Commands

```powershell
# 1. Start local PostgreSQL 17
docker compose up -d postgres

# 2. Backend dependencies & Alembic migration round-trip (verifies 0003 up/down/up)
Set-Location backend
uv sync --dev --frozen
uv run alembic upgrade head
uv run alembic downgrade 0002_hardening_idx_and_checks
uv run alembic upgrade head

# 3. Frontend dependencies
Set-Location ..\frontend
npm ci
```

---

## Automated Quality Gate Commands (CI Parity)

```powershell
# Backend gates
Set-Location backend
uv run ruff check .
uv run ruff format --check .
uv run mypy --strict app tests
uv run pytest --cov=app --cov-report=term-missing

# Frontend gates
Set-Location ..\frontend
npm run lint
npm run typecheck
npm run test:coverage
npm run build
```

For Playwright E2E (with test-mode backend pointing at PostgreSQL and `APP_ENV=test`, `EMAIL_PROVIDER=stub`):

```powershell
# Terminal 1 (backend)
Set-Location backend
$env:APP_ENV="test"; $env:EMAIL_PROVIDER="stub"; $env:JWT_SECRET_KEY="local-e2e-jwt-secret-key-at-least-32-chars"
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000

# Terminal 2 (frontend preview)
Set-Location frontend
$env:VITE_API_BASE_URL="http://127.0.0.1:8000"
npm run build
npm run preview -- --host 127.0.0.1 --port 5173 --strictPort

# Terminal 3 (E2E suite)
Set-Location frontend
npm run test:e2e
```

---

## End-to-End Validation Scenarios (`US` / `SC` Mapping)

| ID | Scenario | Expected Outcome | Maps To |
| --- | --- | --- | --- |
| **V-01** | Open directory search: register `"Marco Diaz"` (`marco_d`), `"Maria Lopez"` (`mlopez`), `"Sofia"` (`Sofia_2026`); search `"mar"`, `"sofia"`, `"@sofia"`, `"_"`, `"   "`, `"@"`, unmatched phrase, and self name/username | `"mar"` returns both Marco & Maria with zero friend-request controls; `"sofia"` & `"@sofia"` return `"Sofia_2026"` preserving casing; `"_"` matches literally; `""`/`"   "`/`"@"` never dump all users; unmatched & self-only show `"No users found."`; self is always excluded. | `US-10`, `SC-001` |
| **V-02** | Start, reopen & concurrency-safe DM: A selects B from directory; search bar clears; A sees empty DM in sidebar with first-message prompt; B does **not** see the 0-message DM yet; A sends message → B now sees it; A selects B again from directory (and after reload); fire concurrent `POST /api/v1/conversations/dm` from A & B; attempt self-chat via API/URL and non-existent/non-participant ID | Strictly 1 DM exists per pair (0 duplicates); search bar clears on select; self-chat rejected (`400 self_chat_not_allowed`); missing/non-participant IDs return neutral `404` / redirect with `"That conversation is not available."`; empty DM hidden from B until 1st message or explicit open. | `US-11`, `SC-002` |
| **V-03** | Compose & send plain text: send text + emojis + `"https://example.com"` + `"*hello* # title"` + multi-line `Shift+Enter` draft; attempt empty/space/newline sends; type/paste near 1,800, 1,950, and past 2,000 Unicode code points (incl. emojis); switch conversations and return with unsent draft; reload page | Messages send via `Enter` and `Send` button (`Shift+Enter` inserts newline); formatting chars stay literal; counter warns at 1,800/1,950 and oversized paste caps at exactly 2,000 code points with `"Maximum 2,000 characters reached."`; server rejects `> 2000` (`422`); drafts survive conversation switches in-session and clear on send/reload/sign-out. | `US-28`, `SC-003` |
| **V-04** | Safe linkification & zero previews: send `"Check https://example.com."`, `"(https://en.wikipedia.org/wiki/Foo_(bar))"`, `"www.example.com"`, `"javascript:alert(1)"`, and image/video URLs | Only `http://`/`https://` render as `<a target="_blank" rel="noopener noreferrer">` with unmatched trailing punctuation outside; balanced parens stay inside; bare `www.` and unsafe schemes stay inert plain text; 0 thumbnails, 0 preview cards, 0 embeds. | `US-28`, `US-30`, `SC-004`, `SC-006` |
| **V-05** | Pure WhatsApp anatomy & reusable group seam: seed multi-day DM (`"Today"`, `"Yesterday"`, `"21 December 2026"`) with same-minute bursts via test-only `POST /api/v1/__test__/seed-messages`; inspect desktop hover/focus tooltip and mobile/keyboard time-button detail popover; run Vitest suite for `<MessageFeed>` group sender-label & centered system-notice variants | Chronological oldest-top/newest-bottom order preserved (`seq` tie-breaker); own right / other left; 24-hour `HH:MM` and full date/time `"21 December 2026, 14:05"` (`hourCycle: "h23"`); `Escape` closes detail popover without deselecting DM; sender name omitted in DMs & own bubbles; group left-aligned shows sender `display_name`; system notices centered & distinct. | `US-29`, `SC-005` |
| **V-06** | Strict text-only media rejection & absent controls: paste image, paste mixed text+image over existing draft, drag/drop doc onto composer and feed, drop multiple files; inspect sidebar/header/composer | Every non-text attempt rejected cleanly with `"Only text messages are supported."`, zero uploads, zero navigation away; mixed paste leaves existing draft untouched; 0 attachment, voice, sticker, GIF, call, reaction, pin, disappearing, thread, rich-text, filter, or dead `"New group"` controls exist. | `US-30`, `SC-006` |
| **V-07** | Long history pagination & identity continuity: seed 120 messages in one DM via test-only `POST /api/v1/__test__/seed-messages`; open DM, verify newest 50 loaded and scrolled to bottom; click `"Load older messages"` / scroll top to load previous pages; update `display_name` in `/settings` | Reading position remains stable when older pages prepend; updated `display_name` and original-casing `@username` appear consistently in directory, sidebar DM rows, and DM header. | `US-28`, `US-29`, `SC-007` |
| **V-08** | Responsive shell & WCAG 2.2 AA: verify `1280x720`, `390x844`, and `320x640` viewports, mobile single-pane open + `← Back` focus movement/restoration, `Escape` inside search input & composer, contrast `>= 4.5:1`, touch targets `>= 44x44px`, English copy | 0 horizontal overflow down to `320px`; `Escape` inside search/composer never deselects active DM; focus moves to conversation `<h1>` on mobile open and restores on `← Back`; 100% English copy; `001` & updated `002` suites pass. | `US-10`–`US-30`, `SC-008` |
| **V-09** | Rate limiting: burst `> 30` directory searches in 60s and `> 20` message sends in 10s; confirm neutral `429` + `Retry-After` | Neutral `"Too many attempts. Please wait a moment and try again."` shown; throttled send preserves unsent draft intact and does not display the message as sent. Reset via `DELETE /api/v1/__test__/rate-limits` afterward. | `US-10`, `US-28`, `SC-009` |

---

## Verification Scope Note

- Automated tests in `backend/tests/` and `frontend/tests/` MUST be implemented during Phase 5 (`/speckit-implement`) after Phase 4 (`/speckit-tasks`).
- `POST /api/v1/__test__/seed-messages` (`backend/app/modules/messaging/api/test_router.py`) is strictly mounted only when `APP_ENV == "test"` and `EMAIL_PROVIDER == "stub"`, returning `404` otherwise.
- `002`'s temporary `VITE_ENABLE_SHELL_TEST_SEAM` window seam and `.github/workflows/ci.yml` seam-stripping check are retired in `003` as all `002` and `003` E2E tests run against real PostgreSQL-backed DMs. Verify no private message bodies appear in backend logs.
