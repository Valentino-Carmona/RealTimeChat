# Implementation Plan: Message Actions and Search

**Branch**: `007-message-actions-and-search` | **Date**: 2026-12-28 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/007-message-actions-and-search/spec.md` (covering `US-31`, `US-32`, `US-33`, and `US-34`, 18 SP, Sprint 5)

## Summary

`007-message-actions-and-search` builds directly on `001`–`006` to complete full in-conversation message interactions: author-only 15-minute message editing with `"Edited"` badge and identical-text no-op handling (`US-31`), author-only 15-minute terminal deletion replacing text in place with `"This message was deleted"` (`US-32`), quoted replies with `"You"` vs live `display_name` headers, cross-page jump-and-highlight, and live original edit/delete synchronization (`US-33`), and visibility-bounded single-conversation literal substring search with `"X of Y"` match navigation and in-context highlighting (`US-34`).

The backend extends the existing FastAPI modular monolith (`messaging`, `conversations`, `realtime`, keeping the strictly acyclic DAG `messaging -> conversations -> blocking -> realtime -> accounts`) via Alembic migration `0009_message_actions_and_search.py` (`down_revision = "0008_blocking_and_privacy"`), adding `edited_at`, `deleted_at`, and `quoted_message_id` (plus partial index `idx_messages_quoted_message_id` and terminal body-erasure check constraint) to `messages`. Three new authenticated endpoints (`PATCH .../messages/{id}`, `DELETE .../messages/{id}`, `GET .../messages/search`) plus backward-compatible extensions to `POST/GET .../messages` and `GET /conversations*` enforce the fixed 15-minute UTC window under row-level locks, discreet blocked-DM and departed-group read-only locks via `BlockingQueryPort` and `ParticipantVisibility.is_read_only`, and unified visibility filtering via `apply_message_visibility_cutoff`, activating `004`'s `message_edited` and `message_deleted` `v: 1` WebSocket events. The frontend extends `features/messaging/`, `features/realtime/`, and `features/shell/` with zero-dependency WCAG 2.2 AA controls (`MessageActionMenu`, `InlineMessageEditor`, `DeleteMessageDialog`, `QuotedReplyBanner`, `QuotedMessagePreview`, `ConversationSearchBar`), in-memory per-conversation reply-target drafts in `useDraftStore`, pure-JSX `<mark>` search highlighting, and `"You: "` prefix suppression for deleted latest sidebar previews — with zero new dependencies, zero external services, and 100% backward compatibility with `001`–`006`.

## Technical Context

**Language/Version**: Backend Python 3.13+ (`uv`); Frontend TypeScript 5.7+ (`strict: true`, `noUncheckedIndexedAccess: true`) on Node.js 22 LTS (verified from `backend/pyproject.toml`, `frontend/package.json`)  
**Primary Dependencies** (zero additions):
- *Backend*: FastAPI, Pydantic v2, Uvicorn (single async worker), SQLAlchemy 2.0 async (`asyncpg`), Alembic, `pwdlib[argon2]`, `PyJWT`, `httpx`, `websockets`
- *Frontend*: React `19.0.0`, `react-dom` `19.0.0`, `react-router-dom` `7.2.0`, Vite `6.1.0`, Tailwind CSS `4.0.6` (`@tailwindcss/vite`), `@tanstack/react-query` `5.66.0`, `zustand` `5.0.3`, `lucide-react` `0.475.0`, `@radix-ui/react-label`, `@radix-ui/react-slot`, `class-variance-authority`, `clsx`, `tailwind-merge`  
**Storage**: PostgreSQL 17 (`postgres:17-alpine` locally/CI; Neon PostgreSQL Free Tier with PgBouncer transaction pooling in prod). Existing migrations on disk `0001`–`0008` (head: `0008_blocking_and_privacy`); new migration `0009_message_actions_and_search.py` extends `messages` with `edited_at`, `deleted_at`, `quoted_message_id`, check constraints, and `idx_messages_quoted_message_id`. Zero new browser `localStorage` keys (reply targets live in memory inside `useDraftStore`).  
**Testing**:
- *Backend*: `ruff check`, `ruff format --check`, `mypy --strict app tests`, Alembic round-trip (`upgrade -> downgrade -> upgrade`), `pytest --cov=app` (`fail_under = 85`, unit + real PostgreSQL integration + WebSocket tests)
- *Frontend*: `ESLint`, `tsc --noEmit`, `Vitest` + React Testing Library + `jsdom` (`test:coverage`), `Playwright` E2E (Chromium)  
**Target Platform**: Render Free Tier Web Service (backend Linux container, 512 MB RAM, 0.1 shared CPU, single async worker) + Render Static Site (frontend SPA, viewports `320px` to wide desktop)  
**Project Type**: Full-stack web application monorepo (`backend/`, `frontend/`, `docker-compose.yml`)  
**Performance Goals**: O(log n + k) referencing-reply lookup via partial index `idx_messages_quoted_message_id`; single-conversation scoped search capped at `500` returned matches using existing `idx_messages_conversation_created_seq` without heavy GIN write amplification; surgical TanStack Query cache updates on `message_edited`/`message_deleted` avoiding full-feed refetches; on-demand menu-open 15-minute check avoiding per-bubble timers  
**Constraints**:
- Strictly text-only: zero media, zero edit history log, zero global message search, zero reply threads/reactions/pinned messages/rich text (`Constitution Principle I`)
- Zero new dependencies or external services (zero Radix menu/dialog packages, zero search/highlight libraries)
- Fixed 15-minute UTC window evaluated server-side under `SELECT ... FOR UPDATE` (`server_now_utc <= created_at + 15 minutes`, never reset by edits); terminal deletion physically overwrites `body = ''` in DB (`INV-1`, `INV-2`)
- Complete blocking discretion (`INV-4`, `006` `INV-2`): neutral capability flag `can_modify_messages` (shared with departed read-only groups) and neutral `403 message_modification_forbidden` (`"This message cannot be modified."`) with 0% block disclosure
- `InMemoryRateLimiter` user-keyed rules (`MESSAGE_EDIT_USER_RULE`: `20/60s`, `MESSAGE_DELETE_USER_RULE`: `20/60s`, `MESSAGE_SEARCH_USER_RULE`: `30/60s`); `Cache-Control: no-store` already active on `/api/v1/conversations*`; structured JSON logs omit `body`, `q`, and snippets
- WCAG 2.2 AA (`>= 4.5:1` contrast, `>= 44x44px` primary touch targets, focus trap/restore in `DeleteMessageDialog`, `Escape` overlay/editor/search isolation, `prefers-reduced-motion`, `0` horizontal overflow down to `320px`), 100% English UI preserving exact literals (`"Edited"`, `"This message was deleted"`); `.agents/skills/shadcn/SKILL.md` explicitly NOT applicable
- Full backward compatibility with `001`–`006` routes, schemas, and automated tests  
**Scale/Scope**: Sprint 5 (`007-message-actions-and-search`) — 4 backlog stories (`US-31`, `US-32`, `US-33`, `US-34`, 18 SP), 26 functional requirements (`FR-001`–`FR-026`), 9 invariants (`INV-1`–`INV-9`), 6 success criteria (`SC-001`–`SC-006`), 1 Alembic migration (`0009`), 3 new REST endpoints (+ additive fields on 4 existing endpoints), 2 activated `v: 1` WebSocket events (`message_edited`, `message_deleted`).

> **Environment Note (verified 2026-12-28)**: Active feature directory is `specs/007-message-actions-and-search`. On disk, `001`–`006` are implemented across `backend/app/modules/{accounts,blocking,conversations,messaging,realtime}` and `frontend/src/features/{accounts,blocking,conversations,messaging,realtime,shell}` with Alembic head `0008_blocking_and_privacy.py`. `.specify/extensions.yml` does not exist.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Pre-Design & Post-Design Gate Evaluation (`.specify/memory/constitution.md` v1.1.0)

| Principle | Pre-Design | Post-Design | Evidence / Notes |
| --- | --- | --- | --- |
| **I. Strict Text-Only Scope & Explicit Exclusions** | PASS | PASS | Zero media, zero edit-history logs (`A-001`), zero global message search (`FR-023`, `INV-5`), zero reply threads, reactions, pinned messages, or rich-text formatting. Inline editor enforces exact plain-text + linkification + atomic media-paste rejection (`R-08`). |
| **II. Pure WhatsApp Message Anatomy & Accessible UI** | PASS | PASS | Subtle `"Edited"` label, neutral `"This message was deleted"` in-place placeholder, compact quote preview above composer & reply bubble (`"You"` vs live `display_name`), in-conversation search bar with `"X of Y"` and `<mark>` highlights, `"You: "` suppressed on deleted latest sidebar previews (`R-05`), WCAG 2.2 AA (`44x44px`, `4.5:1`, focus trap/restore, `Escape` isolation, `320px` 0 overflow), 100% English literals; `.agents/skills/shadcn/SKILL.md` excluded. |
| **III. Authoritative Domain Invariants & Privacy Boundaries** | PASS | PASS | Server-enforced fixed 15-minute UTC window under row lock (`R-02`), terminal body erasure (`R-01`), authorship + read-only + discreet blocked-DM lock via `BlockingQueryPort` (`R-03`, 0% block disclosure), unified `apply_message_visibility_cutoff` across feed, quotes, and search (`R-04`, `R-06`), and Sprint 6/7 group handoff seams (`A-004`). |
| **IV. Resource-Efficient Modern Stack (Render & Neon Free Tiers)** | PASS | PASS | Exact existing stack, zero new dependencies, zero Redis, single conservative partial index `idx_messages_quoted_message_id`, single-conversation SQL search without GIN write overhead, and existing `InMemoryRealtimeBroker`. |
| **V. Modular Monolith & Clean Architectural Boundaries** | PASS | PASS | Extends existing `messaging`, `conversations`, `realtime`, and `shell` slices with strictly acyclic backend DAG (`messaging -> conversations -> blocking -> realtime -> accounts`). Zero new top-level modules or speculative abstractions. |
| **VI. Security, Cross-Origin Multi-Device Auth & Real Transactional Email** | PASS | PASS | Reuses `get_current_user` + `require_participant` on all endpoints, `Cache-Control: no-store` on `/api/v1/conversations*`, user-keyed neutral `429` rate limits (`R-07`), structured JSON logs omitting `body`/`q`/snippets, and pure-JSX `<mark>` highlighting preventing XSS (`R-06`). |
| **VII. Reliability, Multi-Device Consistency & Honest Offline Recovery** | PASS | PASS | Durable PostgreSQL persistence for edits, deletions, and quote references; live `message_edited`/`message_deleted`/`message_created` convergence across all active tabs/devices of authorized viewers (`R-05`); honest English error notices preserving drafts and prior message text (`FR-025`). |
| **VIII. Test-Backed Quality Gates & Spec-Driven Delivery** | PASS | PASS | Full existing CI gates (`ruff`, `mypy --strict`, Alembic round-trip, `pytest` with real PG + WS, `ESLint`, `tsc --noEmit`, `Vitest`, `Playwright E2E`). `V-01`–`V-10` in [quickstart.md](quickstart.md) cover all stories, negative auth/15-min/block paths, cross-page jump/search, and a11y. Zero unresolved doubts requiring `grill-me`. |

**Gate status**: **PASS (Pre-Design 8/8, Post-Design 8/8)**. No constitutional violations exist.

---

## Phase 0 & Phase 1 Artifacts

- **Phase 0 Research**: [research.md](research.md) — 10 decisions (`R-01`–`R-10`) in strict `Decision / Rationale / Alternatives considered` format resolving lifecycle storage & body erasure, fixed 15-min UTC locking & no-op edits, authorship/read-only/discreet blocked-DM locks, quoted-reply visibility & cross-page jump loading, live `message_edited`/`message_deleted` convergence & sidebar `"You: "` suppression, literal case-insensitive search (`A-003`), rate limits (`A-005`), zero-dependency WCAG 2.2 AA UI (`A-006`), on-demand menu window refresh, and `008`/`009` handoff (`A-004`).
- **Phase 1 Data Model**: [data-model.md](data-model.md) — Alembic migration `0009_message_actions_and_search.py`, constraints, partial index, visibility/search/quote/sidebar SQL predicates, lifecycle state machine, atomic transactions, and backend/frontend state models.
- **Phase 1 Contracts**:
  - [contracts/rest-api.md](contracts/rest-api.md) — `PATCH/DELETE .../messages/{id}`, `GET .../messages/search`, backward-compatible extensions to `POST/GET .../messages` and `/conversations*`, error codes, and rate limits.
  - [contracts/websocket-protocol.md](contracts/websocket-protocol.md) — Activated `message_edited` and `message_deleted` `v: 1` events, additive `quoted_message` and `last_message_is_deleted` fields, and client cache reconciliation.
  - [contracts/ui-routes.md](contracts/ui-routes.md) — `MessageActionMenu`, `InlineMessageEditor`, `DeleteMessageDialog`, `QuotedReplyBanner`, `QuotedMessagePreview`, `ConversationSearchBar`, `ShellSidebar` preview rule, and WCAG 2.2 AA compliance.
- **Phase 1 Validation Guide**: [quickstart.md](quickstart.md) — Prerequisites, setup/migration/CI commands, `V-01`–`V-10` E2E validation scenarios mapped to `US` and `SC`, and Sprint 6–7 handoff notes.

---

## Full Requirement, Invariant, Success Criteria, Clarification & Edge-Case Traceability

### User Stories (`US-31`–`US-34`) → Design Map

- **`US-31` (Edit own messages within 15 minutes, P1, 5 SP)** → `R-01`–`R-03`, `R-05`, `R-07`–`R-09`, `data-model.md` §1/§3.2, `contracts/rest-api.md` §1.1, `contracts/websocket-protocol.md` §1.1, `contracts/ui-routes.md` §1–§2/§6, `quickstart.md` `V-01`, `V-02`, `V-04`, `V-09`, `V-10`
- **`US-32` (Delete own messages within 15 minutes, P1, 3 SP)** → `R-01`–`R-03`, `R-05`, `R-07`–`R-09`, `data-model.md` §1/§3.3, `contracts/rest-api.md` §1.2, `contracts/websocket-protocol.md` §1.2, `contracts/ui-routes.md` §1/§3/§6, `quickstart.md` `V-02`, `V-03`, `V-04`, `V-09`, `V-10`
- **`US-33` (Reply by quoting a specific message, P2, 5 SP)** → `R-01`, `R-04`, `R-05`, `R-08`, `data-model.md` §1/§2.3/§3.4/§4.2, `contracts/rest-api.md` §2.1–§2.2, `contracts/websocket-protocol.md` §1–§2, `contracts/ui-routes.md` §1/§4, `quickstart.md` `V-05`, `V-06`, `V-10`
- **`US-34` (Search messages within the currently open conversation, P2, 5 SP)** → `R-06`–`R-08`, `data-model.md` §2.1–§2.2/§4.2, `contracts/rest-api.md` §1.3/§2.3, `contracts/ui-routes.md` §5, `quickstart.md` `V-07`, `V-08`, `V-09`, `V-10`

### Functional Requirements (`FR-001`–`FR-026`) → Plan / Artifact Map

| FR | Summary | Design Location |
| --- | --- | --- |
| `FR-001` | Active authenticated session & participant auth on edit, delete, quoted reply, search; zero existence leakage | `R-03`, `contracts/rest-api.md` §1–§2 (`401`, `404 conversation_unavailable`) |
| `FR-002` | Edit action in message menu for own non-deleted message within 15 min in active unblocked chat | `R-08`, `R-09`, `contracts/ui-routes.md` §1–§2 |
| `FR-003` | Save valid edit keeps position & `created_at`, shows `"Edited"`, syncs live; identical trimmed text is no-op | `R-02`, `R-05`, `data-model.md` §3.1–§3.2, `contracts/rest-api.md` §1.1, `contracts/websocket-protocol.md` §1.1 |
| `FR-004` | Hide/disable Edit after 15 min; server rejects late edits (incl. open edit box) with clear 15-min message | `R-02`, `R-09`, `contracts/rest-api.md` §1.1 (`409 message_window_expired`), `contracts/ui-routes.md` §1–§2 |
| `FR-005` | Identical `US-28` plain-text validation (`1..2000`, trim, literal formatting, safe links, atomic rollback) | `R-02`, `R-08`, `contracts/rest-api.md` §1.1 (`422`), `contracts/ui-routes.md` §2 |
| `FR-006` | Refuse Edit on others' messages, deleted messages, blocked DMs (discreet neutral error), departed groups | `R-03`, `data-model.md` §2.4/§3.2, `contracts/rest-api.md` §1.1 (`403 message_modification_forbidden`) |
| `FR-007` | Cancel Edit (Cancel / `Escape`) closes inline editor cleanly without mutating message or main composer draft | `R-08`, `contracts/ui-routes.md` §2 |
| `FR-008` | Delete action in menu prompts confirmation; Cancel/backdrop/`Escape` is 100% no-op | `R-08`, `contracts/ui-routes.md` §1/§3 |
| `FR-009` | Confirmed Delete removes text immediately, replaces in place with `"This message was deleted"`, syncs live | `R-01`, `R-05`, `data-model.md` §1.1/§3.3, `contracts/rest-api.md` §1.2, `contracts/websocket-protocol.md` §1.2 |
| `FR-010` | Deleted message is terminal: cannot be edited, deleted again, or newly quoted | `R-01`, `R-03`, `R-04`, `data-model.md` §3.1, `contracts/rest-api.md` §1–§2 |
| `FR-011` | Hide/disable Delete after 15 min; server rejects late deletes with clear 15-min message | `R-02`, `R-09`, `contracts/rest-api.md` §1.2 (`409 message_window_expired`) |
| `FR-012` | Refuse Delete on others' messages, deleted messages, blocked DMs (discreet neutral error), departed groups | `R-03`, `data-model.md` §2.4/§3.3, `contracts/rest-api.md` §1.2 (`403 message_modification_forbidden`) |
| `FR-013` | Live sidebar preview update on edited (keep `"You: "` own DM) or deleted latest visible message (no `"You: "`) | `R-05`, `data-model.md` §2.4, `contracts/websocket-protocol.md` §1, `contracts/ui-routes.md` §6 |
| `FR-014` | Reply action on visible non-deleted messages (incl. discreet blocked user); reject deleted/cross-conv/invisible | `R-04`, `data-model.md` §3.4, `contracts/rest-api.md` §2.1 (`400 invalid_quoted_message`), `contracts/ui-routes.md` §1/§4 |
| `FR-015` | Persist quoted reference, render `"You"` vs live `display_name` + snippet above reply, sync live (isolated on block) | `R-04`, `R-05`, `data-model.md` §2.3/§3.4, `contracts/websocket-protocol.md` §2.1, `contracts/ui-routes.md` §4 |
| `FR-016` | Click/tap quote smoothly jumps & highlights original (loading older visible pages); never leaks cleared/hidden | `R-04`, `data-model.md` §2.3, `contracts/ui-routes.md` §4.2 |
| `FR-017` | Original edit updates referencing quotes live; original delete updates referencing quotes live with 0 original text | `R-01`, `R-05`, `contracts/websocket-protocol.md` §1, `contracts/ui-routes.md` §4.2 |
| `FR-018` | Dismiss composer quote reverts to standalone draft preserving text; switch preserves target in memory; cleared on send/Clear/Hide/Block/reload/logout | `R-04`, `data-model.md` §4.2, `contracts/websocket-protocol.md` §2.3, `contracts/ui-routes.md` §4.1 |
| `FR-019` | Single-conversation literal case-insensitive search; empty/whitespace no-op; switch/Back closes & clears highlights | `R-06`, `data-model.md` §2.2, `contracts/rest-api.md` §1.3, `contracts/ui-routes.md` §5 |
| `FR-020` | Show `"X of Y"`, Next/Previous deterministic stepping, auto-load older visible pages, scroll & `<mark>` highlight | `R-06`, `contracts/rest-api.md` §1.3, `contracts/ui-routes.md` §5 |
| `FR-021` | Exclude cleared DM, deleted/placeholder, blocked-isolated, other-conversation, & group out-of-range messages | `R-06`, `data-model.md` §2.1–§2.2, `contracts/rest-api.md` §1.3 |
| `FR-022` | Zero-match notice + disabled Next/Previous; closing search removes highlights cleanly | `R-06`, `contracts/ui-routes.md` §5 |
| `FR-023` | Sidebar search (`004` `US-26`) remains strictly conversation names & users, never message bodies | `contracts/rest-api.md` §2.3, `contracts/ui-routes.md` §5 |
| `FR-024` | Durable PostgreSQL persistence & multi-device/multi-tab live convergence | `R-01`, `R-05`, `data-model.md` §1, `contracts/websocket-protocol.md` §1–§2 |
| `FR-025` | Honest English error notices on failure preserving text/drafts; observable rate limits (`429` + `Retry-After`) | `R-07`, `contracts/rest-api.md` §3, `contracts/ui-routes.md` §2/§5 |
| `FR-026` | `002`–`006` shell integration, WCAG 2.2 AA (`44x44px`, `4.5:1`, focus trap/restore, `Escape`, `320px`), 100% English, 0 prohibited controls | `R-08`, `contracts/ui-routes.md` §1–§7 |

### Invariants (`INV-1`–`INV-9`), Success Criteria (`SC-001`–`SC-006`), Clarifications & Edge Cases

- `INV-1` → `R-02`, `R-09`, `data-model.md` §3.1–§3.3 · `INV-2` → `R-01`, `R-05`, `data-model.md` §1.1/§3.1 · `INV-3` → `R-02`, `R-08` · `INV-4` → `R-03`, `data-model.md` §2.4 · `INV-5` → `R-06`, `data-model.md` §2.1–§2.2 · `INV-6` → `R-03`, `contracts/rest-api.md` §1–§2 · `INV-7` → `R-04`, `R-05`, `data-model.md` §2.3/§3.4/§4.2 · `INV-8` → `R-05`, `contracts/websocket-protocol.md` §1–§2 · `INV-9` → `R-07`, `R-08`, `contracts/ui-routes.md` §7.
- `SC-001`–`SC-006` → Directly verified by `V-01`–`V-10` in [quickstart.md](quickstart.md).
- **Clarifications (Session 2026-12-28)**: All 5 Q&As and the repository-evidence note are incorporated verbatim: identical trimmed edit is a no-op (`R-02`); discreet isolated quoted replies allowed for blocked user (`R-04`); neutral `"This message was deleted"` sidebar preview without `"You: "` prefix (`R-05`); `"You"` vs live `display_name` in quote headers (`R-04`, `contracts/ui-routes.md` §4); conversation switch / mobile Back closes search and preserves reply target in memory (`R-04`, `R-08`); message-level match counting (`"X of Y"`) with all in-message occurrences highlighted (`R-06`).
- **Edge Cases**: All 15 edge cases in `spec.md` map directly to concrete decisions (late open-box edit/delete `R-02`; exact 15-min boundary & non-extending window `R-02`; editing/deleting quoted original `R-05`; quoting deleted message rejected `R-04`; editing/deleting latest visible message sidebar sync `R-05`; cross-page jump vs cleared/invisible quote `R-04`; discreet blocked-DM edit/delete lock `R-03`; group read-only/membership handoff `R-03`/`R-10`; literal special chars, empty/whitespace, zero matches, deleted exclusion, blocked-isolated search scoping, cross-page stepping, close highlight cleanup `R-06`; Cancel/Escape draft preservation `R-08`; identical/invalid edits `R-02`; switch behavior `R-04`/`R-08`; multi-tab convergence `R-05`; offline/transient error & rate limiting `R-07`/`R-08`; `320px`/`44x44px`/`Escape`/focus trap `R-08`).

## Project Structure

### Documentation (this feature)

```text
specs/007-message-actions-and-search/
├── spec.md                              # Source specification (untouched)
├── checklists/
│   └── requirements.md                  # Phase 1 checklist (untouched)
├── plan.md                              # This file (/speckit-plan output)
├── research.md                          # Phase 0 output (R-01 to R-10)
├── data-model.md                        # Phase 1 output (migration 0009, predicates, state machine)
├── quickstart.md                        # Phase 1 output (V-01 to V-10 validation guide)
└── contracts/                           # Phase 1 output
    ├── rest-api.md                      # PATCH/DELETE/search endpoints, additive DTO deltas, rate limits
    ├── websocket-protocol.md            # Activated message_edited/message_deleted & quoted_message
    └── ui-routes.md                     # Menus, editor, delete dialog, quotes, search bar, WCAG 2.2 AA
```

### Source Code (repository root — affected paths only)

```text
RealTimeChat/
├── backend/
│   ├── alembic/versions/
│   │   └── 0009_message_actions_and_search.py # New migration (down_revision: 0008_blocking_and_privacy): edited_at, deleted_at, quoted_message_id, checks, idx_messages_quoted_message_id
│   ├── app/
│   │   ├── core/
│   │   │   └── rate_limit.py            # Add MESSAGE_EDIT_USER_RULE, MESSAGE_DELETE_USER_RULE, MESSAGE_SEARCH_USER_RULE
│   │   └── modules/
│   │       ├── realtime/
│   │       │   └── domain/
│   │       │       └── events.py        # Add QuotedMessagePayload, optional quoted_message on MessageItemPayload, last_message_is_deleted & can_modify_messages on ConversationSnapshotPayload
│   │       ├── conversations/
│   │       │   ├── domain/
│   │       │   │   └── entities.py      # Add is_read_only on ParticipantVisibility; last_message_is_deleted & can_modify_messages on ConversationSummary
│   │       │   ├── infrastructure/
│   │       │   │   └── repository.py    # Select latest.deleted_at IS NOT NULL, map deleted preview, compute can_modify_messages
│   │       │   ├── application/
│   │       │   │   └── service.py       # Propagate last_message_is_deleted & can_modify_messages in summaries and dm_unhidden
│   │       │   └── api/
│   │       │       └── schemas.py       # Additive last_message_is_deleted & can_modify_messages on ConversationSummaryResponse
│   │       └── messaging/
│   │           ├── domain/
│   │           │   ├── entities.py      # QuotedMessageRecord, extended MessageRecord, EditMessageOutcome, DeleteMessageOutcome, MessageSearchMatch, MessageSearchResult
│   │           │   ├── errors.py        # MessageNotFoundError (404), MessageModificationForbiddenError (403), MessageAlreadyDeletedError (409), MessageWindowExpiredError (409), InvalidQuotedMessageError (400)
│   │           │   └── validators.py    # 15-minute UTC window boundary helper & literal LIKE escaping helper
│   │           ├── infrastructure/
│   │           │   ├── models.py        # Add edited_at, deleted_at, quoted_message_id, updated check constraints, idx_messages_quoted_message_id
│   │           │   └── repository.py    # Quoted-message join/projection, edit_message, delete_message, search_messages (reusing apply_message_visibility_cutoff)
│   │           ├── application/
│   │           │   └── service.py       # edit_message, delete_message, search_messages, send_message(quoted_message_id) + WS publish for message_edited & message_deleted
│   │           └── api/
│   │               ├── schemas.py       # EditMessageRequest, QuotedMessageResponse, DeleteMessageResponse, MessageSearchMatchResponse, MessageSearchResponse; additive fields on SendMessageRequest & MessageItemResponse
│   │               └── router.py        # Add PATCH /{cid}/messages/{mid}, DELETE /{cid}/messages/{mid}, GET /{cid}/messages/search
│   └── tests/
│       ├── unit/                        # Window boundary, literal LIKE escaping, QuotedMessage visibility projection, WS payload serialization, rate-limit rules
│       └── integration/
│           └── test_message_actions_and_search.py # 15-min edit/delete, identical no-op, terminal delete, blocked-DM discreet 403, read-only seam, quoted replies & visibility, literal search & cleared-DM exclusion, WS live convergence, auth/404/429
└── frontend/
    ├── src/
    │   ├── index.css                    # Add WCAG AA --search-highlight, --search-highlight-foreground, --jump-highlight tokens (light & dark)
    │   └── features/
    │       ├── realtime/
    │       │   ├── types.ts             # Add RealtimeQuotedMessage; additive quoted_message, last_message_is_deleted, can_modify_messages
    │       │   └── event-handlers.ts    # Wire live message_edited & message_deleted cache updates (messages, referencing quotes, draft replyTargets, sidebar preview, search invalidation)
    │       ├── conversations/
    │       │   ├── types.ts             # Additive last_message_is_deleted, can_modify_messages
    │       │   └── api.ts               # Map lastMessageIsDeleted & canModifyMessages in toConversationSummary
    │       ├── messaging/
    │       │   ├── types.ts             # QuotedMessageResponse, DeleteMessageResponse, MessageSearchResponse; additive fields on MessageItemResponse & UserMessageFeedItem
    │       │   ├── api.ts               # Add useEditMessage, useDeleteMessage, useMessageSearchQuery; extend useSendMessage with optional quotedMessageId
    │       │   ├── draft-store.ts       # Add replyTargets: Record<string, ReplyTargetSnapshot>, setReplyTarget, clearReplyTarget, updateReplyTargetSnippet
    │       │   ├── validation.ts        # Add isWithinEditDeleteWindow(createdAtIso, nowMs)
    │       │   ├── linkify.tsx          # Add pure-JSX highlightQuery support (<mark data-search-match="true">) preserving links & literal formatting
    │       │   └── components/
    │       │       ├── MessageActionMenu.tsx    # Accessible menu (Reply, Edit, Delete) with dynamic 15-min check
    │       │       ├── InlineMessageEditor.tsx  # Inline edit textarea with validation, counter, media rejection, Enter/Shift+Enter/Escape
    │       │       ├── DeleteMessageDialog.tsx  # Zero-dependency WCAG 2.2 AA portal alertdialog with focus trap
    │       │       ├── QuotedReplyBanner.tsx    # Composer quote preview with "You" vs display_name & Cancel reply
    │       │       ├── QuotedMessagePreview.tsx # Bubble quote preview with jump button, deleted & unavailable states
    │       │       ├── ConversationSearchBar.tsx # Search input, "X of Y" / "No matches found", Previous/Next, Close
    │       │       ├── MessageBubble.tsx        # Integrate action menu, inline editor, "Edited" label, deleted placeholder, QuotedMessagePreview, search/jump highlight
    │       │       ├── MessageComposer.tsx      # Mount QuotedReplyBanner above textarea & forward quotedMessageId
    │       │       └── MessageFeed.tsx          # Support jump-to-message (auto-loading older pages + 2s highlight), active search match scrolling, edit/delete/reply callbacks
    │       └── shell/
    │           ├── conversation-data.tsx # Additive lastMessageIsDeleted?: boolean, canModifyMessages?: boolean
    │           ├── AppShell.tsx          # Wire search state (auto-close on switch/Back), reply/edit/delete state, DeleteMessageDialog, cross-page jump loader, Escape overlay guard
    │           └── components/
    │               ├── ShellSidebar.tsx      # Suppress "You: " prefix when conversation.lastMessageIsDeleted is true
    │               └── ConversationPanel.tsx # Add header Search toggle button & ConversationSearchBar slot
    └── tests/
        ├── unit/
        │   ├── message-actions.test.tsx      # Action menu 15-min gating, InlineMessageEditor, DeleteMessageDialog
        │   ├── quoted-replies.test.tsx       # QuotedReplyBanner, QuotedMessagePreview ("You" vs display_name, deleted, unavailable), draft-store
        │   ├── conversation-search.test.tsx  # ConversationSearchBar, pure-JSX highlight/linkify, zero matches
        │   └── realtime-message-lifecycle.test.ts # Live message_edited & message_deleted cache reconciliation
        └── e2e/
            └── message-actions-and-search.spec.ts # V-01..V-10 Playwright E2E journeys (desktop, 320px mobile, multi-tab)
```

**Structure Decision**: Extends the existing monorepo modular monolith across `messaging`, `conversations`, `realtime`, and `shell` without adding new top-level modules, new Python/npm dependencies, or speculative future-sprint code. Preserves the strictly acyclic backend DAG (`messaging -> conversations -> blocking -> realtime -> accounts`) and full backward compatibility with `001`–`006`.

## Complexity Tracking

No Constitution Check violations require justification. Zero new dependencies or speculative abstractions are introduced.
