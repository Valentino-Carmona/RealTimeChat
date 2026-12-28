# Quickstart & Validation Guide: Direct Message Hide and Clear

**Feature**: `005-dm-hide-and-clear` | **Date**: 2026-12-27 | **Spec**: [spec.md](spec.md)

This guide covers prerequisites, setup, automated quality gates, and end-to-end validation scenarios (`V-01`–`V-08`) verifying `US-13`, `US-12`, `INV-1`–`INV-8`, and `SC-001`–`SC-007`. Refer to [data-model.md](data-model.md) and [contracts/](contracts/) for schema, REST, WebSocket, and UI specifications.

---

## 1. Prerequisites & Environment Setup

- **Runtime**: Python 3.13+ (`uv`), Node.js 22 LTS (`npm`), Docker (local PostgreSQL 17 via root `docker-compose.yml`).
- **Start local PostgreSQL**:
  ```powershell
  docker compose up -d postgres
  ```
- **Apply Alembic migrations (including `0007_dm_hide_and_clear`)**:
  ```powershell
  cd backend
  uv run alembic upgrade head
  ```
- **Run backend & frontend locally**:
  ```powershell
  # Terminal 1 (backend)
  cd backend
  uv run uvicorn app.main:create_app --factory --reload --port 8000

  # Terminal 2 (frontend)
  cd frontend
  npm run dev
  ```

---

## 2. Automated Quality Gates (CI Parity)

Run from repository root:

```powershell
# Backend gates
cd backend
uv run ruff check app tests
uv run ruff format --check app tests
uv run mypy --strict app tests
uv run alembic upgrade head; uv run alembic downgrade 0006_read_state_temporal_check; uv run alembic upgrade head
uv run pytest --cov=app

# Frontend gates
cd ../frontend
npm run lint
npm run typecheck
npm run test:coverage
npm run test:e2e
```

---

## 3. End-to-End Validation Scenarios (`V-01`–`V-08`)

### V-01. Clear Confirmation Cancel & Draft Preservation (`US-13` AC-1.4, `SC-005`)
- **Setup**: Sign in as user A and user B; exchange 10 messages in `DM(A, B)`. Type `"unsent draft"` in A's composer without sending.
- **Steps**: Open A's DM header menu (`Conversation options`) → select `Clear chat` → dismiss via `Cancel` (and repeat via `Escape` and backdrop click).
- **Expected**: Zero API mutation; all 10 messages, day separators, sidebar preview, unread state, and `"unsent draft"` remain intact; `Escape` closes only the dialog without deselecting the DM; focus returns to `Conversation options`.

### V-02. Permanent Per-User Clear, Sidebar Position & Partner Isolation (`US-13` AC-1.1, AC-1.2, AC-1.3, `SC-001`, `SC-002`, `SC-003`)
- **Setup**: User A has two DMs (DM1 older with 10 messages including unread messages from B; DM2 newer at the top) and types `"unsent draft"` in DM1.
- **Steps**: Open DM1 as A → `Conversation options` → `Clear chat` → confirm `Clear chat`.
- **Expected**:
  - A's DM1 view immediately empties (`0` messages, `0` day separators, no `"Unread messages"` divider, no `"Jump to latest"`, calm empty prompt shown) and `"unsent draft"` is discarded.
  - DM1 stays in A's sidebar below DM2 at its original activity timestamp (no bump to top), with blank preview text and `0` unread badge (removed from `Unread` filter).
  - Reloading, signing out/in, and loading older history pages return `0` pre-clear messages (`GET /api/v1/conversations/{id}/messages` enforces cutoff; `US-34` search UI closes in Sprint 5 `007`).
  - User B still sees all 10 messages, latest preview, and exact prior unread/sidebar state.
  - Sending message 11 from A (then message 12 from B) shows message 11 as the very first message with a fresh day separator on A's side (no stale unread divider), while continuing the 12-message thread on B's side.
  - Clearing an already-empty or already-cleared DM succeeds idempotently without error.

### V-03. Hide DM from Sidebar & Header, Active View Closure & Partner Isolation (`US-12` AC-2.1, `SC-001`, `SC-003`)
- **Setup**: User A and user B have an active DM with messages; A types `"unsent draft"` in the composer.
- **Steps**: Hide `DM(A, B)` from the sidebar row action menu while unselected; reopen and hide again from the open DM header menu (`Conversation options` → `Hide chat`) on both desktop (`1280x720`) and mobile (`390x844`).
- **Expected**:
  - `DM(A, B)` disappears immediately from `All`, `Direct messages`, `Groups`, and `Unread` filters and from the `Conversations` section of sidebar search.
  - Hiding while open immediately closes the active view (desktop empty state / mobile conversation list) with **zero** `"That conversation is not available."` notice and discards `"unsent draft"`.
  - User B's sidebar and full history remain 100% unaffected.

### V-04. Reopen Hidden DM via Search & Direct Link (Un-cleared vs. Cleared) (`US-12` AC-2.2, `SC-002`, `SC-006`)
- **Setup**: User A hides `DM(A, B)` while it has 3 unread messages from B.
- **Steps**: Search for B in A's sidebar search → verify B appears under `People` (not `Conversations`) → select B. Repeat after A clears then hides `DM(A, B)`, and also test navigating directly to `/conversations/{dmId}`.
- **Expected**:
  - Reopening un-cleared hidden DM restores the exact existing thread (zero duplicates) to A's sidebar with all prior messages, 3 unread messages, and `"Unread messages"` divider intact.
  - Reopening cleared+hidden DM restores the exact existing thread to A's sidebar completely empty (permanent clear cutoff preserved).

### V-05. Automatic Reappearance on Incoming Message & Preserved Unread Count (`US-12` AC-2.3, `SC-006`)
- **Setup**: User A has 3 unread messages in `DM(A, B)` and hides it without opening or clearing.
- **Steps**: User B sends 1 new message in `DM(A, B)`.
- **Expected**: `DM(A, B)` automatically reappears at the top of A's sidebar without reload, displaying B's new message preview and unread count badge `4` (`3 + 1`).

### V-06. Multi-Device & Multi-Tab Live Convergence (`SC-004`)
- **Setup**: User A has two browser tabs (Tab 1 and Tab 2) open simultaneously on `DM(A, B)`; user B has a third session open.
- **Steps**:
  1. Clear `DM(A, B)` in Tab 1 → verify Tab 2's feed empties, sidebar preview clears, unread resets to `0`, and composer draft clears without reload; B sees zero change.
  2. Hide `DM(A, B)` in Tab 1 → verify Tab 2 removes the row from its sidebar and closes its active view cleanly without `"That conversation is not available."`; B sees zero change.
  3. Open another DM in Tab 2, then reopen `DM(A, B)` via search in Tab 1 → verify `DM(A, B)` reappears live in Tab 2's sidebar without forcing Tab 2 to switch away from its active open conversation.

### V-07. Authorization, Offline Error Handling & Rate Limiting (`SC-007`)
- **Steps**:
  - Attempt `POST /api/v1/conversations/{id}/hide` and `/clear` as an unauthenticated client, a revoked session, and a signed-in non-participant C → verify `401 unauthorized` or `404 conversation_unavailable` with zero mutation and zero existence leakage.
  - Simulate network offline/failure during Hide and Clear in the UI → verify honest English `role="alert"` error notice appears on both desktop and mobile and local messages/sidebar/draft remain untouched.
  - Burst Hide (`>30/60s`) and Clear (`>10/60s`) requests → verify `429 rate_limited` with `Retry-After` and neutral notice.

### V-08. Responsive `320px` Layout & WCAG 2.2 AA Accessibility (`SC-007`)
- **Steps**: Verify sidebar row action menu, DM header menu, and `ClearConversationDialog` at `1280x720`, `390x844`, and `320x640`.
- **Expected**: `0` horizontal overflow (`scrollWidth <= clientWidth`), all primary controls `>= 44x44px`, keyboard navigation (`ArrowDown`/`ArrowUp`/`Tab`/`Shift+Tab`/`Escape`), focus trap & restoration in dialog, `>= 4.5:1` contrast, 100% English copy, zero prohibited controls.
