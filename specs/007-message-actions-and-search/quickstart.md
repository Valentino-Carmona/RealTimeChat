# Quickstart Validation Guide: Message Actions and Search

**Feature**: `007-message-actions-and-search` | **Date**: 2026-12-28 | **Spec**: [spec.md](spec.md)

Executable end-to-end validation guide proving `US-31`, `US-32`, `US-33`, and `US-34` and `SC-001`–`SC-006` against real PostgreSQL, FastAPI WebSockets, and Playwright Chromium. Refer to [data-model.md](data-model.md), [contracts/rest-api.md](contracts/rest-api.md), [contracts/websocket-protocol.md](contracts/websocket-protocol.md), and [contracts/ui-routes.md](contracts/ui-routes.md) for schema and contract details.

---

## 1. Prerequisites & Local Environment Setup

1. Start local PostgreSQL 17:
   ```bash
   docker compose up -d postgres
   ```
2. Apply migrations through `0009_message_actions_and_search` and verify round-trip:
   ```bash
   cd backend
   uv run alembic upgrade head
   uv run alembic downgrade -1
   uv run alembic upgrade head
   ```
3. Run backend quality & test gates:
   ```bash
   cd backend
   uv run ruff check .
   uv run ruff format --check .
   uv run mypy --strict app tests
   uv run pytest --cov=app
   ```
4. Run frontend quality & unit test gates:
   ```bash
   cd frontend
   npm run lint
   npm run typecheck
   npm run test:coverage
   ```
5. Run Playwright E2E suite (against live test-mode backend + real PostgreSQL):
   ```bash
   cd frontend
   npm run test:e2e
   ```

---

## 2. End-to-End Validation Scenarios (`V-01`–`V-10`)

| ID | User Story / SC | Scenario & Expected Outcome |
| --- | --- | --- |
| **V-01** | `US-31` S1, S3 · `SC-001`, `SC-002` | **Edit within 15 minutes, live sync, sidebar preview & validation**: User A sends `"Meet at 4"` in a DM with User B (User A open in 2 tabs, User B in 1 tab). User A opens Edit, submits `"   "` and a 2,001-char string → both rejected with `"Meet at 4"` intact. User A submits `"Meet at 4"` (identical trimmed text) → exits edit mode cleanly with zero `"Edited"` label. User A edits to `"Meet at 5 https://example.com *bold*"` → stays in original chronological position, shows `"Edited"`, literal `*bold*`, clickable plain-text link (0 preview cards), updates live across User A Tab 2 and User B without reload, updates sidebar preview live (`"You: Meet at 5 ..."` for A, `"Meet at 5 ..."` for B), and persists across reload. |
| **V-02** | `US-31` S2, `US-32` S2 · `SC-001` | **Fixed 15-minute UTC window & late submission rejection**: Seed a message sent by User A 16 minutes ago (via `POST /api/v1/__test__/seed-messages`). Verify Edit and Delete are unavailable in the message action menu. Direct `PATCH` and `DELETE` requests (and a message edited at minute 10 then tested at minute 16) are rejected with `409 message_window_expired` (`"The 15-minute window to edit or delete this message has passed."`) leaving the message intact. |
| **V-03** | `US-32` S1 · `SC-001`, `SC-002` | **Delete within 15 minutes, confirmation cancel, terminal state & sidebar preview**: User A sends `"Mistake"` in DM with User B. User A clicks Delete → clicks Cancel (and `Escape`) → message remains intact. User A clicks Delete → confirms `"Delete"` → bubble immediately becomes `"This message was deleted"` in place for User A (both tabs) and User B without reload; sidebar preview updates live to `"This message was deleted"` **without** `"You: "` prefix for both users; action menu disappears; direct `PATCH`, `DELETE`, and `POST` quoting that message are rejected (`409` / `400`); persists across reload. |
| **V-04** | `US-31` S4, `US-32` S3 · `SC-001` | **Authorship & discreet blocked-DM lock**: User B cannot see Edit/Delete on User A's messages (direct API returns `403 message_modification_forbidden`). User A blocks User B 2 minutes after exchanging messages: on User A's screen (blocker), blocked notice replaces composer and Edit/Delete are unavailable; on User B's screen (blocked user), zero block disclosure appears, Edit/Delete are hidden on prior messages, and direct `PATCH`/`DELETE` returns `403 message_modification_forbidden` (`"This message cannot be modified."`). Unit/integration tests also verify `ParticipantVisibility.is_read_only = True` rejects edit/delete/reply (`403`) for Sprint 7 handoff. |
| **V-05** | `US-33` S1, S4 · `SC-004` | **Quoted reply draft, cancellation, `"You"` vs live `display_name`, & switch preservation**: User B selects Reply on User A's message → quote preview shows User A's `display_name` + snippet above composer. User B types `"Draft text"` and clicks Cancel reply (`×`) → preview disappears, `"Draft text"` stays intact and sends as standalone. User B selects Reply on User A's message again, switches to another DM and back → reply target and draft are preserved in memory. User B sends reply → bubble shows User A's name + snippet for B and `"You"` + snippet for A; updates live without reload. Also verify blocked user B can discreetly send a quoted reply isolated strictly to B (`visible_only_to_user_id = B`, never reaching blocker A). |
| **V-06** | `US-33` S2, S3 · `SC-002`, `SC-004` | **Cross-page jump-and-highlight & live original edit/delete updates**: Seed 60 messages in DM so original message `m1` sits on page 2. User B replies to `m1` on page 1. Clicking the quoted preview auto-loads page 2, scrolls smoothly to `m1`, and highlights `m1` briefly. User A edits `m1` within 15 minutes → User B's quoted preview updates live. User A deletes `m1` within 15 minutes → User B's quoted preview updates live to `"This message was deleted"` with zero original text exposed. Verify that when User A clears their DM (`005`) and User B replies quoting a pre-clear message, User A sees `"Original message unavailable"` and clicking never exposes cleared history. |
| **V-07** | `US-34` S1, S3 · `SC-005` | **In-conversation search, match stepping across pages, literal chars, & zero matches**: Seed 60+ messages including 3 occurrences of `"deadline 100%_test"` (mixed casing, spanning older pages). Open in-conversation search, type `"deadline 100%_test"` → displays `"1 of 3"`, highlights matching text in `<mark>` in context; clicking Next/Previous steps `"1 of 3"` → `"2 of 3"` → `"3 of 3"` (auto-loading older pages and scrolling each match into view). Empty/whitespace query runs zero searches. Query `"nonexistent-xyz"` displays `"No matches found"` with Next/Previous disabled. Closing search or switching conversations clears highlights cleanly. |
| **V-08** | `US-34` S2, S4 · `SC-003` | **Strict visibility boundaries & zero global search**: Delete one of the 3 `"deadline"` messages → searching `"deadline"` returns `"1 of 2"`, and searching `"This message was deleted"` or `"deleted"` returns `"No matches found"`. User A clears the DM (`005`) → searching `"deadline"` inside that DM returns `"No matches found"` for User A while User B still gets `"1 of 2"`. Isolated blocked-period sends by B are searchable by B and return 0 matches for blocker A. Typing `"deadline"` into the sidebar search (`004` `US-26`) returns zero message-body matches from any conversation. |
| **V-09** | `FR-001`, `FR-025` · `SC-001`, `SC-006` | **Auth isolation, offline/transient errors & rate limiting**: Unauthenticated, revoked-session, and non-participant `PATCH`/`DELETE`/`GET .../search` requests return `401` / `404 conversation_unavailable` with zero leakage. Bursting edit (>20/60s), delete (>20/60s), and search (>30/60s) returns `429 rate_limited` + `Retry-After` and displays a neutral retry-later notice without corrupting text or drafts. Simulated network failure displays an honest English error notice preserving drafts and prior text. |
| **V-10** | `FR-026` · `SC-006` | **WCAG 2.2 AA, `320px` responsive layout, `Escape` isolation & text-only scope**: At `1280x800` and `320x667`, verify `scrollWidth <= clientWidth` with action menu, inline editor, `DeleteMessageDialog`, `QuotedReplyBanner`, and `ConversationSearchBar` open; verify `>= 44x44px` primary touch targets, focus trap & restoration in `DeleteMessageDialog`, `Escape` closing strictly the active overlay/editor/search without deselecting the conversation, contrast `>= 4.5:1`, 100% English copy, and zero prohibited controls. |

---

## 3. Cross-Sprint Group Handoff Notes (`A-004`)

- **Sprint 6 (`008-groups-creation-and-membership`)**: Attach group `joined_at` visibility interval to `apply_message_visibility_cutoff` and verify pre-join messages are excluded from `GET .../messages/search` and quoted-original jumps.
- **Sprint 7 (`009-groups-governance-and-departures`)**: Set `ParticipantVisibility.is_read_only = True` for departed/removed group members (driving `can_modify_messages = False` and `403 message_modification_forbidden`) and attach absence-gap intervals to `apply_message_visibility_cutoff`.
