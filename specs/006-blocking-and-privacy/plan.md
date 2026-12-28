# Implementation Plan: Blocking and Privacy

**Branch**: `006-blocking-and-privacy` | **Date**: 2026-12-27 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/006-blocking-and-privacy/spec.md` (covering `US-06`, `US-08`, and `US-09`, 10 SP, Sprint 4 part 2)

## Summary

`006-blocking-and-privacy` builds directly on `001-accounts-and-sessions`, `002-responsive-app-shell`, `003-direct-messages-and-text-core`, `004-realtime-sidebar-and-navigation`, and `005-dm-hide-and-clear` to deliver discreet WhatsApp-style blocking (`US-06`), direct unblocking with zero retroactive delivery (`US-09`), and a dedicated Account Settings -> Blocked users management section reflecting live display-name updates (`US-08`).

The backend introduces the cohesive `blocking` domain module explicitly designated in `.specify/memory/constitution.md` Principle V (`backend/app/modules/blocking/`), maintaining a strictly acyclic module graph (`messaging -> conversations -> blocking -> realtime -> accounts`). Alembic migration `0008_blocking_and_privacy.py` (`down_revision = "0007_dm_hide_and_clear"`) adds directional `user_blocks` (composite PK, no-self-block check, and targeted indexes), `messages.visible_only_to_user_id` (isolating blocked-period sends strictly to the sender forever without leaking to the blocker's feed, pagination, preview, unread count, or hidden state), and `conversation_members.last_isolated_message_at` (keeping the blocked user's own sidebar activity accurate without touching shared `conversations.last_message_at`). Three authenticated `/api/v1/blocks` endpoints (`GET`, idempotent `PUT`, idempotent `DELETE`) enforce strict ownership, self-block rejection, user-keyed rate limits, and acting-user-only `user_blocked`/`user_unblocked` `v: 1` WebSocket events, while `BlockingQueryPort` establishes the single authoritative source of truth for `messaging`, `conversations`, and downstream Sprints 5 (`007`), 6 (`008`), and 8 (`010`). The frontend adds a cohesive zero-dependency `features/blocking/` slice (`PartnerProfilePopover`, `BlockUserDialog`, `BlockedComposerNotice`, `BlockedUsersSection`) integrated cleanly into `ConversationPanel`, `AppShell`, and `SettingsPage` with WCAG 2.2 AA compliance, `Escape` overlay isolation, and 100% English UI copy.

## Technical Context

**Language/Version**: Backend Python 3.13+ (`uv`); Frontend TypeScript 5.7+ (`strict: true`, `noUncheckedIndexedAccess: true`) on Node.js 22 LTS (verified from `backend/pyproject.toml`, `frontend/package.json`)  
**Primary Dependencies** (zero additions):
- *Backend*: FastAPI, Pydantic v2, Uvicorn (single async worker), SQLAlchemy 2.0 async (`asyncpg`), Alembic, `pwdlib[argon2]`, `PyJWT`, `httpx`, `websockets`
- *Frontend*: React `19.0.0`, `react-dom` `19.0.0`, `react-router-dom` `7.2.0`, Vite `6.1.0`, Tailwind CSS `4.0.6` (`@tailwindcss/vite`), `@tanstack/react-query` `5.66.0`, `zustand` `5.0.3`, `lucide-react` `0.475.0`, `@radix-ui/react-label`, `@radix-ui/react-slot`, `class-variance-authority`, `clsx`, `tailwind-merge`  
**Storage**: PostgreSQL 17 (`postgres:17-alpine` locally/CI; Neon PostgreSQL Free Tier with PgBouncer transaction pooling in prod). Existing migrations on disk `0001`–`0006`, plus `0007_dm_hide_and_clear` planned in `005-dm-hide-and-clear`; new migration `0008_blocking_and_privacy.py` (`down_revision = "0007_dm_hide_and_clear"`) adds `user_blocks`, `messages.visible_only_to_user_id`, and `conversation_members.last_isolated_message_at`. Zero new browser `localStorage` keys.  
**Testing**:
- *Backend*: `ruff check`, `ruff format --check`, `mypy --strict app tests`, Alembic round-trip (`upgrade -> downgrade -> upgrade`), `pytest --cov=app` (`fail_under = 85`, unit + real PostgreSQL integration + WebSocket tests)
- *Frontend*: `ESLint`, `tsc --noEmit`, `Vitest` + React Testing Library + `jsdom` (`test:coverage`), `Playwright` E2E (Chromium)  
**Target Platform**: Render Free Tier Web Service (backend Linux container, 512 MB RAM, 0.1 shared CPU, single async worker) + Render Static Site (frontend SPA, viewports `320px` to wide desktop)  
**Project Type**: Full-stack web application monorepo (`backend/`, `frontend/`, `docker-compose.yml`)  
**Performance Goals**: O(log n) directional/bidirectional block checks via composite PK and `idx_user_blocks_blocked_user_id`; zero extra indexes on `messages`; instant acting-user multi-tab convergence via existing in-memory `RealtimeBroker.publish_to_user`; live `JOIN users` on `GET /api/v1/blocks` without denormalized drift  
**Constraints**:
- Strictly text-only: zero media, zero reporting/moderation controls, zero out-of-scope `007`/`008`/`010` UI features (`Constitution Principle I`)
- Zero new dependencies or external services (zero Radix dialog/popover packages added)
- Complete WhatsApp-style discretion (`INV-2`): `0` notifications, `0` block errors, `0` WS events, and `0` `is_blocked_by_partner` flags ever sent to the blocked user
- Zero leakage on isolated blocked sends (`INV-3`): `conversations.last_message_at` and blocker's `conversation_members` row (`is_hidden`, `last_read_seq`, `cleared_at`) remain 100% untouched; isolated messages stay permanently visible to sender and permanently invisible to blocker
- `InMemoryRateLimiter` user-keyed rules (`USER_BLOCK_USER_RULE`: `20/60s`, `USER_UNBLOCK_USER_RULE`: `20/60s`); `"/api/v1/blocks"` added to `_NO_STORE_PREFIXES`
- WCAG 2.2 AA (`>= 4.5:1` contrast, `>= 44x44px` primary touch targets, focus trap/restore, `Escape` overlay isolation, `002` mobile heading focus preserved, `0` horizontal overflow down to `320px`), 100% English UI; `.agents/skills/shadcn/SKILL.md` explicitly NOT applicable
- Full backward compatibility with `001`–`005` routes, schemas, and automated tests  
**Scale/Scope**: Sprint 4 part 2 (`006-blocking-and-privacy`) — 3 backlog stories (`US-06`, `US-08`, `US-09`, 10 SP), 25 functional requirements (`FR-001`–`FR-025`), 10 invariants (`INV-1`–`INV-10`), 8 success criteria (`SC-001`–`SC-008`), 1 Alembic migration (`0008`), 3 new REST endpoints (`/api/v1/blocks`), additive `is_blocked_by_me` on `ConversationSummaryResponse`, 2 new `v: 1` WebSocket events (`user_blocked`, `user_unblocked`), and `BlockingQueryPort` cross-sprint domain contract.

> **Environment Note (verified 2026-12-27)**: Active feature directory is `specs/006-blocking-and-privacy`. On disk, `001`–`004` are implemented (Alembic head `0006_read_state_temporal_check.py`) and `005-dm-hide-and-clear` is planned (`0007_dm_hide_and_clear.py`, landing before `006` implementation in Sprint 4 order). `.specify/extensions.yml` does not exist.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Pre-Design & Post-Design Gate Evaluation (`.specify/memory/constitution.md` v1.1.0)

| Principle | Pre-Design | Post-Design | Evidence / Notes |
| --- | --- | --- | --- |
| **I. Strict Text-Only Scope & Explicit Exclusions** | PASS | PASS | Zero media, zero reporting/flagging/moderation controls, zero block notes, zero out-of-scope `007`/`008`/`010` UI surfaces. Only discreet blocking, unblocking, lightweight partner profile popover, and Account Settings Blocked users list. |
| **II. Pure WhatsApp Message Anatomy & Accessible UI** | PASS | PASS | Blocker's composer completely replaced by `BlockedComposerNotice` with direct `Unblock` button; sidebar row visually unchanged (no `"Blocked"` badge); WCAG 2.2 AA (`44x44px`, `4.5:1`, focus trap/restore, `Escape` isolation, `002` mobile `<h1>` focus preserved, `320px` 0 overflow), 100% English copy; `.agents/skills/shadcn/SKILL.md` excluded. |
| **III. Authoritative Domain Invariants & Privacy Boundaries** | PASS | PASS | Server-enforced directional `user_blocks` (`ck_user_blocks_no_self_block`), 100% WhatsApp-style discretion (`0` events/errors/flags to blocked user), permanent sender-only visibility isolation (`messages.visible_only_to_user_id`), viewer-scoped activity timestamp (`conversation_members.last_isolated_message_at`), and authoritative `BlockingQueryPort` (`is_blocked_between`) for `007`/`008`/`010`. |
| **IV. Resource-Efficient Modern Stack (Render & Neon Free Tiers)** | PASS | PASS | Reuses exact existing Python 3.13 / FastAPI / SQLAlchemy async / React 19 / Vite / Tailwind v4 stack with zero new dependencies, zero Redis, zero extra indexes on `messages`, conservative indexes on `user_blocks`, and existing `InMemoryRealtimeBroker`. |
| **V. Modular Monolith & Clean Architectural Boundaries** | PASS | PASS | Introduces cohesive `backend/app/modules/blocking/` explicitly listed in Principle V, keeping the module DAG strictly acyclic (`messaging -> conversations -> blocking -> realtime -> accounts`). `BlockingQueryPort` serves a real cross-module and cross-sprint boundary (`006`/`007`/`008`/`010`). Frontend mirrors cleanly with `frontend/src/features/blocking/`. |
| **VI. Security, Cross-Origin Multi-Device Auth & Real Transactional Email** | PASS | PASS | Reuses `get_current_user` on all `/api/v1/blocks` endpoints, strict per-user ownership (`blocker_user_id == current_user.id`), `400 self_block_not_allowed`, neutral `404 user_unavailable`, `Cache-Control: no-store` on `/api/v1/blocks`, user-keyed neutral `429` rate limits (`20/60s`), and acting-user-only WS delivery. |
| **VII. Reliability, Multi-Device Consistency & Honest Offline Recovery** | PASS | PASS | Durable PostgreSQL persistence for blocks and isolated sends; real-time acting-user multi-tab/multi-device convergence (`user_blocked`, `user_unblocked`); honest English `role="alert"` errors on network/server failure without corrupting local state. |
| **VIII. Test-Backed Quality Gates & Spec-Driven Delivery** | PASS | PASS | Full existing CI gates (`ruff`, `mypy --strict`, Alembic round-trip, `pytest` with real PG + WS, `ESLint`, `tsc --noEmit`, `Vitest`, `Playwright E2E`). `V-01`–`V-09` in [quickstart.md](quickstart.md) cover all stories, negative auth paths, mutual blocking, `005` interop, and a11y. Zero unresolved ambiguities requiring `grill-me`. |

**Gate status**: **PASS (Pre-Design 8/8, Post-Design 8/8)**. No constitutional violations exist.

---

## Phase 0 & Phase 1 Artifacts

- **Phase 0 Research**: [research.md](research.md) — 7 decisions (`R-01`–`R-07`) in strict `Decision / Rationale / Alternatives considered` format resolving module placement, `user_blocks` schema & deterministic ordering (`A-002`), isolated blocked-DM sends & viewer-scoped activity timestamps, REST API & rate limits (`A-005`), acting-user-only WS convergence, zero-dependency WCAG 2.2 AA UI components, and lock-safe `005` interoperability.
- **Phase 1 Data Model**: [data-model.md](data-model.md) — Alembic migration `0008_blocking_and_privacy.py`, unified visibility & viewer-activity predicates, directional state machine, atomic send-under-block transaction, and backend/frontend state models.
- **Phase 1 Contracts**:
  - [contracts/rest-api.md](contracts/rest-api.md) — `/api/v1/blocks` (`GET`, `PUT`, `DELETE`), 9 updated/verified existing endpoints, `403 conversation_blocked`, and rate limits.
  - [contracts/websocket-protocol.md](contracts/websocket-protocol.md) — Acting-user-only `v: 1` events (`user_blocked`, `user_unblocked`) and `message_created` isolation rules.
  - [contracts/blocking-domain-port.md](contracts/blocking-domain-port.md) — `BlockingQueryPort` and `BlockPairState` contract for `messaging`, `conversations`, and downstream `007`/`008`/`010` closures.
  - [contracts/ui-routes.md](contracts/ui-routes.md) — DM header partner trigger & menu, `PartnerProfilePopover`, `BlockUserDialog`, `BlockedComposerNotice`, `BlockedUsersSection`, WCAG 2.2 AA & `001`–`005` compatibility.
- **Phase 1 Validation Guide**: [quickstart.md](quickstart.md) — Setup, CI parity commands, and `V-01`–`V-09` E2E validation scenarios mapped to `US` and `SC`.

---

## Full Requirement, Invariant, Success Criteria, Clarification & Edge-Case Traceability

### User Stories (`US-06`, `US-08`, `US-09`) → Design Map

- **`US-06` (Block another user discreetly, P1, 5 SP)** → `R-01`–`R-07`, `data-model.md` §1–§3, `contracts/rest-api.md` §1.2/§2, `contracts/websocket-protocol.md` §2.1/§3, `contracts/blocking-domain-port.md`, `contracts/ui-routes.md` §1–§4, `quickstart.md` `V-01`, `V-02`, `V-05`–`V-09`
- **`US-09` (Unblock a previously blocked user, P2, 3 SP)** → `R-01`–`R-06`, `data-model.md` §3, `contracts/rest-api.md` §1.3/§2, `contracts/websocket-protocol.md` §2.2, `contracts/blocking-domain-port.md`, `contracts/ui-routes.md` §1–§5, `quickstart.md` `V-02`, `V-03`, `V-05`, `V-07`, `V-08`
- **`US-08` (View and manage the blocked users list, P3, 2 SP)** → `R-02`, `R-04`–`R-06`, `data-model.md` §1.1/§2.3, `contracts/rest-api.md` §1.1/§1.3, `contracts/websocket-protocol.md` §2, `contracts/ui-routes.md` §5, `quickstart.md` `V-04`, `V-07`, `V-09`

### Functional Requirements (`FR-001`–`FR-025`) → Plan / Artifact Map

| FR | Summary | Design Location |
| --- | --- | --- |
| `FR-001` | Active authenticated session & strict per-user block-list ownership | `R-04`, `contracts/rest-api.md` §1 |
| `FR-002` | Authoritative server rejection of self-blocking & non-existent target user | `R-02`, `R-04`, `data-model.md` §1.1, `contracts/rest-api.md` §1.2 |
| `FR-003` | Complete discretion (0 notifications, 0 errors, 0 WS events to blocked user) | `R-03`, `R-05`, `contracts/rest-api.md` §1–§2, `contracts/websocket-protocol.md` §1/§3 |
| `FR-004` | Block entry points: DM header menu + partner profile popover (header identity trigger + `"View profile"`) | `R-06`, `contracts/ui-routes.md` §1–§2 |
| `FR-005` | Concise Block confirmation modal; Cancel/backdrop/`Escape` 100% no-op preserving draft | `R-06`, `contracts/ui-routes.md` §3 |
| `FR-006` | Confirm Block persists, discards draft, completely replaces composer with notice + Unblock, keeps sidebar unchanged & unread untouched, rejects blocker sends (`403`) | `R-03`, `R-06`, `data-model.md` §3, `contracts/rest-api.md` §2, `contracts/ui-routes.md` §4 |
| `FR-007` | Blocked user sends reveal 0 error, persist isolated strictly to sender (`visible_only_to_user_id`), stay visible to sender after unblock, never reach blocker | `R-03`, `data-model.md` §1.2–§1.3/§2/§3.2, `contracts/rest-api.md` §2, `contracts/websocket-protocol.md` §3 |
| `FR-008` | Pre-block DM history preserved for both participants while blocked | `R-03`, `data-model.md` §2.1/§3.1 |
| `FR-009` | Clean `005` Hide/Clear interop; blocked sends never resurface blocker's hidden DM | `R-03`, `R-07`, `data-model.md` §2.2/§3.2, `contracts/rest-api.md` §2 |
| `FR-010` | Symmetric mutual blocking & asymmetric unblock with zero leakage | `R-02`, `R-03`, `data-model.md` §1.1/§3.1–§3.2 |
| `FR-011` | Authoritative `is_blocked_between(A, B)` port governing `007`, `008`, `010` closures | `R-01`, `contracts/blocking-domain-port.md` |
| `FR-012` | Idempotent repeated Block requests (no duplicate records or list entries) | `R-02`, `R-04`, `data-model.md` §1.1/§3.1, `contracts/rest-api.md` §1.2 |
| `FR-013` | Direct Unblock (no confirmation modal) from blocked notice, DM header/profile popover, and Account Settings | `R-06`, `contracts/ui-routes.md` §1–§5 |
| `FR-014` | Unblock removes from list, restores composer & normal messaging/indicator/group eligibility without notifying partner | `R-04`, `R-05`, `data-model.md` §3.1, `contracts/rest-api.md` §1.3, `contracts/blocking-domain-port.md` |
| `FR-015` | Zero retroactive delivery of blocked-period attempts after unblock; sender retains own feed | `R-03`, `data-model.md` §1.2/§2.1/§3.1 |
| `FR-016` | Pre-block DM history preserved intact after unblock | `R-03`, `data-model.md` §3.1 |
| `FR-017` | Idempotent repeated Unblock requests (no error when not blocked) | `R-04`, `data-model.md` §3.1, `contracts/rest-api.md` §1.3 |
| `FR-018` | Account Settings -> Blocked users section with live `display_name`, immutable `@username`, direct Unblock | `R-02`, `R-06`, `data-model.md` §2.3, `contracts/rest-api.md` §1.1, `contracts/ui-routes.md` §5 |
| `FR-019` | Clear, friendly English empty state when 0 users are blocked | `R-06`, `contracts/ui-routes.md` §5 |
| `FR-020` | Live `US-04` display-name updates reflected in Blocked users list, DM header, and profile popover | `R-02`, `R-06`, `data-model.md` §2.3, `contracts/ui-routes.md` §2/§5 |
| `FR-021` | Durable persistence of blocks, unblocks, and visibility isolation across reloads/sign-out/devices | `data-model.md` §1 (`user_blocks`, `messages`, `conversation_members`) |
| `FR-022` | Real-time multi-device/multi-tab convergence for acting user only (`0` events to blocked user) | `R-05`, `contracts/websocket-protocol.md` §1–§2 |
| `FR-023` | Honest English error notice on offline/network/server failure preserving consistent local state | `R-06`, `contracts/ui-routes.md` §3/§5 |
| `FR-024` | Observable rate limiting (`20/60s`) on Block and Unblock with neutral retry-later notice | `R-04`, `contracts/rest-api.md` §3 |
| `FR-025` | `001`–`005` integration, WCAG 2.2 AA (`44x44px`, `4.5:1`, focus trap/restore, `Escape`, `320px` 0 overflow), 100% English, 0 prohibited controls | `R-06`, `contracts/ui-routes.md` §1–§6 |

### Invariants (`INV-1`–`INV-10`), Success Criteria (`SC-001`–`SC-008`), Clarifications & Edge Cases

- `INV-1` → `R-02`, `R-04`, `contracts/rest-api.md` §1 · `INV-2` → `R-03`, `R-05`, `contracts/websocket-protocol.md` §1/§3 · `INV-3` → `R-03`, `R-06`, `data-model.md` §1.2–§1.3/§2 · `INV-4` → `R-02`, `R-03`, `data-model.md` §3.1–§3.2 · `INV-5` → `R-03`, `R-07`, `data-model.md` §2/§3 · `INV-6` → `R-02`, `R-04`, `data-model.md` §2.3 · `INV-7` → `R-01`, `contracts/blocking-domain-port.md` · `INV-8` → `R-06`, `contracts/ui-routes.md` §1–§5 · `INV-9` → `R-05`, `contracts/websocket-protocol.md` §2 · `INV-10` → `R-04`, `R-06`, `contracts/ui-routes.md` §3–§6.
- `SC-001`–`SC-008` → Directly verified by `V-01`–`V-09` in [quickstart.md](quickstart.md).
- **Clarifications (Session 2026-12-27)**: All 5 Q&As and the repository-evidence note are incorporated verbatim: live `display_name` lookup (`R-02`), complete composer replacement (`R-06`, `contracts/ui-routes.md` §4), blocked-period messages permanently visible in sender's feed (`R-03`), blocker's sidebar row visually unchanged with no `"Blocked"` badge (`R-06`), pre-block unread state preserved untouched (`R-03`, `data-model.md` §3.1), and accessible DM header partner identity trigger + `"View profile"` + direct `"Block"`/`"Unblock"` menu items (`R-06`, `contracts/ui-routes.md` §1).
- **Edge Cases**: All 14 edge cases in `spec.md` map directly to concrete mechanisms (mutual block & asymmetric unblock `R-02`/`R-03`; multi-send blocked period + unblock `R-03`; `005` Hide/Clear interop & zero resurfacing `R-03`/`R-07`; idempotent repeat Block/Unblock `R-02`/`R-04`; self-block `400` + DB check `R-02`/`R-04`; modal cancel no-op & draft discard `R-06`; acting-user-only multi-tab convergence `R-05`; unread pre-block preservation `R-03`; live `US-04` display-name updates `R-02`; empty Blocked users state `R-06`; offline/network honest error `R-06`; unauthorized/non-existent `401`/`404` `R-04`; `320px` + `44x44px` + `Escape` overlay isolation + `002` mobile heading focus `R-06`).

## Project Structure

### Documentation (this feature)

```text
specs/006-blocking-and-privacy/
├── spec.md                              # Source specification (untouched)
├── checklists/
│   └── requirements.md                  # Phase 1 checklist (untouched)
├── plan.md                              # This file (/speckit-plan output)
├── research.md                          # Phase 0 output (R-01 to R-07)
├── data-model.md                        # Phase 1 output (migration 0008, predicates, state machine)
├── quickstart.md                        # Phase 1 output (V-01 to V-09 validation guide)
└── contracts/                           # Phase 1 output
    ├── rest-api.md                      # /api/v1/blocks & 9 existing endpoint deltas
    ├── websocket-protocol.md            # user_blocked, user_unblocked & isolated message_created
    ├── blocking-domain-port.md          # BlockingQueryPort for messaging, conversations & 007/008/010
    └── ui-routes.md                     # Profile popover, Block dialog, Blocked notice, Settings section
```

### Source Code (repository root — affected paths only)

```text
RealTimeChat/
├── backend/
│   ├── alembic/
│   │   ├── env.py                       # Import blocking ORM model (UserBlockModel)
│   │   └── versions/
│   │       └── 0008_blocking_and_privacy.py # New migration (down_revision: 0007_dm_hide_and_clear)
│   ├── app/
│   │   ├── main.py                      # Mount blocking_router; add "/api/v1/blocks" to _NO_STORE_PREFIXES
│   │   ├── core/
│   │   │   └── rate_limit.py            # Add USER_BLOCK_USER_RULE & USER_UNBLOCK_USER_RULE
│   │   └── modules/
│   │       ├── blocking/                # New cohesive domain module (Constitution Principle V)
│   │       │   ├── domain/
│   │       │   │   ├── entities.py      # BlockedUserEntry, BlockActionResult, UnblockActionResult, BlockPairState
│   │       │   │   ├── errors.py        # SelfBlockNotAllowedError (400), UserUnavailableError (404), ConversationBlockedError (403)
│   │       │   │   └── ports.py         # BlockingQueryPort protocol
│   │       │   ├── infrastructure/
│   │       │   │   ├── models.py        # UserBlockModel (user_blocks)
│   │       │   │   └── repository.py    # Idempotent block/unblock, live JOIN users list, directional/bidirectional queries
│   │       │   ├── application/
│   │       │   │   └── service.py       # BlockingService (implements BlockingQueryPort + user_blocked/user_unblocked WS publish)
│   │       │   └── api/
│   │       │       ├── schemas.py       # BlockedUserEntryResponse, BlockedUsersListResponse, BlockUserResponse, UnblockUserResponse
│   │       │       └── router.py        # GET /api/v1/blocks, PUT /api/v1/blocks/{user_id}, DELETE /api/v1/blocks/{user_id}
│   │       ├── realtime/
│   │       │   └── domain/
│   │       │       └── events.py        # Add user_blocked, user_unblocked event types & payloads; additive is_blocked_by_me on ConversationSnapshotPayload
│   │       ├── conversations/
│   │       │   ├── domain/entities.py   # Additive is_blocked_by_me: bool = False on ConversationSummary
│   │       │   ├── infrastructure/
│   │       │   │   ├── models.py        # Add last_isolated_message_at + check on ConversationMemberModel
│   │       │   │   └── repository.py    # Viewer-scoped visibility & activity predicates, is_blocked_by_me EXISTS, filtered max_seq in mark_read & clear
│   │       │   ├── application/
│   │       │   │   └── service.py       # Pass is_blocked_by_me=summary.is_blocked_by_me in dm_unhidden ConversationSnapshotPayload
│   │       │   └── api/schemas.py       # Additive is_blocked_by_me: bool = False on ConversationSummaryResponse
│   │       └── messaging/
│   │           ├── infrastructure/
│   │           │   ├── models.py        # Add visible_only_to_user_id + check on MessageModel
│   │           │   └── repository.py    # Lock-safe block-state check (403 vs isolated send), viewer-scoped visibility filter in list_messages_page
│   │           └── application/
│   │               └── service.py       # Enforce block state on send_message; publish isolated message_created strictly to sender
│   └── tests/
│       ├── conftest.py                  # Add user_blocks to TRUNCATE
│       ├── unit/                        # BlockPairState, error mappings, WS event payloads, rate limits
│       └── integration/
│           └── test_blocking_and_privacy.py # Discreet block/unblock, isolated sends, zero retroactive delivery, mutual block, 005 interop, live rename, WS isolation, auth/400/403/404/429, BlockingQueryPort
└── frontend/
    ├── src/
    │   └── features/
    │       ├── blocking/                # New cohesive frontend slice
    │       │   ├── types.ts             # BlockedUserEntry, BlockedUsersListResponse, BlockUserResponse, UnblockUserResponse
    │       │   ├── api.ts               # useBlockedUsersQuery, useBlockUser, useUnblockUser & shared cache helpers
    │       │   └── components/
    │       │       ├── PartnerProfilePopover.tsx # Lightweight accessible partner profile dialog/sheet
    │       │       ├── BlockUserDialog.tsx       # Zero-dependency WCAG 2.2 AA portal alertdialog with focus trap
    │       │       ├── BlockedComposerNotice.tsx # Full composer replacement with direct Unblock button
    │       │       └── BlockedUsersSection.tsx   # Account Settings -> Blocked users list & empty state
    │       ├── accounts/
    │       │   └── pages/
    │       │       └── SettingsPage.tsx # Mount <BlockedUsersSection /> below profile card (existing form untouched)
    │       ├── realtime/
    │       │   ├── types.ts             # Add UserBlockedEvent, UserUnblockedEvent; additive is_blocked_by_me
    │       │   ├── event-handlers.ts    # Handle user_blocked (cache + draft discard) and user_unblocked; copy is_blocked_by_me in toCachedSummary
    │       │   └── use-realtime-sync.ts # Invalidate BLOCKS_QUERY_KEY (["blocks"]) on WS reconnect alongside CONVERSATIONS_QUERY_KEY
    │       ├── conversations/
    │       │   ├── types.ts             # Additive is_blocked_by_me?: boolean
    │       │   └── api.ts               # Map partnerId: dto.partner.id and isBlockedByMe: dto.is_blocked_by_me ?? false in toConversationSummary
    │       └── shell/
    │           ├── conversation-data.tsx # Additive partnerId?: string and isBlockedByMe?: boolean
    │           ├── AppShell.tsx         # Wire PartnerProfilePopover, BlockUserDialog, BlockedComposerNotice, direct Unblock, Escape overlay guard
    │           └── components/
    │               └── ConversationPanel.tsx # Accessible partner identity trigger inside <h1> + header menu items ("View profile", "Block"/"Unblock")
    └── tests/
        ├── unit/
        │   ├── blocked-users-section.test.tsx
        │   ├── block-user-dialog.test.tsx
        │   ├── partner-profile-popover.test.tsx
        │   ├── blocked-composer-notice.test.tsx
        │   └── realtime-blocking-events.test.ts
        └── e2e/
            └── blocking-and-privacy.spec.ts # V-01..V-09 Playwright E2E journeys
```

**Structure Decision**: Introduces the `blocking` domain module on both backend (`backend/app/modules/blocking/`) and frontend (`frontend/src/features/blocking/`) in exact compliance with Constitution Principle V, preserving the strictly acyclic backend DAG (`messaging -> conversations -> blocking -> realtime -> accounts`), zero new dependencies, zero external services, and 100% backward compatibility with `001`–`005`.

## Complexity Tracking

No Constitution Check violations require justification. `BlockingQueryPort` (`contracts/blocking-domain-port.md`) directly satisfies Constitution Principles III and V across `006`, `007`, `008`, and `010`.
