# Implementation Plan: Direct Message Hide and Clear

**Branch**: `005-dm-hide-and-clear` | **Date**: 2026-12-27 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/005-dm-hide-and-clear/spec.md` (covering `US-13` and `US-12`, 7 SP, Sprint 4)

## Summary

`005-dm-hide-and-clear` builds directly on `001-accounts-and-sessions`, `002-responsive-app-shell`, `003-direct-messages-and-text-core`, and `004-realtime-sidebar-and-navigation` to deliver permanent per-user direct message clearing (`US-13`) and non-destructive per-user sidebar hiding with search/direct-link and incoming-message reappearance (`US-12`).

The backend extends `conversation_members` via Alembic migration `0007_dm_hide_and_clear.py` (`is_hidden`, `cleared_at`, `cleared_before_seq`, check constraints, and a partial visible-membership index), adds `POST /api/v1/conversations/{conversation_id}/hide` and `POST /api/v1/conversations/{conversation_id}/clear` with user-keyed rate limits, enforces the single authoritative `(m.created_at, m.seq) > (cm.cleared_at, cm.cleared_before_seq)` cutoff across feeds, pagination, previews, unread counts, and the Sprint 5 search seam, automatically un-hides on reopen (`POST /api/v1/conversations/dm`) or incoming message (`POST /api/v1/conversations/{id}/messages`), and broadcasts strictly user-scoped `dm_hidden`, `dm_unhidden`, and `dm_cleared` `v: 1` WebSocket events via `RealtimeBroker.publish_to_user`. The frontend adds zero-dependency WCAG 2.2 AA `ConversationActionMenu` (in both sidebar DM rows and open DM headers) and `ClearConversationDialog` (with mandatory confirmation, focus trap, and `Escape` isolation), discards unsent in-memory drafts on Hide and confirmed Clear, closes active views cleanly without spurious unavailable notices on Hide, and displays honest English errors across desktop and mobile — with zero new dependencies, zero external services, and 100% backward compatibility with `001`–`004`.

## Technical Context

**Language/Version**: Backend Python 3.13+ (`uv`); Frontend TypeScript 5.7+ (`strict: true`, `noUncheckedIndexedAccess: true`) on Node.js 22 LTS (verified from `backend/pyproject.toml`, `frontend/package.json`)  
**Primary Dependencies** (zero additions):
- *Backend*: FastAPI, Pydantic v2, Uvicorn (single async worker), SQLAlchemy 2.0 async (`asyncpg`), Alembic, `pwdlib[argon2]`, `PyJWT`, `httpx`, `websockets`
- *Frontend*: React `19.0.0`, `react-dom` `19.0.0`, `react-router-dom` `7.2.0`, Vite `6.1.0`, Tailwind CSS `4.0.6` (`@tailwindcss/vite`), `@tanstack/react-query` `5.66.0`, `zustand` `5.0.3`, `lucide-react` `0.475.0`, `@radix-ui/react-label`, `@radix-ui/react-slot`, `class-variance-authority`, `clsx`, `tailwind-merge`  
**Storage**: PostgreSQL 17 (`postgres:17-alpine` locally/CI; Neon PostgreSQL Free Tier with PgBouncer transaction pooling in prod). Existing migrations `0001`–`0006`; new migration `0007_dm_hide_and_clear.py` (`down_revision = "0006_read_state_temporal_check"`) extends `conversation_members` with `is_hidden`, `cleared_at`, `cleared_before_seq`, check constraints, and `idx_conversation_members_user_visible`. Zero new browser `localStorage` keys.  
**Testing**:
- *Backend*: `ruff check`, `ruff format --check`, `mypy --strict app tests`, Alembic round-trip (`upgrade -> downgrade -> upgrade`), `pytest --cov=app` (`fail_under = 85`, unit + real PostgreSQL integration + WebSocket tests)
- *Frontend*: `ESLint`, `tsc --noEmit`, `Vitest` + React Testing Library + `jsdom` (`test:coverage`), `Playwright` E2E (Chromium)  
**Target Platform**: Render Free Tier Web Service (backend Linux container, 512 MB RAM, 0.1 shared CPU, single async worker) + Render Static Site (frontend SPA, viewports `320px` to wide desktop)  
**Project Type**: Full-stack web application monorepo (`backend/`, `frontend/`, `docker-compose.yml`)  
**Performance Goals**: Instant UI feedback without reload (`SC-001`); tuple cutoff `(created_at, seq) > (cleared_at, cleared_before_seq)` uses existing `idx_messages_conversation_created_seq` with zero extra indexes on `messages`; partial index `idx_conversation_members_user_visible` keeps sidebar and combined search fast on Neon Free Tier; in-memory `RealtimeBroker.publish_to_user` delivers multi-tab convergence promptly without extra DB polling  
**Constraints**:
- Strictly text-only: zero media, zero prohibited controls, zero out-of-scope blocking/search-UI/group features (`Constitution Principle I`)
- Zero new dependencies or external services (zero Radix dialog/menu packages added; accessible ARIA menu and portal alertdialog built with existing React 19 + `lucide-react` + `Button`)
- Strict per-user isolation (`INV-1`): Hide and Clear mutate strictly the acting user's `conversation_members` row and broadcast strictly to `acting_user_id`; zero mutation or events for the other participant
- Monotonic permanent clear cutoff (`INV-2`): `(cleared_at, cleared_before_seq)` serialized under the `conversations` row lock matching `send_message`, never moves backward, never reverts to `NULL`
- `InMemoryRateLimiter` user-keyed rules (`CONVERSATION_HIDE_USER_RULE`: `30/60s`, `CONVERSATION_CLEAR_USER_RULE`: `10/60s`); `Cache-Control: no-store` already active on `/api/v1/conversations*`
- WCAG 2.2 AA (`>= 4.5:1` contrast, `>= 44x44px` primary touch targets, focus trapping & restoration, `Escape` overlay isolation, `0` horizontal overflow down to `320px`), 100% English UI; `.agents/skills/shadcn/SKILL.md` explicitly NOT applicable
- Full backward compatibility with `001`–`004` routes, schemas, and automated tests  
**Scale/Scope**: Sprint 4 part 1 (`005-dm-hide-and-clear`) — 2 backlog stories (`US-13`, `US-12`, 7 SP), 22 functional requirements (`FR-001`–`FR-022`), 8 invariants (`INV-1`–`INV-8`), 7 success criteria (`SC-001`–`SC-007`), 1 Alembic migration (`0007`), 2 new REST endpoints (+ additive `is_hidden` on `ConversationSummaryResponse`), 3 new `v: 1` WebSocket events (`dm_hidden`, `dm_unhidden`, `dm_cleared`).

> **Environment Note (verified 2026-12-27)**: Active feature directory is `specs/005-dm-hide-and-clear`. Backend currently contains `app/core/*`, `app/modules/{accounts,conversations,messaging,realtime}/*`, and Alembic revisions `0001`–`0006` (head: `0006_read_state_temporal_check`). Frontend contains `features/{accounts,shell,conversations,messaging,realtime}/*`. `.specify/extensions.yml` does not exist.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Pre-Design & Post-Design Gate Evaluation (`.specify/memory/constitution.md` v1.1.0)

| Principle | Pre-Design | Post-Design | Evidence / Notes |
| --- | --- | --- | --- |
| **I. Strict Text-Only Scope & Explicit Exclusions** | PASS | PASS | Zero media, zero prohibited controls, zero blocking (`006`), in-conversation search UI (`007`), or group controls (`008`/`009`). Only Hide chat and Clear chat actions on DMs. |
| **II. Pure WhatsApp Message Anatomy & Accessible UI** | PASS | PASS | Cleared DM displays empty preview in sidebar at existing activity position/timestamp (`FR-007`), calm empty prompt in feed, zero stale `"Unread messages"` divider, WCAG 2.2 AA menus & alertdialog (`44x44px`, `4.5:1`, focus trap/restore, `Escape` isolation, `320px` 0 overflow), 100% English copy; `.agents/skills/shadcn/SKILL.md` excluded. |
| **III. Authoritative Domain Invariants & Privacy Boundaries** | PASS | PASS | Server-enforced UTC + `seq` monotonic clear cutoff (`R-01`), strict per-user isolation on `conversation_members` (`INV-1`), participant-only `404 conversation_unavailable` with zero existence leakage, reusable cutoff seam for Sprint 5 `US-34` search (`R-08`), zero duplicate DMs on search/direct-link reopen (`R-03`). |
| **IV. Resource-Efficient Modern Stack (Render & Neon Free Tiers)** | PASS | PASS | Reuses exact existing stack with zero new dependencies, zero Redis, zero extra indexes on `messages`, conservative partial index on `conversation_members`, and existing `InMemoryRealtimeBroker` (`R-01`, `R-04`, `R-06`). |
| **V. Modular Monolith & Clean Architectural Boundaries** | PASS | PASS | Keeps strictly acyclic DAG (`messaging -> conversations -> realtime -> accounts`). Extends existing `conversations`, `messaging`, `realtime`, and `shell` slices with zero speculative modules or circular dependencies. |
| **VI. Security, Cross-Origin Multi-Device Auth & Real Transactional Email** | PASS | PASS | Reuses `get_current_user` active-session enforcement on both new endpoints, `Cache-Control: no-store` on `/api/v1/conversations*`, user-keyed neutral `429` rate limiting (`R-05`), and strictly user-targeted WS broadcasts (`publish_to_user`). |
| **VII. Reliability, Multi-Device Consistency & Honest Offline Recovery** | PASS | PASS | Permanent PostgreSQL persistence for `is_hidden` and `(cleared_at, cleared_before_seq)`; live multi-tab/multi-device convergence via `dm_hidden`, `dm_unhidden`, and `dm_cleared` (`R-04`); honest English error notices on desktop & mobile without corrupting local state (`R-06`, `contracts/ui-routes.md` §4). |
| **VIII. Test-Backed Quality Gates & Spec-Driven Delivery** | PASS | PASS | Full existing CI gates (`ruff`, `mypy --strict`, Alembic round-trip, `pytest` with real PG + WS, `ESLint`, `tsc --noEmit`, `Vitest`, `Playwright E2E`). `V-01`–`V-08` in [quickstart.md](quickstart.md) cover all stories, negative auth paths, concurrency, and a11y. Zero unresolved doubts requiring `grill-me`. |

**Gate status**: **PASS (Pre-Design 8/8, Post-Design 8/8)**. No constitutional violations exist.

---

## Phase 0 & Phase 1 Artifacts

- **Phase 0 Research**: [research.md](research.md) — 9 decisions (`R-01`–`R-09`) in strict `Decision / Rationale / Alternatives considered` format resolving clear-cutoff tie-breaking, read-cursor alignment, search/direct-link/incoming-message un-hide paths, user-scoped convergence events, rate limits, zero-dependency WCAG 2.2 AA menu/dialog components, sidebar row semantics, Sprint 5 search cutoff seam, and clean active-view closure.
- **Phase 1 Data Model**: [data-model.md](data-model.md) — Alembic migration `0007_dm_hide_and_clear.py`, visibility predicate, state machine, atomic SQL transitions, and backend/frontend state models.
- **Phase 1 Contracts**:
  - [contracts/rest-api.md](contracts/rest-api.md) — `POST /api/v1/conversations/{id}/hide`, `POST /api/v1/conversations/{id}/clear`, backward-compatible updates on 7 existing endpoints, and rate limits.
  - [contracts/websocket-protocol.md](contracts/websocket-protocol.md) — User-scoped `v: 1` events (`dm_hidden`, `dm_unhidden`, `dm_cleared`) and interaction with `message_created`.
  - [contracts/ui-routes.md](contracts/ui-routes.md) — Sidebar & header menus, `ClearConversationDialog` copy/focus/dismissal, direct-link reopen, cross-viewport error feedback, keyboard/`Escape` rules, and `001`–`004` test compatibility.
- **Phase 1 Validation Guide**: [quickstart.md](quickstart.md) — Setup, CI parity commands, and `V-01`–`V-08` E2E scenarios mapped to `US` and `SC`.

---

## Full Requirement, Invariant, Success Criteria, Clarification & Edge-Case Traceability

### User Stories (`US-13`, `US-12`) → Design Map

- **`US-13` (Clear a direct message on one's own side, P1, 5 SP)** → `R-01`, `R-02`, `R-04`–`R-06`, `R-08`, `data-model.md` §1–§3, `contracts/rest-api.md` §1.2/§2, `contracts/websocket-protocol.md` §2.3, `contracts/ui-routes.md` §1.2/§2/§4, `quickstart.md` `V-01`, `V-02`, `V-06`–`V-08`
- **`US-12` (Hide a direct message from the sidebar, P2, 2 SP)** → `R-02`–`R-07`, `R-09`, `data-model.md` §1–§3, `contracts/rest-api.md` §1.1/§2, `contracts/websocket-protocol.md` §2.1–§2.2/§3, `contracts/ui-routes.md` §1/§3–§5, `quickstart.md` `V-03`–`V-08`

### Functional Requirements (`FR-001`–`FR-022`) → Plan / Artifact Map

| FR | Summary | Design Location |
| --- | --- | --- |
| `FR-001` | Active session + participant authorization on Hide & Clear; `404` zero existence leakage | `contracts/rest-api.md` §1.1–§1.2, `data-model.md` §3.2–§3.3 |
| `FR-002` | Strict per-user isolation; other participant 100% untouched | `R-01`, `R-02`, `R-04`, `data-model.md` §1/§3, `contracts/websocket-protocol.md` §1 |
| `FR-003` | Clear action in open DM header menu | `R-06`, `contracts/ui-routes.md` §1.2 |
| `FR-004` | Explicit Clear confirmation prompt with per-user permanence copy + Confirm/Cancel | `R-06`, `contracts/ui-routes.md` §2 |
| `FR-005` | Cancel / backdrop / `Escape` dismissal is 100% no-op | `R-06`, `contracts/ui-routes.md` §2/§5 |
| `FR-006` | Monotonic UTC clear cutoff; view immediately empties (0 msgs, 0 separators, 0 unread divider, 0 Jump to latest, calm prompt) | `R-01`, `R-04`, `data-model.md` §3.3/§4.2, `contracts/ui-routes.md` §2 |
| `FR-007` | Cleared DM stays in sidebar at existing sort position & timestamp with blank preview and `0` unread | `R-02`, `data-model.md` §1.2/§2.1, `contracts/rest-api.md` §2 |
| `FR-008` | Permanent exclusion of pre-clear messages across feed, pagination, preview, unread, reloads, hide/reopen | `R-01`, `data-model.md` §2.1, `contracts/rest-api.md` §2 |
| `FR-009` | Reusable server-enforced cutoff seam governing Sprint 5 `US-34` in-conversation search | `R-08`, `data-model.md` §2.1 |
| `FR-010` | Next message after Clear starts fresh on clearing side (no stale unread divider) while continuing partner's thread | `R-01`, `R-02`, `data-model.md` §3.1/§3.3 |
| `FR-011` | Idempotent Clear on empty or already-cleared DM | `R-01`, `data-model.md` §3.3, `contracts/rest-api.md` §1.2 |
| `FR-012` | Hide action in both sidebar DM row action menu AND open DM header menu | `R-06`, `R-07`, `contracts/ui-routes.md` §1.1–§1.2 |
| `FR-013` | Hide removes DM from all sidebar filters & `Conversations` search without deleting history or altering read state | `R-02`, `R-03`, `data-model.md` §2.2/§3.2 |
| `FR-014` | Hiding active open DM closes view cleanly without `"That conversation is not available."` | `R-09`, `contracts/websocket-protocol.md` §2.1, `contracts/ui-routes.md` §1.1/§5 |
| `FR-015` | Hidden partner discoverable in `People` search; reopen via search/direct link restores exact thread across sessions, preserving unread or clear cutoff | `R-03`, `R-04`, `data-model.md` §2.2/§3.4, `contracts/ui-routes.md` §3 |
| `FR-016` | Incoming message from partner automatically resurfaces hidden DM at top of sidebar with preview & cumulative unread badge | `R-02`, `R-03`, `data-model.md` §3.5, `contracts/websocket-protocol.md` §3 |
| `FR-017` | Durable persistence of hidden status & clear cutoff across reloads, sign-out/in, device switches | `data-model.md` §1.1 (`conversation_members` PostgreSQL columns) |
| `FR-018` | Multi-device/multi-tab live convergence for Hide, un-hide (without forcing active view switch), and Clear; zero events to partner | `R-04`, `contracts/websocket-protocol.md` §1–§2 |
| `FR-019` | Honest English error notice on offline/network/server failure without corrupting local state | `R-06`, `contracts/ui-routes.md` §4 |
| `FR-020` | Observable rate limiting on Hide (`30/60s`) & Clear (`10/60s`) with neutral retry-later notice | `R-05`, `contracts/rest-api.md` §3, `contracts/ui-routes.md` §4 |
| `FR-021` | `002`/`004` shell integration, WCAG 2.2 AA (`44x44px`, `4.5:1`, focus trap/restore, `Escape`, `320px` 0 overflow), 100% English, 0 prohibited controls | `R-06`, `R-07`, `contracts/ui-routes.md` §1–§5 |
| `FR-022` | Discard unsent in-memory composer draft on confirmed Clear or Hide (preserve on Cancel) | `R-04`, `R-09`, `data-model.md` §4.2, `contracts/ui-routes.md` §1–§2 |

### Invariants (`INV-1`–`INV-8`), Success Criteria (`SC-001`–`SC-007`) & Clarifications

- `INV-1` → `R-01`, `R-02`, `R-04`, `contracts/rest-api.md` §1 · `INV-2` → `R-01`, `R-08`, `data-model.md` §2.1 · `INV-3` → `R-02`, `R-03`, `data-model.md` §3.1 · `INV-4` → `R-02`, `data-model.md` §3.3/§4.2 · `INV-5` → `R-06`, `R-07`, `R-09`, `contracts/ui-routes.md` §1–§2 · `INV-6` → `R-04`, `data-model.md` §1, `contracts/websocket-protocol.md` §2 · `INV-7` → `R-05`, `R-06`, `contracts/ui-routes.md` §4 · `INV-8` → `R-06`, `R-07`, `contracts/ui-routes.md` §5.
- `SC-001`–`SC-007` → Measurable design targets verified directly by `V-01`–`V-08` in [quickstart.md](quickstart.md).
- **Clarifications (Session 2026-12-27)**: All 5 Q&As are incorporated verbatim: preserve unread count on Hide (`R-02`), Hide exposed in both sidebar row menu and open DM header menu (`R-06`, `R-07`), cleared DM keeps existing sidebar sort position & activity timestamp (`R-02`), discard unsent in-memory composer draft on both Clear and Hide (`R-04`, `R-09`), and reopening a hidden DM via search or direct link restores it live across all active sessions of that user without switching their active open conversation (`R-03`, `R-04`).

### Edge Cases → Concrete Technical Decisions

| Edge Case (`spec.md`) | Technical Decision |
| --- | --- |
| Hiding currently open DM | Navigate `/` (`replace: true, state: null`) before/with cache removal + focus mobile list container (`R-09`) |
| Hiding DM with unread messages (`k > 0`) | `is_hidden = TRUE` leaves `last_read_seq` untouched; excluded from `Unread` filter; incoming message resurfaces at top with `k + 1`; search reopen preserves `k` unread + divider (`R-02`, `R-03`) |
| Clearing DM with unread messages | Advances `last_read_seq` to `max_seq`, sets `unread_count = 0`, increments `clearGeneration` to dismiss divider & `"Jump to latest"` (`R-02`, `R-04`) |
| Clearing empty or already-cleared DM | Idempotent monotonic update (`cleared_before_seq = max(prev, 0)`, `cleared_at = max(prev, now_utc)`) (`R-01`) |
| Hiding cleared DM then reopening via search | `get_or_create_dm` resets `is_hidden = FALSE` only; `(cleared_at, cleared_before_seq)` stays intact (`R-03`) |
| Combined sidebar search while DM is hidden | Excluded from `Conversations`; `NOT EXISTS (... AND cm.is_hidden = FALSE)` keeps partner discoverable in `People` (`R-03`) |
| Concurrent message around Clear or Hide | `SELECT ... FOR UPDATE` on `conversations` serializes Clear vs `send_message`; `create_message_and_touch_conversation` clamps `effective_created_at = max(created_at, now_utc, max_cm_cleared_at)` under the lock so post-clear commits always satisfy `(created_at, seq) > (cleared_at, cleared_before_seq)`; `send_message` resets `is_hidden = FALSE` (`R-01`, `R-03`) |
| Canceling Clear confirmation | Cancel / backdrop / `Escape` is a 100% no-op with zero API call and focus restoration (`R-06`) |
| Multi-device / multi-tab concurrency | `dm_hidden`, `dm_unhidden`, `dm_cleared` published strictly via `publish_to_user(current_user_id, ...)` (`R-04`) |
| Unsent composer draft on Clear or Hide | `useDraftStore.getState().clearDraft(id)` on local success and WS convergence (`R-04`, `R-09`) |
| Offline / network error on Hide or Clear | Honest English `role="alert"` rendered on both desktop and mobile (`ConversationPanel` + `ShellSidebar`); local state untouched (`R-06`) |
| Unauthorized / non-participant Hide or Clear | `get_current_user` (`401`) + participant check (`404 conversation_unavailable`, zero existence leakage) (`contracts/rest-api.md` §1) |
| Reload / sign-out / device switch durability | Persisted in PostgreSQL `conversation_members` (`data-model.md` §1.1) |
| Older-history pagination after Clear | `MessagingRepository.list_messages_page` always applies `(created_at, seq) > (cleared_at, cleared_before_seq)` even with stale `before` cursors (`R-01`, `R-08`) |
| `320px` overflow, `44x44px` targets, `Escape` | Flex row + `shrink-0 min-h-11 min-w-11` triggers, portal dialog focus trap, `Escape` `preventDefault/stopPropagation` + `isOverlayOpen` guard (`R-06`, `R-07`) |

## Project Structure

### Documentation (this feature)

```text
specs/005-dm-hide-and-clear/
├── spec.md                              # Source specification (untouched)
├── checklists/
│   └── requirements.md                  # Phase 1 checklist (untouched)
├── plan.md                              # This file (/speckit-plan output)
├── research.md                          # Phase 0 output (R-01 to R-09)
├── data-model.md                        # Phase 1 output (migration 0005, visibility rules, state machine)
├── quickstart.md                        # Phase 1 output (V-01 to V-08 validation guide)
└── contracts/                           # Phase 1 output
    ├── rest-api.md                      # Hide/Clear endpoints, 7 updated endpoints, rate limits
    ├── websocket-protocol.md            # dm_hidden, dm_unhidden, dm_cleared v:1 events
    └── ui-routes.md                     # Menus, ClearConversationDialog, errors, WCAG 2.2 AA
```

### Source Code (repository root — affected paths only)

```text
RealTimeChat/
├── backend/
│   ├── alembic/versions/
│   │   └── 0007_dm_hide_and_clear.py    # New migration (down_revision: 0006_read_state_temporal_check): is_hidden, cleared_at, cleared_before_seq, checks, partial index
│   ├── app/
│   │   ├── core/
│   │   │   └── rate_limit.py            # Add CONVERSATION_HIDE_USER_RULE & CONVERSATION_CLEAR_USER_RULE
│   │   └── modules/
│   │       ├── realtime/
│   │       │   └── domain/
│   │       │       └── events.py        # Add dm_hidden, dm_unhidden, dm_cleared event types & payloads
│   │       ├── conversations/
│   │       │   ├── domain/
│   │       │   │   └── entities.py      # Add is_hidden on ConversationSummary, unhidden on OpenDmResult, ParticipantVisibility, HideConversationResult, ClearConversationResult
│   │       │   ├── infrastructure/
│   │       │   │   ├── models.py        # Add is_hidden, cleared_at, cleared_before_seq + constraints & partial index
│   │       │   │   └── repository.py    # Hide/Clear mutations, is_hidden filtering, cutoff predicates, un-hide on get_or_create_dm, get_participant_visibility
│   │       │   ├── application/
│   │       │   │   └── service.py       # hide_conversation, clear_conversation, get_participant_visibility, dm_unhidden publish on open_or_create_dm
│   │       │   └── api/
│   │       │       ├── schemas.py       # Additive is_hidden on ConversationSummaryResponse; HideConversationResponse, ClearConversationResponse
│   │       │       └── router.py        # Add POST /{conversation_id}/hide & POST /{conversation_id}/clear; pass realtime_broker to open_or_create_dm
│   │       └── messaging/
│   │           ├── infrastructure/
│   │           │   └── repository.py    # Clamp effective_created_at under lock & un-hide hidden members in create_message_and_touch_conversation; apply_message_visibility_cutoff in list_messages_page
│   │           └── application/
│   │               └── service.py       # Use get_participant_visibility in list_messages
│   └── tests/
│       ├── unit/                        # Cutoff helper, new WS event serialization, rate-limit rules
│       └── integration/
│           └── test_dm_hide_and_clear.py # Hide/Clear isolation, cutoff + pagination, tie-breaking, search/direct-link/incoming un-hide, multi-tab WS, auth/404/429
└── frontend/
    ├── src/
    │   └── features/
    │       ├── realtime/
    │       │   ├── types.ts             # Add DmHiddenEvent, DmUnhiddenEvent, DmClearedEvent
    │       │   ├── control-store.ts     # Lightweight Zustand store (useRealtimeControlStore) for clearGenerationById & dm_hidden active-route convergence handler (keeps RealtimeProvider above <Outlet /> and WS alive on /settings)
    │       │   ├── event-handlers.ts    # Handle dm_hidden, dm_unhidden, dm_cleared cache updates, draft discard & control-store signals
    │       │   └── use-realtime-sync.ts # Dispatch parsed events through applyRealtimeServerEvent (zero prop drilling across <Outlet />)
    │       ├── conversations/
    │       │   ├── types.ts             # Additive is_hidden; HideConversationResponse, ClearConversationResponse
    │       │   ├── api.ts               # Add useHideConversation, useClearConversation, cache removal/clear helpers
    │       │   └── components/
    │       │       ├── ConversationActionMenu.tsx   # Zero-dependency WCAG 2.2 AA menu button (sidebar row & DM header)
    │       │       └── ClearConversationDialog.tsx  # Zero-dependency WCAG 2.2 AA portal alertdialog with focus trap
    │       └── shell/
    │           ├── AppShell.tsx         # Wire Hide/Clear actions, ClearConversationDialog, clearGenerationById, direct-link un-hide, overlay Escape guard, cross-viewport error notice
    │           └── components/
    │               ├── ShellSidebar.tsx # Non-nested flex DM row with ConversationActionMenu ("Hide chat")
    │               └── ConversationPanel.tsx # Optional header actionsMenu ("Hide chat", "Clear chat") & errorNotice slot
    └── tests/
        ├── unit/
        │   ├── conversation-action-menu.test.tsx
        │   ├── clear-conversation-dialog.test.tsx
        │   ├── realtime-hide-clear-events.test.ts
        │   └── app-shell-hide-clear.test.tsx
        └── e2e/
            └── dm-hide-and-clear.spec.ts # V-01..V-08 Playwright E2E journeys (desktop, mobile 320px, multi-tab)
```

**Structure Decision**: Extends the existing monorepo modular monolith cleanly across `conversations`, `messaging`, `realtime`, and `shell` without adding new top-level modules, new npm/Python dependencies, or speculative future-sprint code. Preserves the strictly acyclic backend dependency graph (`messaging -> conversations -> realtime -> accounts`).

## Complexity Tracking

No Constitution Check violations require justification. Zero new dependencies or speculative abstractions are introduced.
