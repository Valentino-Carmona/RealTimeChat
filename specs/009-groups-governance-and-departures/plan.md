# Implementation Plan: Groups Governance and Departures

**Branch**: `009-groups-governance-and-departures` | **Date**: 2026-12-29 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/009-groups-governance-and-departures/spec.md` (covering `US-18`, `US-19`, `US-20`, and `US-21`, 16 SP, Sprint 7)

## Summary

`009-groups-governance-and-departures` completes the full WhatsApp-style group lifecycle on top of `001`–`008`: Admin-only member removal including removing other Admins and 1-member open-group continuity (`US-18`), Admin promotion, demotion, and sole-Admin self-demotion protection (`US-19`), voluntary departure with deterministic longest-standing automatic Admin succession and 0-member clean exit (`US-20`), and read-only departed views with frozen pre-departure metadata, sidebar removal, and exact multi-interval re-addition visibility boundaries (`US-21`).

The backend extends the existing FastAPI modular monolith (`conversations`, `messaging`, `realtime`, keeping the strictly acyclic DAG `messaging -> conversations -> blocking -> realtime -> accounts`) via Alembic migration `0012_groups_governance_and_departures.py` (`down_revision = "0011_groups_creation_membership"`). It adds `group_membership_intervals` (modeling arbitrary leave/re-join cycles with zero absence-gap or discarded-history leakage across feed, pagination, quoted previews, and `US-34` search), extends `conversation_members` with `joined_order_seq` (deterministic succession tie-breaking), `departed_group_name_snapshot`, `departed_last_activity_at`, and `sidebar_removed_at`, and tightens `messages` system-notice constraints for `member_removed`, `member_left`, `member_promoted`, and `member_demoted`. Four new authenticated endpoints (`DELETE .../members/{uid}`, `PATCH .../members/{uid}/role`, `POST .../leave`, `POST .../remove-from-sidebar`) serialize concurrent governance mutations under the `conversations` row lock, enforce user-keyed rate limits, and publish active-vs-departed-scoped `v: 1` WebSocket events (`group_updated`, `group_sidebar_removed`, and re-addition `group_members_added`) guaranteeing `0` post-departure live updates. The frontend extends `features/conversations/`, `features/realtime/`, and `features/shell/` with zero-dependency WCAG 2.2 AA components (`GroupMemberActionMenu`, `GroupConfirmDialog`, `DepartedGroupComposerNotice`) while preserving 100% backward compatibility with `001`–`008`.

## Technical Context

**Language/Version**: Backend Python 3.13+ (`uv`); Frontend TypeScript 5.7+ (`strict: true`, `noUncheckedIndexedAccess: true`) on Node.js 22 LTS (verified from `backend/pyproject.toml`, `frontend/package.json`)  
**Primary Dependencies** (zero additions):
- *Backend*: FastAPI, Pydantic v2, Uvicorn (single async worker), SQLAlchemy 2.0 async (`asyncpg`), Alembic, `pwdlib[argon2]`, `PyJWT`, `httpx`, `websockets`
- *Frontend*: React `19.0.0`, `react-dom` `19.0.0`, `react-router-dom` `7.2.0`, Vite `6.1.0`, Tailwind CSS `4.0.6` (`@tailwindcss/vite`), `@tanstack/react-query` `5.66.0`, `zustand` `5.0.3`, `lucide-react` `0.475.0`, `@radix-ui/react-label`, `@radix-ui/react-slot`, `class-variance-authority`, `clsx`, `tailwind-merge`  
**Storage**: PostgreSQL 17 (`postgres:17-alpine` locally/CI; Neon PostgreSQL Free Tier with PgBouncer transaction pooling in prod). Existing migrations on disk `0001`–`0011` (head: `0011_groups_creation_membership`); new migration `0012_groups_governance_and_departures.py` adds `group_membership_intervals`, extends `conversation_members`, and updates `ck_messages_system_notice_target`. Zero new browser `localStorage` keys.  
**Testing**:
- *Backend*: `ruff check`, `ruff format --check`, `mypy --strict app tests`, Alembic round-trip (`upgrade -> downgrade -> upgrade`), `pytest --cov=app` (`fail_under = 85`, unit + real PostgreSQL integration + WebSocket tests)
- *Frontend*: `ESLint`, `tsc --noEmit`, `Vitest` + React Testing Library + `jsdom` (`test:coverage`), `Playwright` E2E (Chromium)  
**Target Platform**: Render Free Tier Web Service (backend Linux container, 512 MB RAM, 0.1 shared CPU, single async worker) + Render Static Site (frontend SPA, viewports `320px` to wide desktop)  
**Project Type**: Full-stack web application monorepo (`backend/`, `frontend/`, `docker-compose.yml`)  
**Performance Goals**: Partial index `idx_gmi_conv_user_visible` (`WHERE is_discarded = FALSE`) keeps multi-interval `EXISTS` checks O(log n) for feed, search, quotes, sidebar preview, and unread calculations; single `conversations` row lock serializes governance races without deadlocks; surgical TanStack Query cache reconciliation on `group_updated` and `group_sidebar_removed`  
**Constraints**:
- Strictly text-only: zero media, zero moderation/reporting dashboards, zero out-of-scope Sprint 8/9 presence/receipts/offline-queue UI (`Constitution Principle I`)
- Zero new dependencies or external services
- Authoritative server-side enforcement: `|ActiveMembers(G)| >= 1 => |ActiveAdmins(G)| >= 1` under concurrency (`R-03`), deterministic longest-standing succession (`joined_at, joined_order_seq, user_id`), `0` post-departure live updates (`R-06`), frozen departed group name & activity snapshot (`R-02`), preserved pre-departure `unread_count` (`R-02`), multi-interval visibility with `0%` absence-gap or discarded-history leakage (`R-01`)
- `InMemoryRateLimiter` user-keyed rules (`GROUP_MEMBER_REMOVE_USER_RULE`: `20/60s`, `GROUP_MEMBER_ROLE_USER_RULE`: `20/60s`, `GROUP_LEAVE_USER_RULE`: `15/60s`, `GROUP_SIDEBAR_REMOVE_USER_RULE`: `20/60s`); `Cache-Control: no-store` already active on `/api/v1/conversations*`
- WCAG 2.2 AA (`>= 4.5:1` contrast, `>= 44x44px` primary touch targets, focus trap/restore in `GroupConfirmDialog`, `Escape` overlay isolation without deselecting active conversation, `0` horizontal overflow down to `320px`), 100% English UI preserving exact literals (`"Admin"`, `"Regular Member"`, `"Groups"`, `"Edited"`, `"This message was deleted"`); `.agents/skills/shadcn/SKILL.md` explicitly NOT applicable
- Full backward compatibility with `001`–`008` routes, DM schemas, and automated tests  
**Scale/Scope**: Sprint 7 (`009-groups-governance-and-departures`) — 4 backlog stories (`US-18`, `US-19`, `US-20`, `US-21`, 16 SP), 23 functional requirements (`FR-001`–`FR-023`), 9 invariants (`INV-1`–`INV-9`), 6 success criteria (`SC-001`–`SC-006`), 1 Alembic migration (`0012`), 4 new REST endpoints (+ backward-compatible deltas on 9 existing endpoints), 1 new `v: 1` WS event (`group_sidebar_removed`) + extended `group_updated` and `group_members_added`.

> **Environment Note (verified 2026-12-29)**: Active branch is `009-groups-governance-and-departures`. On disk, `001`–`008` are implemented across `backend/app/modules/{accounts,blocking,conversations,messaging,realtime}` and `frontend/src/features/{accounts,blocking,conversations,messaging,realtime,shell}` with Alembic head `0011_groups_creation_and_membership.py` (`0011_groups_creation_membership`). `.specify/extensions.yml` does not exist.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Pre-Design & Post-Design Gate Evaluation (`.specify/memory/constitution.md` v1.1.0)

| Principle | Pre-Design | Post-Design | Evidence / Notes |
| --- | --- | --- | --- |
| **I. Strict Text-Only Scope & Explicit Exclusions** | PASS | PASS | Zero media, zero platform-wide moderation/reporting dashboards, zero prohibited controls, zero out-of-scope Sprint 8/9 presence/receipts/offline UI. Strictly text-only group governance, departures, and read-only views. |
| **II. Pure WhatsApp Message Anatomy & Accessible UI** | PASS | PASS | Centered chronological system notices (`member_removed`, `member_left`, `member_promoted`, `member_demoted`), read-only departed banner replacing composer, static non-interactive frozen header title without member count while departed, `"Leave group"` exclusively in `GroupDetailsDrawer`, `"Remove from sidebar"` in both banner and departed sidebar row menu, WCAG 2.2 AA (`44x44px`, `4.5:1`, focus trap/restore, `Escape` isolation, `320px` 0 overflow), 100% English literals; `.agents/skills/shadcn/SKILL.md` excluded. |
| **III. Authoritative Domain Invariants & Privacy Boundaries** | PASS | PASS | Server-enforced UTC timestamps, `Admin`-only removal/promote/demote (`403 group_admin_required`), sole-Admin self-demotion guard (`409 group_last_admin_cannot_demote`), row-locked concurrency preserving `|ActiveMembers| >= 1 => |ActiveAdmins| >= 1` (`R-03`), deterministic longest-standing succession (`joined_at, joined_order_seq, user_id`), 1-member open / 0-member departed continuity, multi-interval `group_membership_intervals` guaranteeing `0%` absence-gap & discarded-history leakage across feed/pagination/quotes/search (`R-01`), frozen departed name & activity (`R-02`), uniform `404 conversation_unavailable` (`existence_leakage == 0`). |
| **IV. Resource-Efficient Modern Stack (Render & Neon Free Tiers)** | PASS | PASS | Exact existing stack with zero new dependencies, zero Redis, conservative partial indexes (`uq_gmi_one_open_interval`, `idx_gmi_conv_user_visible`), and existing `InMemoryRealtimeBroker`. |
| **V. Modular Monolith & Clean Architectural Boundaries** | PASS | PASS | Extends existing `conversations`, `messaging`, `realtime`, and `shell` slices maintaining strictly acyclic backend DAG (`messaging -> conversations -> blocking -> realtime -> accounts`). Zero new top-level modules or speculative abstractions. |
| **VI. Security, Cross-Origin Multi-Device Auth & Real Transactional Email** | PASS | PASS | Reuses `get_current_user` on all endpoints, `Cache-Control: no-store` on `/api/v1/conversations*`, user-keyed neutral `429` rate limits (`R-07`), active-vs-departed WS scoping (`0` post-departure events to departed users), and structured JSON logs omitting private message bodies. |
| **VII. Reliability, Multi-Device Consistency & Honest Offline Recovery** | PASS | PASS | Permanent PostgreSQL persistence for roles, departures, frozen snapshots, sidebar removals, and visibility intervals; real-time multi-tab/multi-device convergence via `group_updated`, `group_sidebar_removed`, and `group_members_added` (`R-06`); honest English `role="alert"` errors preserving local state (`FR-022`). |
| **VIII. Test-Backed Quality Gates & Spec-Driven Delivery** | PASS | PASS | Full existing CI gates (`ruff`, `mypy --strict`, Alembic round-trip, `pytest` with real PG + WS, `ESLint`, `tsc --noEmit`, `Vitest`, `Playwright E2E`). `V-01`–`V-09` in [quickstart.md](quickstart.md) cover all stories, concurrency races, multi-cycle re-join boundaries, negative auth paths, and a11y. Zero unresolved doubts requiring `grill-me`. |

**Gate status**: **PASS (Pre-Design 8/8, Post-Design 8/8)**. No constitutional violations exist.

---

## Phase 0 & Phase 1 Artifacts

- **Phase 0 Research**: [research.md](research.md) — 8 decisions (`R-01`–`R-08`) in strict `Decision / Rationale / Alternatives considered` format resolving multi-interval visibility (`group_membership_intervals`), frozen departed metadata & preserved unread count, deterministic succession & row-locked concurrency, live `US-04` system notice formatting, REST surface & error semantics, `v: 1` WS events & departed cutoff, rate limits (`A-003`), and zero-dependency WCAG 2.2 AA UI surfaces.
- **Phase 1 Data Model**: [data-model.md](data-model.md) — Alembic migration `0012_groups_governance_and_departures.py`, `group_membership_intervals`, `conversation_members` extensions, unified visibility/unread/search SQL predicates, membership state machine, atomic transactions (`remove_group_member`, `update_group_member_role`, `leave_group`, `remove_departed_group_from_sidebar`, updated `add_group_members`), and backend/frontend models.
- **Phase 1 Contracts**:
  - [contracts/rest-api.md](contracts/rest-api.md) — 4 new endpoints (`DELETE .../members/{uid}`, `PATCH .../members/{uid}/role`, `POST .../leave`, `POST .../remove-from-sidebar`), backward-compatible deltas on 9 existing endpoints, error codes, and rate limits.
  - [contracts/websocket-protocol.md](contracts/websocket-protocol.md) — Extended `group_updated` (`member_removed`, `member_left`, `role_promoted`, `role_demoted`), new `group_sidebar_removed`, re-addition `group_members_added`, and client cache reconciliation.
  - [contracts/ui-routes.md](contracts/ui-routes.md) — `GroupMemberActionMenu`, `GroupConfirmDialog`, `DepartedGroupComposerNotice`, frozen departed header/sidebar behavior, `"Leave group"` & `"Remove from sidebar"` placements, and WCAG 2.2 AA rules.
- **Phase 1 Validation Guide**: [quickstart.md](quickstart.md) — Prerequisites, migration/CI commands, and `V-01`–`V-09` end-to-end validation scenarios mapped to `US` and `SC`.

---

## Full Requirement, Invariant, Success Criteria, Clarification & Edge-Case Traceability

### User Stories (`US-18`–`US-21`) → Design Map

- **`US-18` (Remove members from a group, P1, 3 SP)** → `R-02`–`R-08`, `data-model.md` §1/§3.2, `contracts/rest-api.md` §1.1, `contracts/websocket-protocol.md` §2.1, `contracts/ui-routes.md` §1–§2, `quickstart.md` `V-01`, `V-08`
- **`US-20` (Leave a group voluntarily and transfer Admin automatically, P1, 5 SP)** → `R-02`–`R-08`, `data-model.md` §1/§2.4/§3.4, `contracts/rest-api.md` §1.3, `contracts/websocket-protocol.md` §2.1, `contracts/ui-routes.md` §1.2/§2, `quickstart.md` `V-03`, `V-04`, `V-08`
- **`US-19` (Promote and demote group Admins, P2, 3 SP)** → `R-03`–`R-08`, `data-model.md` §1/§3.3, `contracts/rest-api.md` §1.2, `contracts/websocket-protocol.md` §2.1, `contracts/ui-routes.md` §1.1, `quickstart.md` `V-02`, `V-08`
- **`US-21` (View a departed group in read-only mode and handle re-addition, P2, 5 SP)** → `R-01`, `R-02`, `R-05`–`R-08`, `data-model.md` §1–§2/§3.5–§3.6, `contracts/rest-api.md` §1.4/§2, `contracts/websocket-protocol.md` §2.2–§2.3, `contracts/ui-routes.md` §2–§3, `quickstart.md` `V-05`, `V-06`, `V-07`

### Functional Requirements (`FR-001`–`FR-023`) → Plan / Artifact Map

| FR | Summary | Design Location |
| --- | --- | --- |
| `FR-001` | Active session & active-vs-departed authorization; uniform `404 conversation_unavailable` (`existence_leakage == 0`) | `R-05`, `data-model.md` §2.3, `contracts/rest-api.md` §1–§2 |
| `FR-002` | Remove-member control strictly for active `Admin`s (excluding self); hidden & `403 group_admin_required` for others | `R-05`, `R-08`, `contracts/rest-api.md` §1.1, `contracts/ui-routes.md` §1.1 |
| `FR-003` | Explicit confirmation dialog before removing member; cancel/dismiss is 100% no-op | `R-08`, `contracts/ui-routes.md` §2 |
| `FR-004` | Confirmed removal: immediate active removal, `member_removed` notice, live active updates, immediate read-only transition & cutoff for removed user | `R-01`, `R-02`, `R-04`, `R-06`, `data-model.md` §3.2, `contracts/websocket-protocol.md` §2.1 |
| `FR-005` | Removing second-to-last member leaves valid open 1-member group with sole `Admin` | `R-03`, `data-model.md` §3.2, `quickstart.md` `V-01` |
| `FR-006` | Promote/demote & own-row self-demotion controls strictly for active `Admin`s, executing directly without modal; refused (`403`) for others | `R-05`, `R-08`, `contracts/rest-api.md` §1.2, `contracts/ui-routes.md` §1.1 |
| `FR-007` | Promote `Regular Member` -> `Admin`: coexist, `member_promoted` notice, live details & immediate `Admin` controls | `R-04`, `R-06`, `data-model.md` §3.3, `contracts/websocket-protocol.md` §2.1 |
| `FR-008` | Demote other `Admin` (or self when `>= 2` Admins): immediate `Regular Member`, lose `Admin` controls live, `member_demoted` notice | `R-04`, `R-06`, `data-model.md` §3.3, `contracts/websocket-protocol.md` §2.1 |
| `FR-009` | Sole remaining `Admin` self-demotion prevented in UI & server (`409 group_last_admin_cannot_demote`) with clear explanation | `R-03`, `R-05`, `R-08`, `contracts/rest-api.md` §1.2, `contracts/ui-routes.md` §1.1 |
| `FR-010` | `"Leave group"` placed exclusively in `GroupDetailsDrawer` for all active members with mandatory confirmation | `R-08`, `contracts/ui-routes.md` §1.2/§2 |
| `FR-011` | `Regular Member` confirmed leave: `member_left` notice, live active updates, immediate read-only mode & post-departure cutoff | `R-02`, `R-04`, `R-06`, `data-model.md` §3.4, `contracts/websocket-protocol.md` §2.1 |
| `FR-012` | Sole `Admin` confirmed leave while others remain: atomic `member_left` + deterministic longest-standing succession (`joined_at, joined_order_seq, user_id`) + automatic `member_promoted` excluded from leaver's view | `R-01`, `R-03`, `R-04`, `R-06`, `data-model.md` §2.4/§3.4, `contracts/websocket-protocol.md` §2.1 |
| `FR-013` | 2-member Admin leave -> 1-member open group with sole Admin; 1-member sole Admin leave -> 0-member departed state with no promotion | `R-03`, `data-model.md` §3.4, `quickstart.md` `V-04` |
| `FR-014` | One of multiple `Admin`s leaves -> zero automatic role transfer | `R-03`, `data-model.md` §3.4, `quickstart.md` `V-03` |
| `FR-015` | Row-locked concurrency safety across simultaneous governance/departure mutations | `R-03`, `data-model.md` §3.2–§3.4, `quickstart.md` `V-08` |
| `FR-016` | Departed read-only view: frozen name snapshot, static non-interactive header without member count, disabled Group Details drawer, preserved pre-departure `unread_count`, composer replaced with note + `"Remove from sidebar"`, edit/delete/reply hidden & `403` rejected, draft/quote discarded | `R-01`, `R-02`, `R-06`, `R-08`, `data-model.md` §2.3, `contracts/rest-api.md` §2, `contracts/ui-routes.md` §3 |
| `FR-017` | `"Remove from sidebar"` confirmation (discard-history warning), immediate removal from all filters/search across tabs, clean close if open without unavailable notice, permanent interval discard (`is_discarded = TRUE`), disallowed for active members (`409`) | `R-01`, `R-05`, `R-06`, `R-08`, `data-model.md` §3.5, `contracts/rest-api.md` §1.4, `contracts/websocket-protocol.md` §2.2, `contracts/ui-routes.md` §2–§3 |
| `FR-018` | Re-added after keeping departed group in sidebar: active `Regular Member`, preserves prior intervals + re-join onward, 0 absence-gap leakage in feed/pagination/quotes/search | `R-01`, `R-02`, `R-06`, `data-model.md` §2.1/§3.6, `contracts/websocket-protocol.md` §2.3 |
| `FR-019` | Re-added after removing departed group from sidebar: reappears live as active `Regular Member`, fresh history from re-join onward, 0 discarded or absence-gap leakage | `R-01`, `R-02`, `R-06`, `data-model.md` §2.1/§3.6, `contracts/websocket-protocol.md` §2.3 |
| `FR-020` | Centered governance system notices obey `008` `INV-8` (non-editable/deletable/quotable, excluded from search, 0 unread increment, live active sidebar update, 0 post-departure push) | `R-04`, `data-model.md` §2.1–§2.2, `contracts/websocket-protocol.md` §2–§3 |
| `FR-021` | Durable PostgreSQL persistence & live multi-tab/multi-device convergence across all affected users | `R-01`, `R-02`, `R-06`, `data-model.md` §1, `contracts/websocket-protocol.md` §2–§3 |
| `FR-022` | Neutral English error notices preserving local state; observable user-keyed rate limiting (`429` + `Retry-After`) | `R-07`, `contracts/rest-api.md` §3, `contracts/ui-routes.md` §4 |
| `FR-023` | `002`–`008` integration, WCAG 2.2 AA (`44x44px`, `4.5:1`, focus trap/restore, `Escape`, `320px`), 100% English literals, 0 prohibited controls | `R-08`, `contracts/ui-routes.md` §1–§4 |

### Invariants (`INV-1`–`INV-9`), Success Criteria (`SC-001`–`SC-006`), Clarifications & Edge Cases

- `INV-1` → `R-05`, `data-model.md` §2.3 · `INV-2` → `R-05`, `R-08`, `contracts/rest-api.md` §1.1–§1.2 · `INV-3` → `R-03`, `data-model.md` §3.2–§3.4 · `INV-4` → `R-03`, `data-model.md` §2.4/§3.4 · `INV-5` → `R-03`, `data-model.md` §3.2/§3.4 · `INV-6` → `R-01`, `R-02`, `R-06`, `data-model.md` §2.1/§2.3 · `INV-7` → `R-01`, `data-model.md` §1.2/§2.1/§3.5–§3.6 · `INV-8` → `R-04`, `data-model.md` §2.2 · `INV-9` → `R-06`, `R-07`, `R-08`, `contracts/ui-routes.md`.
- `SC-001`–`SC-006` → Directly verified by `V-01`–`V-09` in [quickstart.md](quickstart.md) and CI gates.
- **Clarifications (Session 2026-12-29)**: All 5 Q&As and the repository-evidence note are incorporated verbatim: own-row self-demotion control (`R-03`/`R-08`/`contracts/ui-routes.md` §1.1), frozen group name + static non-interactive header without live member count + disabled Group Details drawer while departed (`R-02`/`R-08`/`contracts/ui-routes.md` §3), `"Leave group"` exclusively in Group Details drawer and `"Remove from sidebar"` in both banner and departed sidebar row menu (`R-08`/`contracts/ui-routes.md` §1.2/§3), preserved pre-departure `unread_count` (`R-02`/`contracts/rest-api.md` §2), and mandatory confirmation for sidebar removal vs. direct execution without modal for promote/demote (`R-08`/`contracts/ui-routes.md` §1–§2).
- **Edge Cases**: Every edge case in `spec.md` maps directly to a technical decision (1-member open & 0-member departed `R-03`/`data-model.md` §3.4; sole-Admin self-demotion `R-03`/`R-05`; Admin removes Admin & no self-remove `R-05`/`data-model.md` §3.2; same-batch tie-breaker & current-membership seniority `R-03`/`data-model.md` §2.4; multiple leave/re-join cycles & cumulative gaps `R-01`; stale open edit/delete/reply/details on departure `R-06`/`contracts/ui-routes.md` §3; 0 post-departure updates `R-02`/`R-06`; quoted replies referencing absence gaps `R-01`/`contracts/websocket-protocol.md` §3; concurrent governance races `R-03`; removing open departed group from sidebar & multi-tab sync `R-06`/`contracts/ui-routes.md` §3; re-addition blocking/100-cap/Regular Member continuity `data-model.md` §3.6; cancel no-op, non-member `404`, offline errors, rate limits, `320px`/`44x44px`/`Escape`/focus-trap `R-07`/`R-08`).

## Project Structure

### Documentation (this feature)

```text
specs/009-groups-governance-and-departures/
├── spec.md                              # Source specification (untouched)
├── plan.md                              # This file (/speckit-plan output)
├── research.md                          # Phase 0 output (R-01 to R-08)
├── data-model.md                        # Phase 1 output (migration 0012, intervals, predicates, transactions)
├── quickstart.md                        # Phase 1 output (V-01 to V-09 validation guide)
└── contracts/                           # Phase 1 output
    ├── rest-api.md                      # 4 new governance/departure endpoints, 9 endpoint deltas, rate limits
    ├── websocket-protocol.md            # Extended group_updated, group_sidebar_removed, re-addition sync
    └── ui-routes.md                     # GroupMemberActionMenu, GroupConfirmDialog, DepartedGroupComposerNotice, WCAG 2.2 AA
```

### Source Code (repository root — affected paths only)

```text
RealTimeChat/
├── backend/
│   ├── alembic/versions/
│   │   └── 0012_groups_governance_and_departures.py # New migration (down_revision: 0011_groups_creation_membership)
│   ├── app/
│   │   ├── core/
│   │   │   └── rate_limit.py            # Add GROUP_MEMBER_REMOVE_USER_RULE, GROUP_MEMBER_ROLE_USER_RULE, GROUP_LEAVE_USER_RULE, GROUP_SIDEBAR_REMOVE_USER_RULE
│   │   └── modules/
│   │       ├── realtime/
│   │       │   └── domain/events.py     # Add group_sidebar_removed (GroupSidebarRemovedPayload); additive membership_status on ConversationSnapshotPayload; additive active_member_count/viewer_role/membership_status on GroupUpdatedPayload
│   │       ├── conversations/
│   │       │   ├── domain/
│   │       │   │   ├── entities.py      # Add VisibilityInterval, RemoveGroupMemberResult, UpdateGroupMemberRoleResult, LeaveGroupResult, RemoveDepartedGroupResult; extend ParticipantVisibility & ConversationSummary; extend format_system_notice_text
│   │       │   │   └── errors.py        # Add GroupSelfRemoveNotAllowedError (400), GroupMemberNotActiveError (409), GroupLastAdminCannotDemoteError (409), GroupMustLeaveBeforeRemovingError (409)
│   │       │   ├── infrastructure/
│   │       │   │   ├── models.py        # Add GroupMembershipIntervalModel; extend ConversationMemberModel (joined_order_seq, departed_group_name_snapshot, departed_last_activity_at, sidebar_removed_at)
│   │       │   │   └── repository.py    # Multi-interval visibility SQL, departed group projection (frozen name/activity, preserved unread), remove_group_member, update_group_member_role, leave_group (with deterministic succession), remove_departed_group_from_sidebar, updated create_group & add_group_members interval handling
│   │       │   ├── application/service.py # remove_group_member, update_group_member_role, leave_group, remove_departed_group_from_sidebar + active-vs-departed WS broadcasts
│   │       │   └── api/
│   │       │       ├── schemas.py       # Additive membership_status on ConversationSummaryResponse; UpdateGroupMemberRoleRequest/Response, RemoveGroupMemberResponse, LeaveGroupResponse, RemoveDepartedGroupResponse
│   │       │       └── router.py        # Add DELETE /{id}/members/{uid}, PATCH /{id}/members/{uid}/role, POST /{id}/leave, POST /{id}/remove-from-sidebar
│   │       └── messaging/
│   │           ├── infrastructure/
│   │           │   ├── models.py        # Update ck_messages_system_notice_target check constraint
│   │           │   └── repository.py    # Multi-interval EXISTS in apply_message_visibility_cutoff, list_messages_page, quotes, search_messages, and is_message_row_visible_to_viewer
│   │           └── application/service.py # Use visibility_intervals in WS message_created quoted-preview visibility check
│   └── tests/
│       ├── unit/                        # Multi-interval visibility helper, system notice formatting (all 7 types), succession ordering, WS payloads, rate limits
│       └── integration/
│           └── test_groups_governance_and_departures.py # US-18..US-21, concurrent governance races, multi-cycle re-join gap & discarded-history isolation, frozen name/unread, active-vs-departed WS scoping, auth/403/404/409/429
└── frontend/
    ├── src/
    │   └── features/
    │       ├── realtime/
    │       │   ├── types.ts             # Add GroupSidebarRemovedEvent; additive membership_status, active_member_count, viewer_role on GroupUpdatedPayload & RealtimeConversationSummary
    │       │   ├── control-store.ts     # Add groupSidebarRemoved handler signal (or share conversationRemovedFromSidebar callback alongside dm_hidden)
    │       │   └── event-handlers.ts    # Reconcile group_updated (member_removed, member_left, role_promoted, role_demoted, read_only_for_viewer), group_sidebar_removed, and re-added group_members_added
    │       ├── conversations/
    │       │   ├── types.ts             # Additive membership_status; RemoveGroupMemberResponse, UpdateGroupMemberRoleRequest/Response, LeaveGroupResponse, RemoveDepartedGroupResponse
    │       │   ├── api.ts               # useRemoveGroupMember, useUpdateGroupMemberRole, useLeaveGroup, useRemoveDepartedGroupFromSidebar; map membershipStatus in toConversationSummary
    │       │   └── components/
    │       │       ├── GroupMemberActionMenu.tsx       # Admin-only member row menu (Make Admin, Remove as Admin, Step down as Admin, Remove from group)
    │       │       ├── GroupConfirmDialog.tsx          # Zero-dependency WCAG 2.2 AA alertdialog (Remove member, Leave group, Remove from sidebar)
    │       │       ├── DepartedGroupComposerNotice.tsx # Read-only composer replacement banner with "Remove from sidebar"
    │       │       └── GroupDetailsDrawer.tsx          # Integrate GroupMemberActionMenu, sole-Admin alert, and footer "Leave group" button
    │       └── shell/
    │           ├── conversation-data.tsx # Additive membershipStatus?: "active" | "left" | "removed" | null
    │           ├── AppShell.tsx          # Wire departed read-only mode (static header, auto-close drawer, hide message actions, DepartedGroupComposerNotice), Leave/Remove-from-sidebar dialogs, clean close navigation, Escape overlay guard
    │           └── components/
    │               ├── ShellSidebar.tsx      # Expose "Remove from sidebar" menu on departed group rows only
    │               └── ConversationPanel.tsx # Render frozen group title as static non-interactive h1 without member count when departed
    └── tests/
        ├── unit/
        │   ├── group-member-action-menu.test.tsx
        │   ├── group-confirm-dialog.test.tsx
        │   ├── group-details-drawer.test.tsx
        │   ├── departed-group-composer-notice.test.tsx
        │   ├── app-shell-departed-group.test.tsx
        │   └── realtime-group-governance-events.test.ts
        └── e2e/
            └── groups-governance-and-departures.spec.ts # V-01..V-09 Playwright E2E journeys (desktop, 320px mobile, multi-tab)
```

**Structure Decision**: Extends the existing monorepo modular monolith cleanly across `conversations`, `messaging`, `realtime`, and `shell` with zero new top-level modules, zero new dependencies, zero external services, strictly acyclic backend dependencies (`messaging -> conversations -> blocking -> realtime -> accounts`), and 100% backward compatibility with `001`–`008`.

## Complexity Tracking

No Constitution Check violations require justification. Zero new dependencies or speculative abstractions are introduced.
