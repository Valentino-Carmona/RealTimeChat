# Implementation Plan: Realtime Sidebar and Navigation

**Branch**: `004-realtime-sidebar-and-navigation` | **Date**: 2026-12-26 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/004-realtime-sidebar-and-navigation/spec.md` (covering `US-35`, `US-24`, `US-25`, `US-26`, `US-27`, 16 SP, Sprint 3)

## Summary

`004-realtime-sidebar-and-navigation` builds directly on `001-accounts-and-sessions`, `002-responsive-app-shell`, and `003-direct-messages-and-text-core` to deliver live real-time delivery without reloading (`US-35`), the unified activity-sorted conversation sidebar with previews, 24-hour timestamps, unread badges, and on-demand pagination (`US-24`), live quick filters (`All`, `Direct messages`, `Groups`, `Unread`) (`US-25`), combined sidebar search with strict deduplication (`US-26`), and comfortable `"Unread messages"` divider + stable upward scroll / `"Jump to latest"` reading navigation (`US-27`).

The backend extends the FastAPI modular monolith with a cohesive `realtime` module implementing a `RealtimeBroker` port and single-instance `asyncio` `InMemoryRealtimeBroker` (keeping dependencies strictly acyclic: `messaging -> conversations -> realtime -> accounts`, with `accounts` invoking a minimal `SessionDisconnector` protocol wired via `app.state` so logouts, token-reuse revocations, and password resets terminate sockets immediately without circular imports). Native WebSockets (`WS /api/v1/ws?ticket=...`) authenticate exclusively via single-use 30-second opaque tickets issued by `POST /api/v1/auth/ws-ticket` with `Origin` CSWSH validation and a one-time PostgreSQL active-session check released immediately after handshake. Alembic migration `0004_realtime_sidebar_and_read_state.py` adds the monotonic single chronological read cursor (`last_read_seq`, `last_read_at`) to `conversation_members` plus two targeted indexes. The frontend adds a WebSocket sync manager in `features/realtime/`, upgrades `ShellSidebar` with quick filters, `CombinedSidebarSearch`, previews (`"You: "` for own DM messages), `"99+"`-capped unread badges, and on-demand pagination, and upgrades `MessageFeed` with pinned `"Unread messages"` dividers, `>50`-unread cursor tracking, background-tab read clearing, gentle auto-scroll, and `"Jump to latest"` — all with zero new dependencies, zero external services, zero synthetic production groups, WCAG 2.2 AA compliance, and 100% English UI copy.

## Technical Context

**Language/Version**: Backend Python 3.13+ (`uv`); Frontend TypeScript 5.7+ (`strict: true`, `noUncheckedIndexedAccess: true`) on Node.js 22 LTS (verified from `backend/pyproject.toml`, `frontend/package.json`, `.github/workflows/ci.yml`)  
**Primary Dependencies** (zero additions):
- *Backend*: FastAPI (with Starlette native WebSockets), Pydantic v2, Uvicorn (single async worker), SQLAlchemy 2.0 async (`asyncpg`), Alembic, `pwdlib[argon2]`, `PyJWT`, `httpx`
- *Frontend*: React `19.0.0`, `react-dom` `19.0.0`, `react-router-dom` `7.2.0`, Vite `6.1.0`, Tailwind CSS `4.0.6` (`@tailwindcss/vite`), `@tanstack/react-query` `5.66.0`, `zustand` `5.0.3`, `lucide-react` `0.475.0`, `@radix-ui/react-label`, `@radix-ui/react-slot`, `class-variance-authority`, `clsx`, `tailwind-merge`  
**Storage**: PostgreSQL 17 (`postgres:17-alpine` locally/CI; Neon PostgreSQL Free Tier with PgBouncer transaction pooling in prod). Existing migrations `0001`–`0003`; new migration `0004_realtime_sidebar_and_read_state.py` alters `conversation_members` (`last_read_seq`, `last_read_at`) and adds two indexes. In-memory ephemeral `InMemoryWsTicketStore` and `InMemoryRealtimeBroker` (no Redis, zero new browser `localStorage` keys).  
**Testing**:
- *Backend*: `ruff check`, `ruff format --check`, `mypy --strict app tests`, Alembic round-trip (`upgrade -> downgrade -> upgrade`), `pytest --cov=app` (`fail_under = 85`, unit + real PostgreSQL integration + WebSocket tests)
- *Frontend*: `ESLint`, `tsc --noEmit`, `Vitest` + React Testing Library + `jsdom` (`test:coverage`), `Playwright` E2E (Chromium)  
**Target Platform**: Render Free Tier Web Service (backend Linux container, 512 MB RAM, 0.1 shared CPU, single async worker) + Render Static Site (frontend SPA, viewports `320px` to wide desktop)  
**Project Type**: Full-stack web application monorepo (`backend/`, `frontend/`, `docker-compose.yml`)  
**Performance Goals**: Instantaneous in-process WS push after DB commit (`< 250ms` local/same-region target, no reload); unified sidebar keyset pagination (`50` default, `1..100` max); combined search capped at `20` conversations + `20` deduplicated users (`250ms` client debounce); zero idle DB connections held during open WS lifetime; in-memory `30s` `ping`/`pong` heartbeat conserving Neon compute hours  
**Constraints**:
- Strictly text-only: zero media, zero global message-body search, zero synthetic production groups, zero unbuilt `005`–`012` controls (`Constitution Principle I`, `FR-033`)
- Zero new dependencies or external services (no Redis, no WS client libraries, no date libraries)
- Single-use 30s WS ticket via `POST /api/v1/auth/ws-ticket`; no long-lived tokens in WS URLs (`Constitution Principle VI`)
- Immediate WS termination (`4401`) on logout, token-reuse revocation, password reset, and idle session expiry (`post_revocation_events == 0`)
- Single chronological read cursor (`last_read_seq`) with `>50`-unread deferral and immediate read clearing in hidden/backgrounded tabs open at the bottom
- Server UTC authority; client 24-hour local formatting (`hourCycle: "h23"`) reusing `date-format.ts`
- `InMemoryRateLimiter` user-keyed rules (`ws-ticket`: `30/60s`, `search`: `30/60s`, `read`: `60/10s`); `Cache-Control: no-store` extended to `/api/v1/search`
- WCAG 2.2 AA (`>= 4.5:1` contrast, `>= 44x44px` touch targets, `Escape` override on `<input type="search">`, `prefers-reduced-motion`, zero overflow down to `320px`), 100% English UI; `.agents/skills/shadcn/SKILL.md` explicitly NOT applicable
- Full backward compatibility with `001`–`003` routes/APIs (`GET /api/v1/users/search` untouched, `GET /api/v1/conversations` strictly additive, `"No conversations yet"` heading preserved); intentional test selector/assertion deltas documented in [contracts/rest-api.md](contracts/rest-api.md) §2 and [contracts/ui-routes.md](contracts/ui-routes.md) §5  
**Scale/Scope**: Sprint 3 (`004-realtime-sidebar-and-navigation`) — 5 backlog stories (`US-35`, `US-24`, `US-25`, `US-26`, `US-27`, 16 SP), 33 functional requirements (`FR-001`–`FR-033`), 8 invariants (`INV-1`–`INV-8`), 8 success criteria (`SC-001`–`SC-008`), 1 Alembic migration (`0004`), 3 new REST endpoints (+ 2 extended), 1 WebSocket endpoint, zero offline-queue/banner features (`012`).

> **Environment Note (verified 2026-12-26)**: Active branch/feature directory is `specs/004-realtime-sidebar-and-navigation/`. Backend currently includes `app/core/*`, `app/modules/{accounts,conversations,messaging}/*`, and Alembic revisions `0001`–`0003`. Frontend includes `features/{accounts,shell,conversations,messaging}/*`. `.specify/extensions.yml` does not exist.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Pre-Design & Post-Design Gate Evaluation (`.specify/memory/constitution.md` v1.1.0)

| Principle | Pre-Design | Post-Design | Evidence / Notes |
| --- | --- | --- | --- |
| **I. Strict Text-Only Scope & Explicit Exclusions** | PASS | PASS | Zero media, zero global message-body search (`INV-5`, `R-07`), zero synthetic production groups (`filter=groups` returns `[]`), zero unbuilt `005`–`012` controls (`FR-033`). Seam events (`message_edited`, `message_deleted`, `group_updated`) verified strictly via unit/integration tests (`R-14`). |
| **II. Pure WhatsApp Message Anatomy & Accessible UI** | PASS | PASS | Unified live-sorted sidebar, exact quick filters (`All`, `Direct messages`, `Groups`, `Unread`), single combined search bar, `"You: "` own DM preview prefix, `"99+"` visual badge with exact accessible count, `"Unread messages"` divider, stable scroll + `"Jump to latest"` button, WCAG 2.2 AA, `Escape` guard override on `<input type="search">` (`R-11`), 100% English literals; `.agents/skills/shadcn/SKILL.md` excluded. |
| **III. Authoritative Domain Invariants & Privacy Boundaries** | PASS | PASS | Server UTC timestamps, authoritative SQL `unread_count` & `first_unread_seq`, monotonic clamped `last_read_seq` (`R-04`), participant-only `404 conversation_unavailable`, deduplicated search preserving `003` `INV-3` empty-DM visibility (`R-07`), `existence_leakage == 0` on WS dispatch. |
| **IV. Resource-Efficient Modern Stack (Render & Neon Free Tiers)** | PASS | PASS | Exact existing stack, zero new dependencies, zero Redis, in-memory `asyncio` `InMemoryRealtimeBroker` behind `RealtimeBroker` port, ephemeral in-memory WS ticket store, `30s` memory-only `ping`/`pong`, DB connection released right after WS handshake, keyset sidebar pagination (`50` default), conservative indexes (`R-01`–`R-06`, `R-12`). |
| **V. Modular Monolith & Clean Architectural Boundaries** | PASS | PASS | Adds cohesive `backend/app/modules/realtime/` with strictly acyclic DAG (`messaging -> conversations -> realtime -> accounts`); `accounts` uses minimal `SessionDisconnector` port wired via `app.state` (`R-02`). Frontend mirrors with `features/realtime/`. Zero speculative future folders (`blocking`). |
| **VI. Security, Cross-Origin Multi-Device Auth & Real Transactional Email** | PASS | PASS | Single-use 30s opaque tickets (`POST /api/v1/auth/ws-ticket`), SHA-256 ticket storage, no tokens in WS URLs, `Origin` CSWSH enforcement (`4403`), one-time DB session re-check on upgrade, immediate socket revocation on logout/token-reuse/password-reset + per-send expiry check (`4401`), `Cache-Control: no-store` on `/api/v1/search`, user-keyed rate limits, message bodies omitted from logs (`R-01`, `R-02`, `R-12`). |
| **VII. Reliability, Multi-Device Consistency & Honest Offline Recovery** | PASS | PASS | Durable PostgreSQL read cursor (`0004`), live `message_created` and `read_state_updated` broadcast across all active tabs/devices of each authorized participant, transparent WS reconnect with exponential backoff and quiet sidebar + open conversation refresh (`R-03`). Visible offline banners, `"Not sent"`/`"Retry"` queues, and full event-cursor catch-up remain cleanly deferred to `012-offline-recovery`. |
| **VIII. Test-Backed Quality Gates & Spec-Driven Delivery** | PASS | PASS | Full existing CI parity (`ruff`, `mypy --strict`, Alembic round-trip, `pytest` with real PG + WS, `ESLint`, `tsc --noEmit`, `Vitest`, `Playwright E2E`). `V-01`–`V-10` in [quickstart.md](quickstart.md) cover all stories, negative paths, and cross-sprint seams. Zero unresolved ambiguities requiring `grill-me`. |

**Gate status**: **PASS (Pre-Design 8/8, Post-Design 8/8)**. No constitutional violations exist.

---

## Phase 0 & Phase 1 Artifacts

- **Phase 0 Research**: [research.md](research.md) — 14 decisions (`R-01`–`R-14`) in strict `Decision / Rationale / Alternatives considered` format resolving all deferred assumptions (`A-001`–`A-012`), WS ticket/CSWSH security, acyclic `RealtimeBroker` wiring, single read cursor, `>50`-unread state machine, hidden-tab read clearing, combined search deduplication, `Escape` override, pagination, and seam testing.
- **Phase 1 Data Model**: [data-model.md](data-model.md) — Alembic migration `0004_realtime_sidebar_and_read_state.py`, indexes, derived SQL `ConversationSummary` / `CombinedSearchResult`, atomic monotonic read-cursor update, in-memory `WsTicketRecord` / `ClientConnection`, and client `SidebarFilterState` / `VisitReadTracker` state transitions.
- **Phase 1 Contracts**:
  - [contracts/rest-api.md](contracts/rest-api.md) — `POST /api/v1/auth/ws-ticket`, extended `GET /api/v1/conversations` & `GET /api/v1/conversations/{id}`, `POST /api/v1/conversations/{id}/read`, `GET /api/v1/search`, side-effect deltas on existing `001`/`003` routes, rate limits, and backward-compatibility note.
  - [contracts/websocket-protocol.md](contracts/websocket-protocol.md) — `WS /api/v1/ws?ticket=...`, handshake validation, close codes, `v: 1` envelope, active events (`connected`, `ping`/`pong`, `message_created`, `read_state_updated`), and extensible seam events (`message_edited`, `message_deleted`, `group_updated`).
  - [contracts/ui-routes.md](contracts/ui-routes.md) — Unified sidebar anatomy, quick filters, `CombinedSidebarSearch`, `"Unread messages"` divider, `"Jump to latest"`, exact English copy, WCAG 2.2 AA requirements, and intentional `003` test selector deltas.
- **Phase 1 Validation Guide**: [quickstart.md](quickstart.md) — Prerequisites, setup/migration/CI commands, `V-01`–`V-10` validation scenarios, and Render/Neon operational notes.

---

## Full Requirement, Invariant, Success Criteria, Clarification & Edge-Case Traceability

### User Stories (`US-35`, `US-24`, `US-25`, `US-26`, `US-27`) → Design Map

- **`US-35` (Receive live updates without reloading, 5 SP)** → `R-01`–`R-03`, `R-14`, `contracts/websocket-protocol.md`, `contracts/rest-api.md` §1/§6, `quickstart.md` `V-01`, `V-02`, `V-09`
- **`US-24` (Unified live-sorted sidebar, 3 SP)** → `R-04`–`R-06`, `R-08`, `R-12`, `R-13`, `data-model.md` §1–§2, `contracts/rest-api.md` §2–§4, `contracts/ui-routes.md` §2, `quickstart.md` `V-03`, `V-04`
- **`US-25` (Quick filters, 2 SP)** → `R-06`, `R-08`, `data-model.md` §2.1/§4.1, `contracts/rest-api.md` §2, `contracts/ui-routes.md` §2.2/§2.5, `quickstart.md` `V-05`
- **`US-26` (Combined sidebar search, 3 SP)** → `R-07`, `R-11`, `data-model.md` §2.2, `contracts/rest-api.md` §5, `contracts/ui-routes.md` §2.1, `quickstart.md` `V-06`
- **`US-27` (Unread dividers & stable scroll, 3 SP)** → `R-04`, `R-09`, `R-10`, `data-model.md` §4.2–§4.3, `contracts/rest-api.md` §4, `contracts/ui-routes.md` §3, `quickstart.md` `V-07`, `V-08`

### Functional Requirements (`FR-001`–`FR-033`) → Plan / Artifact Map

| FR | Summary | Design Location |
| --- | --- | --- |
| `FR-001` | Active authenticated session required for WS, sidebar, search, read-state | `R-01`, `contracts/rest-api.md` §1–§5, `contracts/websocket-protocol.md` §1 |
| `FR-002` | Immediate WS termination on sign-out, expiry, or revocation | `R-02`, `contracts/rest-api.md` §6, `contracts/websocket-protocol.md` §2/§7 |
| `FR-003` | Instant live message arrival + sidebar reorder across all active sessions/tabs | `R-02`, `R-03`, `contracts/websocket-protocol.md` §5.3 |
| `FR-004` | Extensible live edit/delete/quoted-preview contract (`007` seam) | `R-03`, `R-14`, `contracts/websocket-protocol.md` §6.1–§6.2 |
| `FR-005` | Extensible live group governance/system-notice contract (`008`/`009` seam) | `R-03`, `R-14`, `contracts/websocket-protocol.md` §6.3 |
| `FR-006` | Transparent automatic WS reconnect + quiet sidebar & open conversation refresh | `R-03`, `contracts/websocket-protocol.md` §2/§5.1 |
| `FR-007` | Unified activity-sorted sidebar with deterministic tie-breaker & on-demand pagination | `R-06`, `R-12`, `data-model.md` §2.1, `contracts/rest-api.md` §2 |
| `FR-008` | Live reorder to top on incoming message across all active tabs | `R-03`, `contracts/websocket-protocol.md` §5.3 |
| `FR-009` | Row anatomy: title, preview (`"You: "` own DM), 24h time/date, badge (`1..99`, `"99+"` w/ exact a11y) | `R-05`, `R-08`, `R-13`, `contracts/ui-routes.md` §2.3 |
| `FR-010` | Empty 0-message DM continuity (`003` `INV-3`) & 0→1 live reveal | `R-05`, `data-model.md` §2.1, `contracts/websocket-protocol.md` §5.3 |
| `FR-011` | Cleared-DM empty preview seam (`005`) | `R-05`, `R-14`, `data-model.md` §2.1 |
| `FR-012` | Non-negative unread excluding own messages; live clearing across viewer tabs | `R-04`, `contracts/rest-api.md` §4, `contracts/websocket-protocol.md` §5.4 |
| `FR-013` | Four quick filters (`All`, `Direct messages`, `Groups`, `Unread`) | `contracts/ui-routes.md` §2.2 |
| `FR-014` | Server-side filtering over full authorized set; reset on reload & `"Back to app"` | `R-06`, `R-08`, `contracts/rest-api.md` §2, `contracts/ui-routes.md` §1 |
| `FR-015` | Live **Unread** filter add on arrival & removal on read across tabs | `contracts/websocket-protocol.md` §5.3–§5.4 |
| `FR-016` | Friendly empty states per filter (incl. all-caught-up **Unread**, honest empty **Groups**) | `R-06`, `contracts/ui-routes.md` §2.5 |
| `FR-017` | Single combined sidebar search bar replacing `003` directory-only input | `R-07`, `contracts/ui-routes.md` §2.1/§5 |
| `FR-018` | Case-insensitive literal matching, `@` username-only, self excluded, bounded, zero body search | `R-07`, `data-model.md` §2.2, `contracts/rest-api.md` §5 |
| `FR-019` | Labeled sections (`Conversations`, `People`), omit empty, strict deduplication | `R-07`, `contracts/rest-api.md` §5, `contracts/ui-routes.md` §2.1 |
| `FR-020` | Empty/whitespace/lone-`@` exits search and restores prior active filter | `R-07`, `contracts/ui-routes.md` §2.1 |
| `FR-021` | Selecting search result clears search (restoring prior filter) and opens conversation | `contracts/ui-routes.md` §2.1 |
| `FR-022` | Friendly no-results empty state (incl. self-only match) | `R-07`, `contracts/ui-routes.md` §2.5 |
| `FR-023` | Open at bottom; single read cursor; `>50` unread holds badge & delays divider until loaded | `R-04`, `R-09`, `data-model.md` §4.2–§4.3 |
| `FR-024` | `"Unread messages"` divider persists for visit; dismisses on switch/back/reload/send | `R-09`, `contracts/ui-routes.md` §3.1 |
| `FR-025` | Near-bottom incoming message (incl. hidden tabs) auto-scrolls gently & marks read | `R-09`, `R-10`, `contracts/websocket-protocol.md` §5.3 |
| `FR-026` | Scrolled-up (`>120px`) shows `"Jump to latest"`, preserves scroll, holds unread, shows count | `R-09`, `R-10`, `contracts/ui-routes.md` §3.2–§3.3 |
| `FR-027` | Activating `"Jump to latest"` (or manual bottom scroll) jumps immediately, hides button, clears unread | `R-09`, `R-10`, `contracts/ui-routes.md` §3.3 |
| `FR-028` | Own send while scrolled up dismisses divider and scrolls to bottom | `R-09`, `data-model.md` §4.3 |
| `FR-029` | Authoritative `display_name` (spaces preserved) & original `@username` across sidebar/search/live | `data-model.md` §2, `contracts/ui-routes.md` §2.1/§2.3 |
| `FR-030` | `002` shell integration, mobile focus, filter persist/reset, `Escape` override on search input | `R-08`, `R-11`, `contracts/ui-routes.md` §1/§2.1 |
| `FR-031` | WCAG 2.2 AA (`4.5:1`, `44x44px`, `320px` 0 overflow, `prefers-reduced-motion`) & exact English literals | `R-08`, `R-10`, `contracts/ui-routes.md` §4 |
| `FR-032` | Observable rate limiting on search & read-state mutations with neutral `429` notice | `R-12`, `contracts/rest-api.md` Rate Limiting Summary |
| `FR-033` | Zero synthetic prod groups/prohibited controls; seam verification | `R-14`, `contracts/ui-routes.md` §4, `quickstart.md` `V-09` |

### Invariants (`INV-1`–`INV-8`), Success Criteria (`SC-001`–`SC-008`) & Clarifications

- `INV-1` → `R-01`, `R-02` · `INV-2` → `R-02`, `R-03` · `INV-3` → `R-05`, `R-06`, `R-12` · `INV-4` → `R-06`, `R-08` · `INV-5` → `R-07` · `INV-6` → `R-04`, `R-09`, `R-10` · `INV-7` → `R-03`, `R-14` · `INV-8` → `R-08`, `R-11`, `R-12`, `R-13`.
- `SC-001`–`SC-008` → Directly verified by `V-01`–`V-10` in [quickstart.md](quickstart.md).
- **Clarifications (Session 2026-12-26)**: All 10 Q&As and all 3 repository-evidence notes are incorporated verbatim (`>50` unread opens at bottom with badge held at full count `R-04`/`R-09`; hidden/backgrounded tabs mark read immediately `R-09`; transparent reconnect quietly refreshes sidebar + open conversation `R-03`; `"99+"` badge cap w/ exact assistive count `R-08`; `"Jump to latest"` visible whenever scrolled upward w/ waiting indicator on arrival `R-10`; `"You: "` prefix on own DM previews `R-05`; quick filter resets on reload and `"Back to app"` `R-08`; `Escape` inside non-empty sidebar search leaves search text and active conversation unchanged `R-11`; on-demand sidebar pagination `R-06`/`R-12`; empty-DM search visibility `R-07`; 24h `hourCycle: "h23"` format `R-13`).

### Edge Cases → Concrete Technical Decisions

| Edge Case Group (`spec.md`) | Technical Decision |
| --- | --- |
| Bottom vs scrolled-up arrival / manual scroll-back / own send | `BOTTOM_STICK_THRESHOLD_PX = 120`, `pendingNewCount`, `highestSeenBottomSeq`, own send dismisses divider (`R-09`, `R-10`) |
| Two tabs of same user (send / read sync) | Per-user `message_created` and `read_state_updated` broadcasts over `InMemoryRealtimeBroker` (`R-02`, `R-03`) |
| `>50` unread messages (e.g., 60 unread) | `first_unread_seq` snapshot, defer divider & `POST .../read` until `loadedItems[0].seq <= visitFirstUnreadSeq` (`R-04`, `R-09`) |
| Divider lifecycle during visit | Visit-scoped `visitFirstUnreadSeq` stays pinned after badge clears; cleared on switch/Back/reload/send (`R-09`) |
| Search deduplication, boundaries, empty/lone-`@`, literal chars | `normalize_directory_query` + SQL `NOT EXISTS` visible DM + `20` cap per section (`R-07`) |
| Filter restore vs reset lifecycle | `AppShell` React state preserves across search/switch/mobile Back; resets on reload/`"Back to app"` (`R-08`) |
| `>100` conversations pagination & full-set filters | Keyset `(effective_activity_at DESC, id ASC)` + SQL `filter` + `IntersectionObserver` (`R-06`, `R-12`) |
| Empty 0-message DM & 0→1 reveal | `last_message_preview = null` until 1st message; `message_created` pushes full summary to recipient (`R-05`, `contracts/websocket-protocol.md` §5.3) |
| Tied activity timestamps | Deterministic `id ASC` tie-breaker (`R-06`, `A-006`) |
| Transient disconnect vs revoked/expired session | Exponential backoff + quiet refresh on reconnect vs immediate `4401` close + 1 refresh attempt (`R-01`–`R-03`) |
| Non-participant / unauthorized access | Handshake checks + `require_participant` (`404 conversation_unavailable`) + participant-targeted broker (`R-01`, `R-02`) |
| Display-name update propagation | Live SQL join on `users.display_name` + cache invalidation (`001` continuity) |
| Responsive `320px`, `44x44px`, `Escape` override | `CombinedSidebarSearch` `onKeyDown` `preventDefault()`, `min-h-11`, `truncate`, zero overflow (`R-11`, `contracts/ui-routes.md`) |
| Rate-limiting bursts | `WS_TICKET_USER_RULE`, `SIDEBAR_SEARCH_USER_RULE`, `CONVERSATION_READ_USER_RULE` (`R-12`) |
| Cross-sprint seams (`005`, `007`, `008`, `009`) | Typed `v: 1` events + `preview`/`group` seams verified in `pytest`/`Vitest` without synthetic prod data (`R-14`) |

## Project Structure

### Documentation (this feature)

```text
specs/004-realtime-sidebar-and-navigation/
├── spec.md                              # Source specification (untouched)
├── checklists/
│   └── requirements.md                  # Phase 1 checklist (untouched)
├── plan.md                              # This file (/speckit-plan output)
├── research.md                          # Phase 0 output (R-01 to R-14)
├── data-model.md                        # Phase 1 output (migration 0004, projections, state models)
├── quickstart.md                        # Phase 1 output (V-01 to V-10 validation guide)
└── contracts/                           # Phase 1 output
    ├── rest-api.md                      # New/extended /api/v1/* endpoints & rate limits
    ├── websocket-protocol.md            # WS /api/v1/ws, v:1 envelope, active & seam events
    └── ui-routes.md                     # Sidebar, filters, search, divider, scroll, a11y, test deltas
```

### Source Code (repository root — affected paths only)

```text
RealTimeChat/
├── backend/
│   ├── alembic/versions/
│   │   └── 0004_realtime_sidebar_and_read_state.py
│   ├── app/
│   │   ├── main.py                      # Instantiate InMemoryRealtimeBroker + ticket store on app.state; mount realtime_router and search_router; add /api/v1/search to _NO_STORE_PREFIXES
│   │   ├── core/
│   │   │   └── rate_limit.py            # Add WS_TICKET_USER_RULE, SIDEBAR_SEARCH_USER_RULE, CONVERSATION_READ_USER_RULE
│   │   └── modules/
│   │       ├── accounts/
│   │       │   ├── domain/ports.py      # Add minimal SessionDisconnector protocol
│   │       │   ├── application/service.py # Optional session_disconnector calls on logout, refresh (reuse/expiry), password reset
│   │       │   └── api/
│   │       │       ├── dependencies.py  # Add get_realtime_broker / get_session_disconnector
│   │       │       └── router.py        # Pass session_disconnector to AccountsService
│   │       ├── realtime/                # New module (Constitution Principle V)
│   │       │   ├── domain/
│   │       │   │   ├── events.py        # v:1 EventEnvelope, active & seam payload dataclasses
│   │       │   │   └── ports.py         # RealtimeBroker protocol (Redis-ready seam)
│   │       │   ├── infrastructure/
│   │       │   │   ├── ticket_store.py  # Bounded SHA-256 InMemoryWsTicketStore (30s TTL, single-use)
│   │       │   │   └── in_memory_broker.py # asyncio InMemoryRealtimeBroker (expiry check, 5s send timeout)
│   │       │   └── api/
│   │       │       └── router.py        # POST /api/v1/auth/ws-ticket & WS /api/v1/ws
│   │       ├── conversations/
│   │       │   ├── domain/entities.py   # Extend ConversationSummary; add CombinedSearchResult, ReadStateResult, SidebarFilter
│   │       │   ├── infrastructure/
│   │       │   │   ├── models.py        # Add last_read_seq, last_read_at + indexes on ORM models
│   │       │   │   └── repository.py    # Keyset paginated filtered sidebar, combined deduplicated search, atomic mark_read
│   │       │   ├── application/
│   │       │   │   ├── cursor.py        # Base64url (effective_activity_at, id) cursor codec
│   │       │   │   └── service.py       # list_conversations, search_combined, mark_conversation_read + read_state_updated publish
│   │       │   └── api/
│   │       │       ├── schemas.py       # Additive ConversationSummaryResponse/ListResponse, MarkReadRequest/Response, CombinedSearchResponse
│   │       │       └── router.py        # Extend GET /conversations, GET /conversations/{id}; add POST /conversations/{id}/read & GET /api/v1/search
│   │       └── messaging/
│   │           ├── application/service.py # Publish targeted message_created via RealtimeBroker after DB commit
│   │           └── api/router.py        # Pass realtime_broker to MessagingService
│   └── tests/
│       ├── unit/                        # Ticket store, broker expiry/revocation, cursor codec, preview truncation, v:1 seam schemas
│       └── integration/
│           ├── test_conversations.py    # Update L100 (additive has_more/next_cursor) and L265 / L488-L492 ordering assertions for effective_activity_at DESC, id ASC
│           ├── test_realtime_ws.py      # Ticket auth, Origin CSWSH, logout/reset close 4401, multi-tab message_created & read_state_updated (loop-isolated Starlette TestClient.websocket_connect or loopback uvicorn fixture)
│           └── test_sidebar_search_and_read.py # Activity sort, tie-break, pagination, filters, combined search dedup, read cursor clamping, rate limits
└── frontend/
    └── src/
        ├── index.css                    # Add unread badge / divider / jump-to-latest WCAG AA tokens if needed
        ├── app/
        │   ├── App.tsx                  # Disconnect WS cleanly on sign-out
        │   └── router.tsx               # Mount RealtimeProvider inside AuthGuard; pass paginated conversations + filter state
        └── features/
            ├── accounts/
            │   └── api.ts               # Update useUpdateDisplayName to invalidate combined search query key (alongside conversations)
            ├── realtime/                # New frontend slice (mirrors backend)
            │   ├── types.ts             # v:1 event union (active + seam payloads)
            │   ├── event-handlers.ts    # Pure cache-update & seam reducers (testable in Vitest)
            │   └── use-realtime-sync.ts # Ticket fetch, WS lifecycle, 30s ping, backoff reconnect, quiet refetch, 4401 refresh
            ├── conversations/
            │   ├── types.ts             # Additive summary/list fields, CombinedSearchResponse, MarkReadResponse, SidebarFilter
            │   ├── api.ts               # useConversationsInfiniteQuery(filter), useOpenDm (activity-sorted InfiniteData upsert), useCombinedSearch, useMarkConversationRead
            │   └── components/
            │       ├── CombinedSidebarSearch.tsx # Replaces and deletes DirectorySearch.tsx (dedup sections, Escape override, clear button)
            │       └── SidebarFilterTabs.tsx     # All / Direct messages / Groups / Unread (44px, aria-pressed)
            ├── messaging/
            │   ├── api.ts               # Update useSendMessage cache update for InfiniteData<ConversationListResponse> across cached filters
            │   ├── date-format.ts       # Add formatSidebarActivityTime reusing existing h23 formatters
            │   └── components/
            │       ├── MessageFeed.tsx  # Unread divider, >50 cursor, IntersectionObserver, gentle scroll, Jump to latest (derives new bottom arrivals directly from items growth / prevLastItemIdRef)
            │       ├── UnreadDivider.tsx # Centered "Unread messages" separator
            │       └── JumpToLatestButton.tsx # Sticky floating button w/ waiting count badge
            └── shell/
                ├── conversation-data.tsx # Optional additive preview, effectiveActivityAt, lastMessageSenderId, unreadCount, firstUnreadSeq, lastReadSeq
                ├── AppShell.tsx         # Filter state, WS live integration, VisitReadTracker wiring, pagination callback
                └── components/
                    ├── ShellSidebar.tsx # Mount CombinedSidebarSearch + SidebarFilterTabs + rich rows + pagination sentinel
                    └── ConversationPanel.tsx # Pass VisitReadTracker props to MessageFeed
    └── tests/
        ├── unit/                        # Event handlers & seam reducers, CombinedSidebarSearch (Escape), SidebarFilterTabs, UnreadDivider, JumpToLatest, >50 cursor
        └── e2e/
            ├── direct-messages-and-text-core.spec.ts # Update "Search users" selectors per contracts/ui-routes.md §5
            ├── responsive-app-shell.spec.ts          # Update assertNoProhibitedControls (L190-L199) for FR-013 quick filters per contracts/ui-routes.md §5
            └── realtime-sidebar-and-navigation.spec.ts # V-01..V-10 end-to-end journeys
```

**Structure Decision**: Extends the existing monorepo modular monolith cleanly with `realtime` on both backend and frontend, keeping module imports strictly acyclic (`messaging -> conversations -> realtime -> accounts`). All new endpoints and fields are additive except the intentional UI replacement of `DirectorySearch` with `CombinedSidebarSearch` (`FR-017`). Zero new dependencies, zero external services, and zero speculative future-sprint folders.

## Complexity Tracking

No Constitution Check violations require justification. The `RealtimeBroker` port (Constitution Principles IV–V) and `SessionDisconnector` port directly satisfy substitution, testability, and acyclic-module boundaries.
