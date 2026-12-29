# Implementation Plan: Groups Creation and Membership

**Branch**: `008-groups-creation-and-membership` | **Date**: 2026-12-29 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/008-groups-creation-and-membership/spec.md` (covering `US-15`, `US-16`, `US-17`, `US-22`, and `US-07`, 16 SP, Sprint 6)

## Summary

`008-groups-creation-and-membership` builds directly on `001`–`007` to deliver multi-person group conversations (2 to 100 active members) with creator `Admin` assignment and initial centered system notices (`US-15`), Admin-only group renaming and optional description editing (`US-16`), Admin-only member addition with microsecond-safe WhatsApp-style post-join history boundaries (`US-17`), a live slide-over group details and deterministically sorted member list panel (`US-22`), and WhatsApp-style atomic discreet blocking on group creation/additions while keeping already-shared groups 100% usable (`US-07`).

The backend extends the existing FastAPI modular monolith (`conversations`, `messaging`, `blocking`, `realtime`) preserving the strictly acyclic module graph (`messaging -> conversations -> blocking -> realtime -> accounts`). Alembic migration `0011_groups_creation_and_membership.py` (`down_revision = "0010_qa_integrity_search"`) extends `conversations` (`type IN ('dm', 'group')`, nullable DM pair columns, `group_name`, `group_description`, partial GIN trigram index on `lower(group_name)`), `conversation_members` (`role`, `status`, `left_at`, `joined_after_seq`, partial active-members index ready for Sprint 7 `009`), and `messages` (`kind`, `system_notice_type`, `system_target_user_id`, `system_new_group_name`) so centered chronological system notices share monotonic `seq` ordering, render live `US-04` display names, never increment `unread_count`, and cannot be edited, deleted, quoted, or searched. Four new REST endpoints (`POST /api/v1/conversations/groups`, `GET/PATCH /api/v1/conversations/{id}/group`, `POST /api/v1/conversations/{id}/members`) plus backward-compatible extensions to existing conversation/message/search endpoints enforce row-locked 100-member concurrency safety, batch discreet blocking via `BlockingQueryPort.has_any_blocker_among`, and active-member-scoped `v: 1` WebSocket events (`group_created`, `group_updated`, `group_members_added`). The frontend extends `features/conversations/`, `features/messaging/`, `features/realtime/`, and `features/shell/` with zero-dependency WCAG 2.2 AA components (`CreateGroupModal`, `GroupDetailsDrawer`, `EditGroupForm`, `AddGroupMembersView`), interactive group header triggers, WhatsApp group sender labels and sidebar previews, and full `001`–`007` backward compatibility.

## Technical Context

**Language/Version**: Backend Python 3.13+ (`uv`); Frontend TypeScript 5.7+ (`strict: true`, `noUncheckedIndexedAccess: true`) on Node.js 22 LTS (verified from `backend/pyproject.toml`, `frontend/package.json`)  
**Primary Dependencies** (zero additions):
- *Backend*: FastAPI, Pydantic v2, Uvicorn (single async worker), SQLAlchemy 2.0 async (`asyncpg`), Alembic, `pwdlib[argon2]`, `PyJWT`, `httpx`, `websockets`
- *Frontend*: React `19.0.0`, `react-dom` `19.0.0`, `react-router-dom` `7.2.0`, Vite `6.1.0`, Tailwind CSS `4.0.6` (`@tailwindcss/vite`), `@tanstack/react-query` `5.66.0`, `zustand` `5.0.3`, `lucide-react` `0.475.0`, `@radix-ui/react-label`, `@radix-ui/react-slot`, `class-variance-authority`, `clsx`, `tailwind-merge`  
**Storage**: PostgreSQL 17 (`postgres:17-alpine` locally/CI; Neon PostgreSQL Free Tier with PgBouncer transaction pooling in prod). Existing migrations on disk `0001`–`0010` (head: `0010_qa_integrity_search`); new migration `0011_groups_creation_and_membership.py` extends `conversations`, `conversation_members`, and `messages`. Zero new browser `localStorage` keys.  
**Testing**:
- *Backend*: `ruff check`, `ruff format --check`, `mypy --strict app tests`, Alembic round-trip (`upgrade -> downgrade -> upgrade`), `pytest --cov=app` (`fail_under = 85`, unit + real PostgreSQL integration + WebSocket tests)
- *Frontend*: `ESLint`, `tsc --noEmit`, `Vitest` + React Testing Library + `jsdom` (`test:coverage`), `Playwright` E2E (Chromium)  
**Target Platform**: Render Free Tier Web Service (backend Linux container, 512 MB RAM, 0.1 shared CPU, single async worker) + Render Static Site (frontend SPA, viewports `320px` to wide desktop)  
**Project Type**: Full-stack web application monorepo (`backend/`, `frontend/`, `docker-compose.yml`)  
**Performance Goals**: Single-query batch block checks via existing `idx_user_blocks_blocked_user_id`; partial index `idx_conversation_members_active_conv` for O(log n + k) active-member lookup/fanout; partial GIN trigram index `idx_conversations_group_name_lower_trgm` for sidebar group search; unified `messages` timeline avoiding `UNION ALL` keyset pagination overhead; surgical TanStack Query cache reconciliation on `group_created`/`group_updated`/`group_members_added`  
**Constraints**:
- Strictly text-only: zero group photos/avatars, zero media/files, zero polls/bots/sub-channels/reactions/pinned messages (`Constitution Principle I`)
- Zero new dependencies or external services
- Authoritative server-side enforcement: `1..100` single-line group names (preserving internal spaces), `0..500` multi-line optional descriptions, `2..100` creation bounds, row-locked `<= 100` active member cap, `Admin`-only mutations, microsecond-safe `joined_after_seq` post-join visibility boundary, atomic discreet blocking (`0%` block disclosure), and zero block degradation in already-shared groups
- Active-member-only WS delivery (`status = 'active'`) preparing Sprint 7 (`009-groups-governance-and-departures`) automatically
- `InMemoryRateLimiter` user-keyed rules (`GROUP_CREATE_USER_RULE`: `10/60s`, `GROUP_UPDATE_USER_RULE`: `20/60s`, `GROUP_MEMBERS_ADD_USER_RULE`: `20/60s`); `Cache-Control: no-store` already active on `/api/v1/conversations*`
- WCAG 2.2 AA (`>= 4.5:1` contrast, `>= 44x44px` primary touch targets, focus trap/restore in modals & drawer, `Escape` overlay isolation without deselecting active conversation, `0` horizontal overflow down to `320px`), 100% English UI preserving exact literals (`"Groups"`, `"Admin"`, `"Regular Member"`); `.agents/skills/shadcn/SKILL.md` explicitly NOT applicable
- Full backward compatibility with `001`–`007` routes, DM schemas, and automated tests (single intentional test delta in `responsive-app-shell.spec.ts` `assertNoProhibitedControls` removing `"New group"` documented in [contracts/ui-routes.md](contracts/ui-routes.md) §5)  
**Scale/Scope**: Sprint 6 (`008-groups-creation-and-membership`) — 5 backlog stories (`US-15`, `US-16`, `US-17`, `US-22`, `US-07`, 16 SP), 25 functional requirements (`FR-001`–`FR-025`), 10 invariants (`INV-1`–`INV-10`), 6 success criteria (`SC-001`–`SC-006`), 1 Alembic migration (`0011`), 4 new REST endpoints (+ backward-compatible extensions to 9 existing endpoints), 3 active `v: 1` WebSocket events (`group_created`, `group_updated`, `group_members_added`).

> **Environment Note (verified 2026-12-29)**: Active feature directory is `specs/008-groups-creation-and-membership`. On disk, `001`–`007` are implemented across `backend/app/modules/{accounts,blocking,conversations,messaging,realtime}` and `frontend/src/features/{accounts,blocking,conversations,messaging,realtime,shell}` with Alembic head `0010_qa_integrity_and_search_indexes.py` (`0010_qa_integrity_search`). `.specify/extensions.yml` does not exist.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Pre-Design & Post-Design Gate Evaluation (`.specify/memory/constitution.md` v1.1.0)

| Principle | Pre-Design | Post-Design | Evidence / Notes |
| --- | --- | --- | --- |
| **I. Strict Text-Only Scope & Explicit Exclusions** | PASS | PASS | Zero group photos/avatars, media, attachments, polls, bots, sub-channels, reactions, or pinned messages. Plain-text names (`1..100` single-line) and optional descriptions (`0..500` multi-line) only. |
| **II. Pure WhatsApp Message Anatomy & Accessible UI** | PASS | PASS | Unified live-sorted sidebar with `Groups` filter, WhatsApp group previews (`"You: "` / `"<Sender>: "` / `"This message was deleted"` / raw notice), sender `display_name` strictly above others' left-aligned group bubbles, centered chronological system notices, interactive group name header trigger opening slide-over `GroupDetailsDrawer` (`Escape`/Close without deselecting), WCAG 2.2 AA (`44x44px`, `4.5:1`, focus trap/restore, `320px` 0 overflow), 100% English literals; `.agents/skills/shadcn/SKILL.md` excluded. |
| **III. Authoritative Domain Invariants & Privacy Boundaries** | PASS | PASS | Server-enforced UTC timestamps, `2..100` creation bounds, row-locked `<= 100` active member cap (`R-05`), `Admin`-only mutations (`403 group_admin_required`), uniform `404 conversation_unavailable` (`existence_leakage == 0`), microsecond-safe `joined_after_seq` post-join boundary across feed/pagination/search/quotes (`R-03`), atomic discreet blocking (`0%` disclosure, `R-05`), shared-group continuity under blocks (`INV-7`), and `status = 'active'` Sprint 7 readiness (`R-01`, `R-07`). |
| **IV. Resource-Efficient Modern Stack (Render & Neon Free Tiers)** | PASS | PASS | Exact existing stack with zero new dependencies, zero Redis, conservative partial indexes reusing `pg_trgm`, single `messages` timeline avoiding `UNION ALL`, and existing `InMemoryRealtimeBroker`. |
| **V. Modular Monolith & Clean Architectural Boundaries** | PASS | PASS | Extends existing `conversations`, `messaging`, `blocking`, `realtime`, and `shell` slices maintaining strictly acyclic backend DAG (`messaging -> conversations -> blocking -> realtime -> accounts`). `BlockingQueryPort.has_any_blocker_among` extends an existing justified port. |
| **VI. Security, Cross-Origin Multi-Device Auth & Real Transactional Email** | PASS | PASS | Reuses `get_current_user` on all endpoints, `Cache-Control: no-store` on `/api/v1/conversations*`, user-keyed neutral `429` rate limits (`R-08`), active-member-only WS delivery, and structured JSON logs omitting private message bodies. |
| **VII. Reliability, Multi-Device Consistency & Honest Offline Recovery** | PASS | PASS | Permanent PostgreSQL persistence for groups, memberships, and system notices; live multi-tab/multi-member convergence via `group_created`, `group_updated`, `group_members_added` + WS reconnect invalidation (`R-07`); honest English error notices preserving form state (`FR-024`). |
| **VIII. Test-Backed Quality Gates & Spec-Driven Delivery** | PASS | PASS | Full existing CI gates (`ruff`, `mypy --strict`, Alembic round-trip, `pytest` with real PG + WS, `ESLint`, `tsc --noEmit`, `Vitest`, `Playwright E2E`). `V-01`–`V-09` in [quickstart.md](quickstart.md) verify all stories, concurrency races, pre-join boundaries, blocking, and a11y. Zero unresolved doubts requiring `grill-me`. |

**Gate status**: **PASS (Pre-Design 8/8, Post-Design 8/8)**. No constitutional violations exist.

---

## Phase 0 & Phase 1 Artifacts

- **Phase 0 Research**: [research.md](research.md) — 9 decisions (`R-01`–`R-09`) in strict `Decision / Rationale / Alternatives considered` format resolving unified table extensions & Sprint 7 readiness, `messages`-hosted system notices with live `US-04` display-name rendering, `joined_after_seq` post-join boundary, Unicode name/description validation parity, row-locked 100-member cap & atomic discreet blocking, deterministic member sorting & sidebar previews (`A-003`), `v: 1` WS events, rate limits (`A-004`), and zero-dependency WCAG 2.2 AA UI surfaces.
- **Phase 1 Data Model**: [data-model.md](data-model.md) — Alembic migration `0011_groups_creation_and_membership.py`, constraints, indexes, unified visibility/unread/search SQL predicates, membership state machine, atomic transactions (`create_group`, `update_group`, `add_group_members`), and backend/frontend models.
- **Phase 1 Contracts**:
  - [contracts/rest-api.md](contracts/rest-api.md) — 4 new `/api/v1/conversations/*` group endpoints, backward-compatible deltas on 9 existing endpoints, error codes, and rate limits.
  - [contracts/websocket-protocol.md](contracts/websocket-protocol.md) — `group_created`, `group_updated`, and `group_members_added` `v: 1` events, additive snapshot/message fields, active-member scoping, and client cache reconciliation.
  - [contracts/ui-routes.md](contracts/ui-routes.md) — `"New group"` entry point, `CreateGroupModal`, interactive group header trigger, `GroupDetailsDrawer`, `EditGroupForm`, `AddGroupMembersView`, WCAG 2.2 AA rules, and `responsive-app-shell.spec.ts` intentional test delta.
- **Phase 1 Validation Guide**: [quickstart.md](quickstart.md) — Prerequisites, setup/migration/CI commands, and `V-01`–`V-09` end-to-end validation scenarios mapped to `US` and `SC`.

---

## Full Requirement, Invariant, Success Criteria, Clarification & Edge-Case Traceability

### User Stories (`US-15`, `US-16`, `US-17`, `US-22`, `US-07`) → Design Map

- **`US-15` (Create a new group conversation, P1, 5 SP)** → `R-01`, `R-02`, `R-04`, `R-05`, `R-07`–`R-09`, `data-model.md` §1/§3.2, `contracts/rest-api.md` §1.1, `contracts/websocket-protocol.md` §2.1, `contracts/ui-routes.md` §2, `quickstart.md` `V-01`, `V-02`, `V-09`
- **`US-17` (Add members to a group, P1, 5 SP)** → `R-01`–`R-03`, `R-05`, `R-07`–`R-09`, `data-model.md` §1–§2/§3.4, `contracts/rest-api.md` §1.4, `contracts/websocket-protocol.md` §2.3, `contracts/ui-routes.md` §4.3, `quickstart.md` `V-04`, `V-05`, `V-06`
- **`US-07` (Enforce blocking rules in groups, P1, 2 SP)** → `R-05`, `data-model.md` §2.3/§3.2/§3.4, `contracts/rest-api.md` §1.1/§1.4/§2, `contracts/websocket-protocol.md` §1.3, `quickstart.md` `V-02`, `V-06`
- **`US-16` (Edit group name and description, P2, 2 SP)** → `R-02`, `R-04`, `R-06`–`R-09`, `data-model.md` §1.1/§3.3, `contracts/rest-api.md` §1.3, `contracts/websocket-protocol.md` §2.2, `contracts/ui-routes.md` §4.2, `quickstart.md` `V-03`
- **`US-22` (Inspect group details and member list, P2, 2 SP)** → `R-01`, `R-06`, `R-07`, `R-09`, `data-model.md` §2.4, `contracts/rest-api.md` §1.2, `contracts/websocket-protocol.md` §2, `contracts/ui-routes.md` §3.2/§4.1, `quickstart.md` `V-07`

### Functional Requirements (`FR-001`–`FR-025`) → Plan / Artifact Map

| FR | Summary | Design Location |
| --- | --- | --- |
| `FR-001` | Active session & authorized-member access; neutral `404 conversation_unavailable` (`existence_leakage == 0`) | `contracts/rest-api.md` §1–§2, `quickstart.md` `V-09` |
| `FR-002` | Accessible create-group entry point & directory participant picker (self excluded, no duplicates) | `R-09`, `contracts/ui-routes.md` §2 |
| `FR-003` | Create validation: `1..100` single-line name (spaces preserved), `0..500` multi-line description, reject control chars | `R-04`, `data-model.md` §1.1/§3.2, `contracts/rest-api.md` §1.1 |
| `FR-004` | Enforce `2..100` total participants at creation (no self/duplicate inflation) | `R-05`, `data-model.md` §3.2, `contracts/rest-api.md` §1.1 |
| `FR-005` | Creator=`Admin`, others=`Regular Member`, `group_created` notice, open for creator, live sidebar for all | `R-02`, `R-07`, `data-model.md` §3.2, `contracts/websocket-protocol.md` §2.1 |
| `FR-006` | Edit controls strictly for active `Admin`; hidden & `403 group_admin_required` for `Regular Member` | `R-09`, `data-model.md` §3.3, `contracts/rest-api.md` §1.3, `contracts/ui-routes.md` §4.1 |
| `FR-007` | Rename propagates live to header/sidebar/search/details + `group_renamed` notice; identical name no-op | `R-02`, `R-07`, `data-model.md` §3.3, `contracts/websocket-protocol.md` §2.2 |
| `FR-008` | Description update/clear persists & syncs live to open details with 0 notice and unchanged sidebar order | `R-06`, `R-07`, `data-model.md` §3.3, `contracts/websocket-protocol.md` §2.2 |
| `FR-009` | Invalid edit rejected (`422`) leaving previous name & description intact | `R-04`, `data-model.md` §3.3, `contracts/rest-api.md` §1.3 |
| `FR-010` | Add-members control strictly for active `Admin`; hidden & `403 group_admin_required` for `Regular Member` | `R-05`, `R-09`, `data-model.md` §3.4, `contracts/ui-routes.md` §4.1/§4.3 |
| `FR-011` | Prevent selecting/adding already-active members (`409 group_member_already_exists`) | `R-05`, `data-model.md` §1.2/§3.4, `contracts/rest-api.md` §1.4, `contracts/ui-routes.md` §4.3 |
| `FR-012` | Row-locked atomic `<= 100` active members cap (`409 group_member_limit_reached`) | `R-05`, `data-model.md` §3.4, `contracts/rest-api.md` §1.4 |
| `FR-013` | Valid add -> `Regular Member` + `joined_at`/`joined_after_seq`, 1 `member_added` notice per user, live sidebar & details | `R-02`, `R-03`, `R-07`, `data-model.md` §3.4, `contracts/websocket-protocol.md` §2.3 |
| `FR-014` | Server-enforced post-join boundary (`joined_after_seq`) across feed, pagination, quotes, and `US-34` search | `R-03`, `data-model.md` §2.1, `contracts/rest-api.md` §2 |
| `FR-015` | Atomic discreet block rejection (`403 group_member_not_allowed`) on create & add; restored on unblock | `R-05`, `data-model.md` §3.2/§3.4, `contracts/rest-api.md` §1.1/§1.4 |
| `FR-016` | Shared-group continuity under active blocks (0 degradation on send/edit/delete/quote/search/notices) | `data-model.md` §2.3, `contracts/rest-api.md` §2, `contracts/websocket-protocol.md` §1.3 |
| `FR-017` | Interactive header group-name trigger (no extra info icon) opens right-anchored/full-width `GroupDetailsDrawer` | `R-09`, `contracts/ui-routes.md` §3.2/§4.1 |
| `FR-018` | Live updates in open `GroupDetailsDrawer` without reload | `R-07`, `contracts/websocket-protocol.md` §2.2–§2.3 |
| `FR-019` | Active-member-only live delivery (`status = 'active'`) ready for Sprint 7 `009` | `R-01`, `R-07`, `data-model.md` §1.2, `contracts/websocket-protocol.md` |
| `FR-020` | Group plain-text messaging, media rejection, 15-min edit/delete, quotes, visibility-bounded search | `contracts/rest-api.md` §2, `contracts/ui-routes.md` §3.3 |
| `FR-021` | Group feed anatomy: sender `display_name` on others' left bubbles, omitted on own, centered non-unread notices | `R-02`, `contracts/ui-routes.md` §3.3 |
| `FR-022` | Unified sidebar ordering, previews, 24h timestamps, unread (user msgs only), `Groups`/`Unread` filters, group-name search | `R-06`, `data-model.md` §2.3, `contracts/rest-api.md` §2, `contracts/ui-routes.md` §3.1 |
| `FR-023` | Durable PostgreSQL persistence & real-time multi-tab/multi-device convergence | `R-01`, `R-07`, `data-model.md` §1, `contracts/websocket-protocol.md` §2–§3 |
| `FR-024` | Honest English error notices preserving form state; observable rate limits (`429` + `Retry-After`) | `R-08`, `contracts/rest-api.md` §3, `contracts/ui-routes.md` §2/§4 |
| `FR-025` | `002`–`007` integration, WCAG 2.2 AA (`44x44px`, `4.5:1`, focus trap/restore, `Escape`, `320px`), 100% English, 0 prohibited controls | `R-09`, `contracts/ui-routes.md` §1–§5 |

### Invariants (`INV-1`–`INV-10`), Success Criteria (`SC-001`–`SC-006`), Clarifications & Edge Cases

- `INV-1` → `R-01`, `contracts/rest-api.md` §1–§2 · `INV-2` → `R-04`, `data-model.md` §1.1 · `INV-3` → `R-05`, `data-model.md` §1.2/§3.2/§3.4 · `INV-4` → `R-05`, `data-model.md` §3.3–§3.4 · `INV-5` → `R-03`, `data-model.md` §2.1 · `INV-6` → `R-05`, `contracts/rest-api.md` §1.1/§1.4 · `INV-7` → `data-model.md` §2.3, `contracts/rest-api.md` §2 · `INV-8` → `R-02`, `contracts/ui-routes.md` §3.3 · `INV-9` → `R-07`, `contracts/websocket-protocol.md` · `INV-10` → `R-08`, `R-09`, `contracts/ui-routes.md`.
- `SC-001`–`SC-006` → Directly verified by `V-01`–`V-09` in [quickstart.md](quickstart.md) and CI gates.
- **Clarifications (Session 2026-12-29)**: All 5 Q&As and the repository-evidence note are incorporated verbatim: user messages only increment `unread_count`/divider (`R-02`), 1 `member_added` notice per added user (`R-02`, `data-model.md` §3.4), interactive header group-name trigger opening right-anchored/full-width slide-over drawer (`R-09`, `contracts/ui-routes.md` §3.2/§4.1), single-line name vs multi-line description control-char rules (`R-04`), and description-only edits leaving sidebar ordering/timestamp unchanged (`R-06`, `R-07`).
- **Edge Cases**: Every edge case group in `spec.md` maps to a concrete mechanism (boundary lengths & identical rename no-op `R-04`/`data-model.md` §3.3; 0/1/99/100 participants & self/duplicate exclusion `R-05`; 98+3 batch & concurrent 99+1 row-locked cap `R-05`; duplicate active member rejection `R-05`; multi-user atomic blocking & unblock restoration `R-05`; shared-group continuity `data-model.md` §2.3; post-join feed/pagination/quote/search isolation `R-03`; `Regular Member` `403` refusal `R-05`; live sync across open views `R-07`; non-existent user `400` & non-member `404` `contracts/rest-api.md`; live `US-04` display-name rendering in notices/members/bubbles `R-02`; offline/rate-limit/320px/`Escape`/focus-trap `R-08`/`R-09`).

## Project Structure

### Documentation (this feature)

```text
specs/008-groups-creation-and-membership/
├── spec.md                              # Source specification (untouched)
├── checklists/
│   └── requirements.md                  # Phase 1 checklist (untouched)
├── plan.md                              # This file (/speckit-plan output)
├── research.md                          # Phase 0 output (R-01 to R-09)
├── data-model.md                        # Phase 1 output (migration 0011, predicates, transactions)
├── quickstart.md                        # Phase 1 output (V-01 to V-09 validation guide)
└── contracts/                           # Phase 1 output
    ├── rest-api.md                      # 4 new group endpoints, 9 endpoint deltas, rate limits
    ├── websocket-protocol.md            # group_created, group_updated, group_members_added
    └── ui-routes.md                     # CreateGroupModal, GroupDetailsDrawer, header, WCAG 2.2 AA
```

### Source Code (repository root — affected paths only)

```text
RealTimeChat/
├── backend/
│   ├── alembic/versions/
│   │   └── 0011_groups_creation_and_membership.py # New migration (down_revision: 0010_qa_integrity_search)
│   ├── app/
│   │   ├── core/
│   │   │   └── rate_limit.py            # Add GROUP_CREATE_USER_RULE, GROUP_UPDATE_USER_RULE, GROUP_MEMBERS_ADD_USER_RULE
│   │   └── modules/
│   │       ├── blocking/
│   │       │   ├── domain/ports.py      # Add has_any_blocker_among(blocked_id, candidate_blocker_ids)
│   │       │   └── infrastructure/repository.py # Implement batch has_any_blocker_among via idx_user_blocks_blocked_user_id
│   │       ├── realtime/
│   │       │   └── domain/events.py     # Add group_created, group_members_added; extend GroupUpdatedPayload, ConversationSnapshotPayload, MessageItemPayload
│   │       ├── conversations/
│   │       │   ├── domain/
│   │       │   │   ├── entities.py      # GroupRole, MembershipStatus, GroupMemberEntry, GroupDetail, CreateGroupResult, UpdateGroupResult, AddGroupMembersResult; extend ConversationSummary & ParticipantVisibility
│   │       │   │   ├── errors.py        # GroupAdminRequiredError (403), GroupMemberNotAllowedError (403), GroupInvalidMembersError (400), GroupMemberLimitReachedError (409), GroupMemberAlreadyExistsError (409)
│   │       │   │   └── validators.py    # validate_group_name (1..100 single-line), validate_group_description (0..500 multi-line)
│   │       │   ├── infrastructure/
│   │       │   │   ├── models.py        # Extend ConversationModel & ConversationMemberModel with group columns, checks, indexes
│   │       │   │   └── repository.py    # Unified DM+group list_conversations, get_conversation_for_member, search_combined, create_group, get_group_detail, update_group, add_group_members, active-member fanout, DM-only hide guard
│   │       │   ├── application/service.py # create_group, get_group_detail, update_group, add_group_members + WS publish; inject BlockingQueryPort
│   │       │   └── api/
│   │       │       ├── schemas.py       # CreateGroupRequest/Response, UpdateGroupRequest/Response, AddGroupMembersRequest/Response, GroupMemberResponse, GroupDetailResponse; additive fields on ConversationSummaryResponse
│   │       │       └── router.py        # Add POST /groups, GET/PATCH /{id}/group, POST /{id}/members
│   │       └── messaging/
│   │           ├── domain/entities.py   # Extend MessageRecord with kind & system_notice_type
│   │           ├── infrastructure/
│   │           │   ├── models.py        # Extend MessageModel with kind, system_notice_type, system_target_user_id, system_new_group_name & checks
│   │           │   └── repository.py    # Enforce joined_after_seq in apply_message_visibility_cutoff, list_messages_page, quotes, search_messages; render live system notices; reject edit/delete/quote on system_notice; active-member fanout
│   │           ├── application/service.py # Propagate kind/system_notice_type & joined_after_seq quote visibility in WS message_created
│   │           └── api/schemas.py       # Additive kind & system_notice_type on MessageItemResponse
│   └── tests/
│       ├── unit/                        # Group name/description validators, member sorting, system notice formatting, WS payloads, rate limits
│       └── integration/
│           └── test_groups_creation_and_membership.py # Create/edit/add/details, 2..100 bounds, concurrent 100-cap race, post-join feed/search/quote boundary, atomic discreet blocking, shared-group continuity, Admin-only 403, non-member 404, WS active-only scoping, rate limits
└── frontend/
    ├── src/
    │   └── features/
    │       ├── realtime/
    │       │   ├── types.ts             # Add GroupCreatedEvent, GroupMembersAddedEvent, GroupMemberPayload; extend RealtimeConversationSummary, RealtimeMessagePayload, GroupUpdatedPayload
    │       │   ├── event-handlers.ts    # Wire group_created, group_updated, group_members_added cache reconciliation (sidebar, messages, group-detail, combinedSearch)
    │       │   └── use-realtime-sync.ts # Invalidate GROUP_DETAIL_QUERY_KEY on WS reconnect
    │       ├── conversations/
    │       │   ├── types.ts             # GroupRole, GroupMemberResponse, GroupDetailResponse, CreateGroupRequest/Response, UpdateGroupRequest/Response, AddGroupMembersRequest/Response; additive fields on ConversationSummaryResponse
    │       │   ├── group-validation.ts  # Client Unicode code-point & control-char validation mirroring backend
    │       │   ├── api.ts               # GROUP_DETAIL_QUERY_KEY, useGroupDetailQuery, useCreateGroup, useUpdateGroup, useAddGroupMembers; update toConversationSummary for nullable partner & group metadata
    │       │   └── components/
    │       │       ├── CreateGroupModal.tsx     # Zero-dependency WCAG 2.2 AA create-group dialog & participant picker
    │       │       ├── GroupDetailsDrawer.tsx   # Slide-over right drawer (full-width mobile) with member list & role badges
    │       │       ├── EditGroupForm.tsx        # Admin-only name & description editor
    │       │       └── AddGroupMembersView.tsx  # Admin-only directory picker excluding active members
    │       ├── messaging/
    │       │   ├── types.ts             # Additive kind & system_notice_type on MessageItemResponse; toFeedItem() mapping user_message vs system_notice
    │       │   └── components/
    │       │       └── MessageFeed.tsx  # Handle system_notice items without unread-divider/action-menu regressions
    │       └── shell/
    │           ├── conversation-data.tsx # Additive groupDescription, activeMemberCount, viewerRole, lastMessageSenderDisplayName, lastMessageKind
    │           ├── AppShell.tsx         # Wire CreateGroupModal, GroupDetailsDrawer, group header trigger, Escape overlay guard, group FeedItem mapping
    │           └── components/
    │               ├── ShellSidebar.tsx # Add "New group" header button, group preview formatting ("You: " / "<Sender>: " / notice), updated Groups empty state
    │               └── ConversationPanel.tsx # Interactive group name header trigger (no extra info icon) & member-count subtitle
    └── tests/
        ├── unit/
        │   ├── group-validation.test.ts
        │   ├── create-group-modal.test.tsx
        │   ├── group-details-drawer.test.tsx
        │   └── realtime-group-events.test.ts
        └── e2e/
            ├── responsive-app-shell.spec.ts           # Remove "New group" from assertNoProhibitedControls per contracts/ui-routes.md §5
            └── groups-creation-and-membership.spec.ts # V-01..V-09 Playwright E2E journeys (desktop, 320px mobile, multi-tab)
```

**Structure Decision**: Extends the existing monorepo modular monolith cleanly across `conversations`, `messaging`, `blocking`, `realtime`, and `shell` with zero new top-level modules, zero new dependencies, zero external services, strictly acyclic backend dependencies (`messaging -> conversations -> blocking -> realtime -> accounts`), and 100% backward compatibility with `001`–`007`.

## Complexity Tracking

No Constitution Check violations require justification. Zero new dependencies or speculative abstractions are introduced.
