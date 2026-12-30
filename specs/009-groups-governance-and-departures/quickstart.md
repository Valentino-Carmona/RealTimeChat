# Quickstart Validation Guide: Groups Governance and Departures

**Feature**: `009-groups-governance-and-departures`  
**Date**: 2026-12-29  
**Spec**: [spec.md](spec.md) · **Data Model**: [data-model.md](data-model.md) · **Contracts**: [contracts/rest-api.md](contracts/rest-api.md), [contracts/websocket-protocol.md](contracts/websocket-protocol.md), [contracts/ui-routes.md](contracts/ui-routes.md)

---

## 1. Prerequisites & Environment Setup

- Docker Desktop (PostgreSQL 17 via root `docker-compose.yml`), Python 3.13+ (`uv`), Node.js 22 LTS (`npm`).
- Start PostgreSQL and apply Alembic migrations up to `0012_groups_governance_departures`:

```bash
docker compose up -d postgres
cd backend
uv run alembic upgrade head
```

- Verify Alembic round-trip (`upgrade -> downgrade -> upgrade`):

```bash
cd backend
uv run alembic downgrade 0011_groups_creation_membership
uv run alembic upgrade head
```

---

## 2. Automated Quality Gates (CI Parity)

### Backend

```bash
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy --strict app tests
uv run pytest --cov=app
```

### Frontend

```bash
cd frontend
npm run lint
npm run typecheck
npm run test:coverage
npm run build
npm run test:e2e
```

---

## 3. End-to-End Validation Scenarios (`V-01`–`V-09`)

Each scenario verifies the corresponding User Stories (`US-18`–`US-21`), Invariants (`INV-1`–`INV-9`), and Success Criteria (`SC-001`–`SC-006`) against real PostgreSQL and live WebSockets.

| ID | Covers | Validation Steps & Expected Outcome |
| --- | --- | --- |
| **V-01** | `US-18` S1–S3, `SC-001`, `SC-003`, `SC-005` | Create a 3-member group (Admin A, Admin B, Regular Member C). Verify C sees zero remove options and direct `DELETE .../members/{id}` by C returns `403 group_admin_required` with 0 mutations. As A, open Remove confirmation on C and cancel -> C remains active. Confirm removal of C -> centered `member_removed` notice appears, active details update live, C immediately switches to read-only across open tabs with C's removal notice as final event and `"Remove from sidebar"` available. Have A remove Admin B -> succeeds, leaving a valid open 1-member group with sole Admin A able to send messages, add new members, or leave. |
| **V-02** | `US-19` S1–S4, `SC-001`, `SC-002`, `SC-005` | In a 2-member group (Admin A, Regular Member B), verify B sees no promote/demote controls and direct `PATCH .../role` by B returns `403 group_admin_required`. As sole Admin A, trigger `"Step down as Admin"` on own row (and submit direct `PATCH .../role` `{"role":"member"}`) -> blocked with clear sole-Admin explanation (`409 group_last_admin_cannot_demote`). Promote B to `Admin` (no modal) -> both hold `Admin`, `member_promoted` notice appears, B immediately gains Admin controls live. Demote B back to `Regular Member` -> B immediately loses Admin controls live, `member_demoted` notice appears. Re-promote B and have A step down as Admin (`>= 2` Admins) -> succeeds while B remains Admin. |
| **V-03** | `US-20` S1, S4, `SC-003`, `SC-005` | With Admins A & B and Regular Member C, have C open Group Details drawer, click `"Leave group"`, cancel -> C remains active. Confirm Leave -> `member_left` notice appears, C switches immediately to read-only with `"Remove from sidebar"`, stops receiving new messages. Next, have Admin A leave while Admin B remains -> no automatic role transfer occurs; B stays `Admin`. |
| **V-04** | `US-20` S2, S3, `SC-002`, `SC-003`, `SC-005` | Create a group with sole Admin A, Regular Member B (joined earlier), and Regular Member C (joined later, or same-batch tie-breaker). Have A leave voluntarily -> `member_left` notice recorded, Admin transfers automatically and atomically to B (`ORDER BY joined_at, joined_order_seq, user_id`), automatic `member_promoted` (`"B became Admin"`) appears to active members only (strictly excluded from A's read-only view), and B immediately receives Admin controls. Drop a 2-member group to 1 member via Admin leave -> remaining member becomes sole Admin and group stays open. Have that sole remaining Admin leave -> group drops to 0 active members, sole member enters read-only departed state with no promotion. |
| **V-05** | `US-21` S1, `SC-003`, `SC-005` | After B leaves or is removed (while holding unread pre-departure messages and a 2-minute-old own message M3), verify: (1) B's pre-departure `unread_count` is preserved until B opens the group (and clears via `POST .../read` once viewed); (2) header displays frozen pre-departure group name as static non-interactive text without member count, and Group Details drawer is disabled; (3) composer is replaced by `DepartedGroupComposerNotice` with `"Remove from sidebar"`, and edit/delete/reply menus are hidden; (4) direct stale `POST/PATCH/DELETE .../messages` by B returns `403 message_modification_forbidden`; (5) active members rename the group, send messages, and change roles -> B receives 0 live updates, frozen name persists across reload, and sidebar order does not advance. |
| **V-06** | `US-21` S2, `SC-004`, `SC-005` | While B keeps the departed group in their sidebar, active members send M4–M8 (none visible to B). Admin A re-adds B (`POST .../members`) -> B immediately regains active `Regular Member` access across open tabs, sees M1–M3 + departure notice + re-addition notice + M9 onward, and sees **0** of M4–M8 in feed, older-history pagination, quoted previews (when M9 quotes M5), or `US-34` in-conversation search. Repeat a second leave -> gap -> re-join cycle verifying both absence gaps remain 100% excluded. |
| **V-07** | `US-21` S3, `SC-004`, `SC-005` | Have departed user B click `"Remove from sidebar"` (verify both banner and sidebar row menu), cancel confirmation -> group & history intact. Confirm removal -> group disappears immediately from all sidebar filters (`All`, `Groups`, `Unread`) and search across all tabs, closes cleanly if open without `"That conversation is not available."`, and direct URL/API access returns `404 conversation_unavailable`. Active members send M10–M12; Admin A re-adds B -> group reappears live in B's sidebar as active `Regular Member`, starting fresh from re-join onward with **0** discarded pre-departure messages and **0** absence-gap messages visible or searchable. |
| **V-08** | `INV-3`, `INV-9`, `FR-015`, `FR-022`, `SC-002` | Integration test: fire concurrent governance mutations (`Admin A` removes/demotes `Admin B` while `Admin B` simultaneously removes/demotes `Admin A` or leaves) -> row lock serializes mutations so `|ActiveMembers| >= 1 => |ActiveAdmins| >= 1` always holds and stale target fails with `409 group_member_not_active` and 0 duplicate notices. Verify rate-limit bursts return `429 rate_limited` + `Retry-After` and UI surfaces neutral English error alerts without state corruption. |
| **V-09** | `FR-023`, `SC-006` | Verify at `320px` mobile and desktop viewports: zero horizontal overflow (`scrollWidth <= clientWidth`), `>= 44x44px` touch targets on member action menu, `"Leave group"`, `"Remove from sidebar"`, and dialog buttons, focus trap & restoration in `GroupConfirmDialog`, `Escape` closing only the active overlay without deselecting the active conversation, WCAG AA contrast (`>= 4.5:1`), 100% English copy, and 0 prohibited controls. |
