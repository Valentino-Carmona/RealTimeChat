# Quickstart & Validation Guide: Blocking and Privacy

**Feature**: `006-blocking-and-privacy` | **Date**: 2026-12-27 | **Spec**: [spec.md](spec.md)

This guide defines the prerequisites, local execution commands, CI quality gates, and end-to-end verification scenarios (`V-01`–`V-09`) proving `US-06`, `US-08`, and `US-09` meet `SC-001`–`SC-008`. See [data-model.md](data-model.md), [contracts/rest-api.md](contracts/rest-api.md), [contracts/websocket-protocol.md](contracts/websocket-protocol.md), [contracts/blocking-domain-port.md](contracts/blocking-domain-port.md), and [contracts/ui-routes.md](contracts/ui-routes.md) for authoritative schemas and UI contracts.

---

## 1. Prerequisites & Local Setup

- PostgreSQL 17 running via root `docker-compose.yml` (`docker compose up -d postgres`).
- Backend dependencies installed via `uv sync` in `backend/` (Python 3.13+, zero new packages).
- Frontend dependencies installed via `npm ci` in `frontend/` (Node.js 22 LTS, zero new packages).
- Alembic migrations applied through `0008_blocking_and_privacy` (including `0007_dm_hide_and_clear` from `005`):
  ```bash
  cd backend
  uv run alembic upgrade head
  ```

---

## 2. Automated Verification Commands (CI Parity)

### Backend Gates
```bash
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy --strict app tests
uv run alembic downgrade 0007_dm_hide_and_clear && uv run alembic upgrade head
uv run pytest --cov=app
```

### Frontend Gates
```bash
cd frontend
npm run lint
npm run typecheck
npm run test:coverage
npm run test:e2e
```

---

## 3. End-to-End Validation Scenarios (`V-01`–`V-09`)

| ID | Covers | Scenario & Expected Outcome |
| --- | --- | --- |
| **V-01** | `US-06` (`AC-1.1`, `AC-1.2`), `SC-001`, `SC-003`, `SC-004` | **Entry points, modal cancel no-op & confirmed discreet block**: Sign in as A and B with pre-block messages in `DM(A, B)` (including an unread message for A). Open B's partner profile popover from the DM header identity trigger and verify `"View profile"` + `"Block"` in the DM header menu. Type an unsent draft in A's composer, open Block confirmation modal, dismiss via `Cancel` / `Escape` / backdrop -> verify 0 API mutation, composer and draft untouched. Re-open Block modal and confirm -> verify A's draft is discarded, composer is completely replaced by `BlockedComposerNotice` with `Unblock` button (no `<textarea>` or `Send` button), A's sidebar row is visually unchanged (no `"Blocked"` badge) with pre-block unread state preserved, pre-block messages remain visible to both A and B, direct `POST .../messages` by A returns `403 conversation_blocked`, and B receives 0 notifications, 0 errors, and 0 WS events. |
| **V-02** | `US-06` (`AC-1.1`), `US-09` (`AC-2.2`), `SC-001`, `SC-002` | **Isolated blocked-period sends & zero retroactive delivery**: While A blocks B, have B send two messages in `DM(A, B)`. Verify B sees 0 block errors, both messages appear normally in B's feed and B's sidebar preview/timestamp (and survive reload), while A's feed, older-history pagination, sidebar preview, activity timestamp, unread count, and live WS stream receive 0 updates. Have A unblock B -> verify neither blocked-period message ever appears for A (during or after reload), both remain permanently visible in B's feed, pre-block history remains intact for both, and new post-unblock messages exchange normally in both directions. |
| **V-03** | `US-09` (`AC-2.1`, `AC-2.3`), `SC-004` | **Direct Unblock across all three entry points**: Verify unblocking works directly with **no** extra confirmation modal from: (a) `BlockedComposerNotice` `Unblock` button, (b) DM header menu `"Unblock"` / `PartnerProfilePopover` `Unblock`, and (c) Account Settings -> Blocked users `Unblock` button. Verify B is immediately removed from A's Blocked users list, A's composer is restored, B receives 0 notifications/events, and pre-block history stays intact. |
| **V-04** | `US-08` (`AC-3.1`–`AC-3.3`), `SC-005` | **Blocked users list, empty state & live `US-04` display-name updates**: With 0 blocked users, open `/settings` -> verify calm English empty state (`No blocked users`). Block B (`"Sam"`) and C -> verify both appear in Blocked users with live `display_name`, original-casing `@username`, and `Unblock` button. Have B update display name to `"Samantha"` (and test consecutive internal spaces) -> verify A's Blocked users list, DM header, and partner profile popover display `"Samantha"` alongside unchanged `@username`. Unblock last user -> verify empty state returns immediately. |
| **V-05** | `US-06`, `US-09`, `SC-007` | **Mutual blocking & asymmetric unblock without leakage**: A blocks B AND B blocks A -> both see their own `BlockedComposerNotice`, both appear in each other's Blocked users lists, neither can send. A unblocks B while B's block remains active -> B disappears from A's Blocked users list and A's composer returns without revealing B's block; any new DM A sends is persisted strictly isolated to A (`visible_only_to_user_id = A`) and never reaches B even after B later unblocks A. |
| **V-06** | `US-06`, `005` Interop, `SC-003` | **`005` Hide & Clear interoperability**: While A blocks B, A hides `DM(A, B)` -> B sends a message -> verify `DM(A, B)` NEVER resurfaces in A's sidebar (`is_hidden` stays `true`, 0 unread bump). A searches for B in sidebar search (`People`), reopens `DM(A, B)` -> verify blocked notice + pre-block history appear. A clears `DM(A, B)` -> verify A's pre-block messages clear while block stays active and B's history stays intact. |
| **V-07** | `FR-021`, `FR-022`, `SC-006` | **Durability & acting-user-only multi-tab convergence**: Open two sessions for A (Tab 1 in DM, Tab 2 in `/settings`) and one session for B. Block B in Tab 1 -> verify Tab 2's Blocked users list updates live without reload and B receives 0 WS frames. Unblock B in Tab 2 -> verify Tab 1's composer restores live without reload and B receives 0 WS frames. Reload and sign out/in -> verify durable PostgreSQL state. |
| **V-08** | `FR-001`, `FR-002`, `FR-011`, `FR-012`, `FR-017`, `FR-024`, `SC-007` | **Backend authorization, idempotency, rate limits & cross-sprint port**: Integration tests verifying: unauthenticated/revoked `401`; self-block `400 self_block_not_allowed`; non-existent/malformed `404 user_unavailable`; idempotent repeat `PUT`/`DELETE /api/v1/blocks/{id}` (`200 OK`, no duplicates, no duplicate WS events); `429 rate_limited` + `Retry-After` after `20/60s`; and `BlockingQueryPort` (`is_blocked`, `is_blocked_between`, `get_block_state_between`, `get_blocked_partner_ids`) covering `007`/`008`/`010` contract invariants. |
| **V-09** | `FR-023`, `FR-025`, `SC-008` | **Offline failure honesty, `320px` responsive & WCAG 2.2 AA**: Simulate network failure on Block/Unblock -> verify honest English `role="alert"` notice with local state preserved. Verify desktop (`1280x720`) and mobile (`390x844`, `320x640`) zero horizontal overflow, `>= 44x44px` primary touch targets, focus trap + focus restoration in `BlockUserDialog`, `Escape` closing only active popover/menu/dialog without deselecting DM, `002` mobile heading focus preserved, 100% English copy, and 0 prohibited controls. |
