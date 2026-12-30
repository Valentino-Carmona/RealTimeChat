# Quickstart Validation Guide: Presence, Typing Indicators, and Delivery/Read Receipts

**Feature**: `010-presence-typing-and-receipts`  
**Date**: 2026-12-30  
**Spec**: [spec.md](spec.md) · **Data Model**: [data-model.md](data-model.md) · **Contracts**: [contracts/rest-api.md](contracts/rest-api.md), [contracts/websocket-protocol.md](contracts/websocket-protocol.md), [contracts/ui-routes.md](contracts/ui-routes.md)

---

## 1. Prerequisites & Setup

1. Start local PostgreSQL 17:
   ```bash
   docker compose up -d db
   ```
2. Apply Alembic migrations (including `0015_presence_and_receipts`) and verify round-trip:
   ```bash
   cd backend
   uv run alembic upgrade head
   uv run alembic downgrade -1
   uv run alembic upgrade head
   ```
3. Run full backend quality gates:
   ```bash
   cd backend
   uv run ruff check .
   uv run ruff format --check .
   uv run mypy --strict app tests
   uv run pytest --cov=app
   ```
4. Run full frontend quality gates:
   ```bash
   cd frontend
   npm run lint
   npm run typecheck
   npm run test:coverage
   npm run test:e2e -- tests/e2e/presence-typing-and-receipts.spec.ts
   ```

---

## 2. End-to-End Validation Scenarios (`V-01`–`V-08`)

### `V-01`: DM Delivery & Read Receipts — Offline Hold & Live Progression (`US-37` S1–S2, `SC-001`, `SC-003`, `SC-005`)
- **Setup**: User A signed in with `DM(A, B)` open; User B completely offline (`0` active sessions).
- **Steps**:
  1. User A sends `"Hello offline B"`. Verify bubble displays single-check icon with accessible label/tooltip `"Sent"` and holds at `"Sent"` while B stays offline.
  2. Sign User B in (landing on `/` without opening `DM(A, B)`). Verify User A's bubble updates live without reload (<2s) to muted double-check icon labeled `"Delivered"`.
  3. Have User B open `DM(A, B)`. Verify User A's bubble updates live without reload (<2s) to accent-highlighted double-check icon labeled `"Read"`.
  4. Reload both tabs and verify `"Read"` persists durably and never regresses backward (`SC-006`).

### `V-02`: Group Receipts, Partial Read, Departure Recalculation & Solo Boundary (`US-38` S1–S2, `SC-001`, `SC-003`, `SC-004`)
- **Setup**: Active group G with online members A, B, and C (B and C on `/`).
- **Steps**:
  1. User A sends `m1`. Verify `m1` progresses `"Sent"` -> `"Delivered"` once reached by B and C.
  2. Only User B opens G. Verify `m1` remains `"Delivered"` on User A's screen (not `"Read"`).
  3. User C opens G. Verify `m1` updates live (<2s) to `"Read"`.
  4. With B and C back on `/`, User A sends `m2` (`"Delivered"`). Only User B opens G (`m2` stays `"Delivered"`). User C leaves G (or is removed by A). Verify `m2` transitions immediately live (<2s) to `"Read"` without reload.
  5. Add new member D after `m1`/`m2`; verify D is excluded from `m1`/`m2` receipt calculations.
  6. In a 1-member group (sole Admin A), send `m3`; verify `m3` remains `"Sent"` (never falsely `"Read"`).

### `V-03`: Group Message Details Drawer, Permanent Access & Live Updates (`US-38` S3, `SC-004`, `SC-005`, `SC-006`)
- **Setup**: Active group G with members A, B, C; A sent `m1` (read by B, unread by C).
- **Steps**:
  1. Open `"Message actions"` on A's bubble `m1` -> click `"Message details"`. Verify right-anchored drawer opens showing B under `"Read by"` with live `display_name`, `@username`, and exact local 24-hour date/time, and C under `"Not yet read"` with live `display_name` and `@username`.
  2. Keep drawer open while C opens G -> verify C moves live from `"Not yet read"` to `"Read by"` with exact timestamp without reload.
  3. On a message older than 15 minutes (where `"Edit"` and `"Delete"` are absent), verify `"Message details"` remains available in the sender's menu.
  4. Verify non-sender B cannot open `"Message details"` on A's message (menu item absent; direct `GET .../details` returns `403 message_details_forbidden`).
  5. Verify deleted messages and system notices display no receipt icon and no `"Message details"` option; deleting an inspected message in another tab updates/closes the open drawer cleanly.

### `V-04`: DM Header 3-Line Stack & Multi-Session Online / Last Seen (`US-14` S1–S3, `SC-001`, `SC-005`, `SC-006`)
- **Setup**: Unblocked `DM(A, B)`; User B signed in across Tab 1 and Tab 2.
- **Steps**:
  1. User A opens `DM(A, B)`. Verify header shows 3 stacked lines: Line 1 `display_name`, Line 2 `"Online"`, Line 3 `@username` (and `"Online"` does NOT appear in sidebar rows or group headers).
  2. Close User B's Tab 1 while Tab 2 remains open. Verify User A still sees `"Online"`.
  3. Sign out or close User B's Tab 2 (last session). Verify User A's DM header updates live without reload (<2s) to `"Last seen Today, HH:MM"` (24-hour local format).
  4. Reload User A's page and verify `"Last seen ..."` persists durably from PostgreSQL.
  5. Sign User B back in and verify User A's header transitions live back to `"Online"`.

### `V-05`: Live Typing Indicators in DMs and Groups — Dual Placement & Clearing (`US-36` S1–S3, `SC-001`, `SC-005`)
- **Setup**: Unblocked `DM(A, B)` open for both; active group G with 4 members (A, B, C, D) open for all.
- **Steps**:
  1. In `DM(A, B)`, Alex (A) starts typing. Verify B sees `"Alex is typing..."` simultaneously in the DM header Line 2 AND in the ephemeral left-aligned bottom bubble, while A never sees their own indicator (including in a second tab of A).
  2. Alex pauses typing (>3.5s), clears the draft, or sends the message -> verify the header restores `"Online"` and the ephemeral bubble disappears promptly (replaced in place by the sent message on send).
  3. In group G, 1 member types -> others see `"[Name] is typing..."`; 2 members type -> `"[Name 1] and [Name 2] are typing..."`; 3 members type -> `"Several people are typing..."` (in header subtitle replacing `"4 members"` AND bottom bubble).
  4. Scroll upward in G while others start typing -> verify viewport is NOT yanked downward.
  5. Have an actively typing member leave or be removed from G -> verify their typing state clears immediately for remaining active members.

### `V-06`: Bidirectional Block Privacy & Blocked-Send `Sent` Isolation (`US-14` S4, `US-36` S4, `US-06` continuity, `SC-002`)
- **Setup**: `DM(A, B)` open for both while B is `"Online"` and typing.
- **Steps**:
  1. User A blocks User B (`PUT /api/v1/blocks/{B}`). Verify promptly without reload: Line 2 (`"Online"` / `"Last seen"` / typing) collapses cleanly for BOTH A and B, while Line 1 (`display_name`) and `@username` remain visible and B receives zero block errors or notifications.
  2. User B types in `DM(A, B)` -> verify zero typing indicator appears to A.
  3. User B sends a message while blocked -> verify it shows `"Sent"` on B's screen and NEVER transitions to `"Delivered"` or `"Read"` even while A is online, opens `DM(A, B)`, and later unblocks B (`DELETE /api/v1/blocks/{B}`).
  4. Verify upon unblock (with no reverse block) that presence (`"Online"` / `"Last seen"`) and typing indicators restore live without reload.
  5. Verify mutual blocking + single-direction unblock keeps presence and typing hidden bidirectionally without disclosing the reverse block.

### `V-07`: Shared-Group Continuity Under Active Block (`008` `INV-7`, `spec.md` §`Clarifications`)
- **Setup**: User A blocks User B, and both are active members of shared group G.
- **Steps**:
  1. Verify typing indicators, `Sent`/`Delivered`/`Read` receipts, and group `"Message details"` continue working normally between A and B inside G while DM presence and typing remain bidirectionally suppressed.

### `V-08`: Security, Rate Limits, Responsive `320px` & WCAG 2.2 AA (`SC-006`)
- **Steps**:
  1. Verify unauthenticated/revoked requests to `GET .../details` return `401` and non-member/departed requests return `404 conversation_unavailable`.
  2. Verify burst requests to `GET .../details` return `429 rate_limited` + `Retry-After` and burst `typing_start` WS frames are throttled without crashing the socket.
  3. Verify at `320px` mobile width: `0` horizontal overflow across DM 3-line header, typing bubble, receipt icons, and full-width `MessageDetailsDrawer`, all primary interactive controls `>= 44x44px`, contrast `>= 4.5:1`, `Escape` closes `MessageDetailsDrawer` without deselecting the active conversation, and zero prohibited controls exist.
