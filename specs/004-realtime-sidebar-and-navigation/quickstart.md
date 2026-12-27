# Quickstart Validation Guide: Realtime Sidebar and Navigation

**Feature**: `004-realtime-sidebar-and-navigation` | **Date**: 2026-12-26 | **Spec**: [spec.md](spec.md)

Executable end-to-end validation guide for Sprint 3. Detailed schemas and contracts live in [data-model.md](data-model.md), [contracts/rest-api.md](contracts/rest-api.md), [contracts/websocket-protocol.md](contracts/websocket-protocol.md), and [contracts/ui-routes.md](contracts/ui-routes.md).

---

## 1. Prerequisites

- Docker running locally with PostgreSQL 17 (`docker-compose.yml`)
- Backend environment: Python 3.13+, `uv` (`backend/pyproject.toml`, zero new packages)
- Frontend environment: Node.js 22 LTS, `npm` (`frontend/package.json`, zero new packages), Playwright Chromium installed
- Environment variables configured per existing `.env.example` (test mode uses `APP_ENV=test`, `EMAIL_PROVIDER=stub`)

---

## 2. Setup & Local Run Commands

```bash
# 1. Start PostgreSQL
docker compose up -d postgres

# 2. Apply migrations (includes 0004_realtime_sidebar_and_read_state)
cd backend
uv sync --dev --frozen
uv run alembic upgrade head
uv run alembic downgrade -1
uv run alembic upgrade head

# 3. Start backend (single async worker, WebSocket enabled)
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000

# 4. In a second terminal, start frontend
cd frontend
npm ci
npm run dev
```

---

## 3. Automated CI Gate Commands

```bash
# Backend checks (from backend/)
uv run ruff check .
uv run ruff format --check .
uv run mypy --strict app tests
uv run alembic upgrade head && uv run alembic downgrade base && uv run alembic upgrade head
uv run pytest --cov=app --cov-report=term-missing

# Frontend checks (from frontend/)
npm run lint
npm run typecheck
npm run test:coverage
npm run build

# Playwright E2E (with test-mode backend + built preview frontend running)
npm run test:e2e
```

---

## 4. End-to-End Validation Scenarios (`V-01`–`V-10`)

| ID | Story / SC | Scenario & Steps | Expected Outcome |
| --- | --- | --- | --- |
| **`V-01`** | `US-35` AC-1.1 · `SC-001` | Open browser contexts for User A and User B (plus a second tab for User B). Send a new DM from A to B (including a 0→1 newly opened DM). | Message appears live inside B's open conversation without reload; conversation jumps to top of A's and B's sidebars (both tabs of B) with updated preview (`"You: "` for A, raw text for B) and 24-hour timestamp. |
| **`V-02`** | `US-35` · `SC-002` | (a) Attempt WS connect with invalid/reused ticket or disallowed `Origin`. (b) Sign out / revoke session via password reset while WS is open and send a message from another user. (c) Briefly drop/restart WS connection. | (a) Rejected with `4401` / `4403`, zero data leaked. (b) Socket closes immediately with `4401`, zero post-revocation events delivered, protected view redirects to `/login`. (c) Client reconnects transparently with backoff and quietly refreshes sidebar + open conversation without reloading or showing an offline banner. |
| **`V-03`** | `US-24` AC-2.1–2.4 · `SC-003` | Seed multiple DMs with distinct `effective_activity_at` (including tied timestamps, 0-message DM, multi-line message, and `100` unread messages). Scroll to bottom of sidebar if >50 DMs exist (when seeding `>50` DMs via `POST /api/v1/conversations/dm`, call `DELETE /api/v1/__test__/rate-limits` between batches of 20 to avoid `DM_OPEN_USER_RULE` `429`). | Strict descending `effective_activity_at` with deterministic `id ASC` tie-breaker; 0-message DM shows empty preview & `0` unread (visible only to opener); multi-line preview collapses newlines cleanly; `100` unread shows `"99+"` visually with exact `"100 unread messages"` accessible label; pagination loads next page on demand. |
| **`V-04`** | `US-24` AC-2.4 · `SC-001`, `SC-003` | User B has 2 active tabs open (Tab 1 on sidebar, Tab 2 opens an unread DM). Also verify a backgrounded/hidden tab open at the bottom receiving a new message. | Opening/viewing in Tab 2 clears unread badge to `0` live in Tab 1 without reload. Arriving message in hidden tab open at bottom marks read immediately (`unread_count == 0`). |
| **`V-05`** | `US-25` AC-3.1–3.3 · `SC-004` | Switch across **All**, **Direct messages**, **Groups**, and **Unread** with mixed read/unread DMs (and >50 total DMs so an unread DM sits beyond page 1; call `DELETE /api/v1/__test__/rate-limits` between seeding batches of 20 DMs). Send a message to a previously read DM while **Unread** is active, then read it. Reload page and test Settings → `"Back to app"`. | Each filter shows strictly matching conversations across the entire authorized set. **Groups** shows honest empty state (0 synthetic groups). **Unread** adds the newly messaged DM live and removes it live when read; zero unread shows `"You're all caught up"`. Filter resets to **All** on full reload and `"Back to app"`. |
| **`V-06`** | `US-26` AC-4.1–4.3 · `SC-005` | With an existing DM partner `"Diana"`, an empty DM opened solely by partner `"Eve"`, and a directory user `"Derek"` (no DM), search `"d"`, `"@d"`, `"%_"`, own name, unmatched phrase, and a word appearing only in a message body. Activate **Groups** before searching, then clear search. | `"Diana"` appears strictly under `"Conversations"` (deduplicated from `"People"`); `"Derek"` appears under `"People"`; `"Eve"` remains under `"People"` until first message; `@` matches username only; literal special chars safe; self & message bodies excluded; empty query/lone `@` restores **Groups** filter; no matches shows `"No conversations or people matched your search."`; selecting a row clears search and opens conversation. |
| **`V-07`** | `US-27` AC-5.1–5.4 · `SC-006` | (a) Open DM with 6 unread messages. Switch away and reopen. (b) Near bottom, receive new message. (c) Scroll upward (`>120px`), receive 2 new messages, then click `"Jump to latest"`. (d) Scroll upward with divider visible and send own message. | (a) `"Unread messages"` divider appears above msg #1, badge clears, divider persists during visit and dismisses on switch/reload/reopen. (b) Auto-scrolls gently and stays read (`0`). (c) `"Jump to latest"` visible while scrolled up; scroll position does NOT yank; badge & button show `2` waiting; clicking `"Jump to latest"` jumps immediately to bottom, hides button, clears unread to `0`. (d) Own send dismisses divider and scrolls to bottom. |
| **`V-08`** | `US-27` · `SC-006` (`>50` unread) | Seed 60 unread messages in a DM for User B. Open DM at bottom; send msg #61 while at bottom; scroll upward to load page 2 (containing msg #1); view msg #1 while msg #62 arrives while scrolled up. | Opens at newest message (bottom) with badge at `60` and no divider; msg #61 auto-scrolls and badge becomes `61` (not cleared yet). Loading/viewing msg #1 shows `"Unread messages"` divider above msg #1 and advances read cursor to `61` (clearing `1..61` while leaving msg #62 honestly unread on `"Jump to latest"`). |
| **`V-09`** | `US-35`, `US-24`–`US-26` · `SC-007` | Execute backend `pytest` seam tests (`message_edited`, `message_deleted`, `group_updated` event schemas/broker delivery) and frontend `Vitest` seam tests (cleared-DM empty preview, group rows/filter/search, edit/delete/quoted-preview & governance event reducers). | 100% pass with 0 synthetic production groups and 0 prohibited/unbuilt UI controls in production builds. |
| **`V-10`** | `INV-8` · `SC-008` | Test desktop (`1280x720`) and mobile (`390x844`, `320x640`) viewports, `Escape` inside non-empty sidebar search, mobile `←` Back filter preservation + focus restoration, display-name update propagation, and rapid bursts against `/api/v1/search` & `/read`. | 0 horizontal overflow down to `320px`; touch targets `>= 44x44px`; contrast `>= 4.5:1`; `Escape` preserves both search text and active conversation; mobile Back restores filter and focus; updated `display_name` propagates cleanly; `429` shows neutral retry-later notice without losing input or scroll position; 100% English copy. |

---

## 5. Free-Tier Operational Check (Render & Neon)

- Single Uvicorn worker runs `InMemoryRealtimeBroker` and `InMemoryWsTicketStore` with zero Redis dependency.
- WebSocket handshake releases its PostgreSQL session immediately after the one-time active-session check (zero idle DB connections while sockets remain open).
- Heartbeat `ping`/`pong` executes purely in memory every `30s` (zero Neon wakeups).
