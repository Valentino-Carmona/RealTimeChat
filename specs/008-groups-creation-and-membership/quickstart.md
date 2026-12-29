# Quickstart & Validation Guide: Groups Creation and Membership

**Feature**: `008-groups-creation-and-membership`  
**Date**: 2026-12-29  
**Spec**: [spec.md](spec.md) · **Data Model**: [data-model.md](data-model.md) · **Contracts**: [rest-api.md](contracts/rest-api.md), [websocket-protocol.md](contracts/websocket-protocol.md), [ui-routes.md](contracts/ui-routes.md)

---

## 1. Prerequisites & Environment Setup

- Docker Desktop (PostgreSQL 17 via root `docker-compose.yml`), Python 3.13+ with `uv`, Node.js 22 LTS with `npm`.
- Zero new Python packages, zero new npm packages, and zero new environment variables are required beyond `001`–`007`.

```powershell
# 1. Start local PostgreSQL
docker compose up -d postgres

# 2. Apply Alembic migrations (including 0011_groups_creation_and_membership)
cd backend
uv run alembic upgrade head
# Verify clean downgrade/upgrade round-trip on local dev/test DB:
uv run alembic downgrade -1
uv run alembic upgrade head
```

---

## 2. CI Quality Gate Commands

### Backend (`backend/`)

```powershell
uv run ruff check app tests alembic
uv run ruff format --check app tests alembic
uv run mypy --strict app tests
uv run pytest --cov=app
```

### Frontend (`frontend/`)

```powershell
npm run lint
npm run typecheck
npm run test:coverage
npm run test:e2e
```

---

## 3. End-to-End Validation Scenarios (`V-01`–`V-09`)

Each scenario verifies specific User Stories (`US-15`, `US-16`, `US-17`, `US-22`, `US-07`) and Success Criteria (`SC-001`–`SC-006`) against real PostgreSQL, live WebSockets, and Chromium (desktop + `320px` mobile).

| ID | Target `US` / `SC` | Validation Steps & Expected Outcome |
| --- | --- | --- |
| **V-01** | `US-15` (S1–S3) · `SC-001`, `SC-002`, `SC-004` | Sign in as Elena (Tab 1) and Marco (Tab 2). In Tab 1, open `"New group"`. Attempt empty/whitespace name, 101-char name, 501-char description, 0 selected users, and 100 selected users (via API integration test for 101 total) -> each rejected with clear limit message and 0 groups created. Create `"Study Group"` with description `"Algorithms"` and Marco selected -> `201 Created`, group opens for Elena, `"Elena created the group"` centered system notice appears, group appears live in both sidebars (`All` and `Groups`, `unread_count == 0`), Elena is `Admin` and Marco is `Regular Member`. |
| **V-02** | `US-15` S4, `US-07` S1 · `SC-002` | Have Alice block Bob (`US-06`). Bob attempts to create a new group including Alice (and also `{Alice, Charlie}`) -> rejected atomically (`403 group_member_not_allowed`), displays discreet neutral refusal notice (`"Some selected users cannot be added to this group."`) with 0 block disclosure, creates 0 groups (Charlie receives nothing). Alice unblocks Bob -> Bob creates group with Alice successfully. |
| **V-03** | `US-16` (S1–S4) · `SC-001`, `SC-002`, `SC-004` | In `"Study Group"` (Elena `Admin`, Marco `Regular Member`): Marco opens group details -> zero edit controls; direct `PATCH .../group` by Marco returns `403 group_admin_required`. Elena submits empty name / 101-char name / 501-char description -> `422` leaving prior values intact. Elena renames to `"Algorithms Study"` -> header, sidebar, combined search, and Marco's open group details drawer update live without reload; `"Elena renamed the group to Algorithms Study"` centered notice appears and bumps group to top of sidebar without incrementing `unread_count`. Elena updates description, then clears it to `""` -> Marco's open drawer updates live to new description and then `"No description set."` without emitting a system notice or changing sidebar position/timestamp. |
| **V-04** | `US-17` (S1, S3, S5) · `SC-001`, `SC-003`, `SC-004` | Send 5 messages in `"Algorithms Study"` (`"prejoin-secret-1"`..`"prejoin-secret-5"`). Verify Marco (`Regular Member`) sees no `"Add members"` control and direct `POST .../members` returns `403`. As Elena (`Admin`), open `"Add members"` -> Elena and Marco cannot be added again (and direct duplicate `POST` returns `409`). Add Lucia -> Lucia joins as `Regular Member`, `"Elena added Lucia"` centered notice appears (and if adding Lucia + Sofia in one batch, two separate centered notices appear), group appears live in Lucia's sidebar, and Lucia sees **0** of the 5 pre-join messages in initial feed, older-page pagination, and in-conversation search (`US-34` for `"prejoin-secret"` returns `0` matches). If Elena quotes a pre-join message after Lucia joins, Lucia sees an unavailable quote snippet (`is_visible_to_viewer = false`) and cannot jump to or read the pre-join text. |
| **V-05** | `US-17` S2 · `SC-002` | Seed a group with 99 active members (integration test). Fire two concurrent `POST .../members` requests by Admins adding two different users (and also test a 100-member group adding 1 user, and a 98-member group adding 3 users) -> server row-lock ensures final active member count never exceeds `100`, rejecting overflow atomically with `409 group_member_limit_reached` (`"This group has reached its 100-member limit."`). |
| **V-06** | `US-17` S4, `US-07` (S2, S3) · `SC-002`, `SC-005` | Alice blocks Elena. Elena (`Admin` of a group without Alice) attempts to add `{Alice, Charlie}` -> rejected atomically (`403 group_member_not_allowed`), discreet neutral notice, 0 members added, 0 notices created. Inside an existing shared group where Alice and Elena were already members before the block: both continue sending, receiving, editing (within 15 min), deleting (within 15 min), quoting, searching, and viewing all messages and system notices normally with 0 interruptions. |
| **V-07** | `US-22` (S1–S3), `US-04` · `SC-001`, `SC-004`, `SC-006` | Active member clicks interactive group name in header (no separate info icon) -> `GroupDetailsDrawer` opens on right (full-width on mobile) showing group name, description or `"No description set."`, `"X / 100 members"`, and sorted member list (`Admin` badges first, then `Regular Member`, with live `display_name` and immutable `@username`). Keep drawer open while Admin renames group, updates description, and adds a member -> updates live without reload. Member updates account `display_name` (`US-04`) -> member list, left-aligned group bubbles, and system notices reflect updated name while `@username` stays unchanged. Verify in integration test that a member with `status != 'active'` receives 0 live WS group events (`FR-019` Sprint 7 readiness). |
| **V-08** | `US-29`, `US-31`–`US-34` · `SC-004`, `SC-006` | Exchange messages in a group -> other members' left-aligned bubbles display live `display_name` above text; own right-aligned bubbles omit sender name; sidebar shows `"You: <text>"` for own latest message, `"<Sender>: <text>"` for others', `"This message was deleted"` when deleted, and raw notice text for system notices. System notices cannot be edited, deleted, or quoted, and do not increment `unread_count` or show `"Unread messages"` divider. Reload and sign-out/sign-in confirm 100% durable persistence. |
| **V-09** | `INV-1`, `INV-10` · `SC-002`, `SC-006` | Non-member requesting `GET .../group`, `PATCH .../group`, `POST .../members`, `GET .../messages`, or `GET .../messages/search` receives identical `404 conversation_unavailable` (`"That conversation is not available."`) as a random UUID (`existence_leakage == 0`). Burst `create_group` / `update_group` / `add_members` triggers `429 rate_limited` + `Retry-After`. On `320px` mobile and desktop viewports: `0` horizontal overflow, primary buttons `>= 44x44px`, focus trap/restore in `CreateGroupModal` and `GroupDetailsDrawer`, `Escape` closes active overlay without deselecting conversation, `0` prohibited controls, 100% English copy. |
