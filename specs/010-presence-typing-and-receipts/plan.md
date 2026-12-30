# Implementation Plan: Presence, Typing Indicators, and Delivery/Read Receipts

**Branch**: `010-presence-typing-and-receipts` | **Date**: 2026-12-30 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/010-presence-typing-and-receipts/spec.md` (covering `US-14`, `US-36`, `US-37`, and `US-38`, 14 SP, Sprint 8)

## Summary

`010-presence-typing-and-receipts` builds directly on `001`–`009` to deliver the live real-time awareness and receipt signals expected in modern messaging applications: progressive `Sent -> Delivered -> Read` direct message receipts holding at `Sent` while offline and keeping blocked-period sends permanently at `Sent` (`US-37`), group `Sent -> Delivered -> Read` receipts calculated strictly over eligible active members with immediate departure/removal recalculation and sender-scoped **Message details** reader inspection (`US-38`), live multi-session `Online` / `Last seen` presence in direct message headers with bidirectional block suppression (`US-14`), and ephemeral live typing indicators in direct messages and groups with dual placement (header subtitle + bottom ephemeral bubble) and prompt clearing (`US-36`).

The backend extends the existing FastAPI modular monolith (`accounts`, `blocking`, `conversations`, `messaging`, `realtime`), keeping the module dependency graph strictly acyclic (`messaging -> conversations -> blocking -> realtime -> accounts`) via three minimal port interfaces (`RealtimeLifecycleHandler`, `BlockPresenceNotifier`, and `ConversationReceiptHook`) wired in `app/main.py`. Alembic migration `0015_presence_and_receipts.py` (`down_revision = "0014_member_interval_checks"`) adds `users.last_seen_at` (persisted solely when a user's last active WebSocket disconnects to conserve Neon Free Tier compute), `messages.receipt_status` (monotonic `'sent' | 'delivered' | 'read'` avoiding per-page receipt joins), and `message_receipts` (`(message_id, recipient_user_id)`, `delivered_at`, `read_at`) plus targeted indexes. Live online state derives from `InMemoryRealtimeBroker`, live typing runs in a bounded `InMemoryTypingTracker` (`5.0s` TTL, deterministic `(started_at_utc, user_id)` ordering, `15/10s` typing throttle) over existing `WS /api/v1/ws` client frames (`typing_start`, `typing_stop`) and `v: 1` server events (`presence_updated`, `typing_updated`, `message_receipt_updated`), and one new REST endpoint (`GET /api/v1/conversations/{id}/messages/{mid}/details`, `30/60s` rate limit) serves sender-only group reader details. The frontend extends `features/realtime/`, `features/messaging/`, and `features/shell/` with zero-dependency WCAG 2.2 AA components (`MessageReceiptIndicator`, `TypingIndicatorBubble`, `MessageDetailsDrawer`, 3-line DM header stack, and permanent `"Message details"` menu item) preserving 100% backward compatibility with `001`–`009`.

## Technical Context

**Language/Version**: Backend Python 3.13+ (`uv`); Frontend TypeScript 5.7+ (`strict: true`, `noUncheckedIndexedAccess: true`) on Node.js 22 LTS (verified from `backend/pyproject.toml`, `frontend/package.json`)  
**Primary Dependencies** (zero additions):
- *Backend*: FastAPI, Pydantic v2, Uvicorn (single async worker), SQLAlchemy 2.0 async (`asyncpg`), Alembic, `pwdlib[argon2]`, `PyJWT`, `httpx`, `websockets`
- *Frontend*: React `19.0.0`, `react-dom` `19.0.0`, `react-router-dom` `7.2.0`, Vite `6.1.0`, Tailwind CSS `4.0.6` (`@tailwindcss/vite`), `@tanstack/react-query` `5.66.0`, `zustand` `5.0.3`, `lucide-react` `0.475.0`, `@radix-ui/react-label`, `@radix-ui/react-slot`, `class-variance-authority`, `clsx`, `tailwind-merge`  
**Storage**: PostgreSQL 17 (`postgres:17-alpine` locally/CI; Neon PostgreSQL Free Tier with PgBouncer transaction pooling in prod). Existing migrations on disk `0001`–`0014` (head: `0014_member_interval_checks`); new migration `0015_presence_and_receipts.py` adds `users.last_seen_at`, `messages.receipt_status`, `message_receipts`, and two targeted indexes. Live online presence and typing indicators remain strictly ephemeral in memory (`InMemoryRealtimeBroker` + `InMemoryTypingTracker`); zero new browser `localStorage` keys (`usePresenceTypingStore` is in-memory only).  
**Testing**:
- *Backend*: `ruff check`, `ruff format --check`, `mypy --strict app tests`, Alembic round-trip (`upgrade -> downgrade -> upgrade`), `pytest --cov=app` (`fail_under = 85`, unit + real PostgreSQL integration + WebSocket tests)
- *Frontend*: `ESLint`, `tsc --noEmit`, `Vitest` + React Testing Library + `jsdom` (`test:coverage`), `Playwright` E2E (Chromium)  
**Target Platform**: Render Free Tier Web Service (backend Linux container, 512 MB RAM, 0.1 shared CPU, single async worker) + Render Static Site (frontend SPA, viewports `320px` to wide desktop)  
**Project Type**: Full-stack web application monorepo (`backend/`, `frontend/`, `docker-compose.yml`)  
**Performance Goals**: Sub-second in-process WS fanout for presence, typing, and receipt transitions (`< 2s` target, `SC-001`); O(1) per-message receipt status reads on `GET /messages` via monotonic `messages.receipt_status`; partial index `idx_messages_conv_pending_receipts` bounds catch-up and departure recalculation scans; `last_seen_at` persisted strictly on `1 -> 0` last-session disconnect conserving Neon Free Tier compute hours; zero DB writes for typing signals  
**Constraints**:
- Strictly text-only: zero media, zero per-user privacy toggles, zero presence in group headers/member lists/sidebar rows, zero typing indicators in sidebar rows, zero DM reader-details panel (`Constitution Principle I`, `spec.md` §`Out of Scope`)
- Zero new dependencies or external services (no Redis, no new npm or Python packages)
- Authoritative server-side enforcement: multi-session online count (`INV-2`), bidirectional discreet block suppression using nullable `presence` with zero block-named flags (`INV-3`), permanent `'sent'` isolation for blocked-period sends (`INV-4`), monotonic `Sent -> Delivered -> Read` (`INV-6`), multi-interval group receipt eligibility & solo-member boundary (`INV-7`), sender-only active-member **Message details** exact partition (`INV-8`), and `0` post-departure live signals (`INV-1`)
- `InMemoryRateLimiter` user-keyed rules (`MESSAGE_DETAILS_USER_RULE`: `30/60s`, `TYPING_SIGNAL_USER_RULE`: `15/10s`); `Cache-Control: no-store` already active on `/api/v1/conversations*`
- WCAG 2.2 AA (`>= 4.5:1` contrast incl. `Read` check token on `bg-bubble-own`, `>= 44x44px` primary touch targets, focus trap/restore, `Escape` overlay isolation without deselecting active conversation, `prefers-reduced-motion`, `0` horizontal overflow down to `320px`), 100% English UI preserving exact literals (`"Online"`, `"Last seen"`, `"[Name] is typing..."`, `"[Name 1] and [Name 2] are typing..."`, `"Several people are typing..."`, `"Sent"`, `"Delivered"`, `"Read"`, `"Message details"`); `.agents/skills/shadcn/SKILL.md` explicitly NOT applicable
- Full backward compatibility with `001`–`009` routes, schemas, and automated tests  
**Scale/Scope**: Sprint 8 (`010-presence-typing-and-receipts`) — 4 backlog stories (`US-14`, `US-36`, `US-37`, `US-38`, 14 SP), 24 functional requirements (`FR-001`–`FR-024`), 9 invariants (`INV-1`–`INV-9`), 6 success criteria (`SC-001`–`SC-006`), 1 Alembic migration (`0015`), 1 new REST endpoint (`GET .../messages/{mid}/details`), additive fields on `ConversationSummaryResponse` and `MessageItemResponse`, 2 new WS client frames (`typing_start`, `typing_stop`), and 3 new `v: 1` WS server events (`presence_updated`, `typing_updated`, `message_receipt_updated`).

> **Environment Note (verified 2026-12-30)**: Active feature directory is `specs/010-presence-typing-and-receipts`. On disk, `001`–`009` are implemented across `backend/app/modules/{accounts,blocking,conversations,messaging,realtime}` and `frontend/src/features/{accounts,blocking,conversations,messaging,realtime,shell}` with Alembic head `0014_member_interval_checks.py` (`0014_member_interval_checks`). `.specify/extensions.yml` does not exist.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Pre-Design & Post-Design Gate Evaluation (`.specify/memory/constitution.md` v1.1.0)

| Principle | Pre-Design | Post-Design | Evidence / Notes |
| --- | --- | --- | --- |
| **I. Strict Text-Only Scope & Explicit Exclusions** | PASS | PASS | Zero media, zero privacy toggles, zero presence outside DM headers, zero typing in sidebar rows, zero DM reader-details panel, zero prohibited controls. |
| **II. Pure WhatsApp Message Anatomy & Accessible UI** | PASS | PASS | 3-line DM header (`display_name`, `"Online"`/`"Last seen ..."`/`"[Name] is typing..."`, `@username`), dual-placement typing indicator (header subtitle + non-yanking ephemeral bottom bubble), WhatsApp check icons (`Check` / `CheckCheck` / accent `CheckCheck`) paired with `"Sent"` / `"Delivered"` / `"Read"` accessible labels & tooltips, permanent `"Message details"` menu item opening right-anchored/full-width `MessageDetailsDrawer`, WCAG 2.2 AA (`4.5:1`, `44x44px`, focus trap/restore, `Escape` isolation, `320px` 0 overflow, `prefers-reduced-motion`), 100% English literals; `.agents/skills/shadcn/SKILL.md` excluded. |
| **III. Authoritative Domain Invariants & Privacy Boundaries** | PASS | PASS | Server UTC authority for `last_seen_at`, `delivered_at`, `read_at`; multi-session presence (`INV-2`); bidirectional discreet block suppression with zero block-named flags (`INV-3`); permanent `'sent'` isolation for blocked sends (`INV-4`); monotonic `Sent -> Delivered -> Read` (`INV-6`); multi-interval group eligibility & solo-member boundary + immediate departure/removal recalculation (`INV-7`); sender-only active-member **Message details** exact partition (`INV-8`); `0` post-departure signals (`INV-1`). |
| **IV. Resource-Efficient Modern Stack (Render & Neon Free Tiers)** | PASS | PASS | Exact existing stack with zero new dependencies, zero Redis, ephemeral in-memory presence & typing (`InMemoryRealtimeBroker`, `InMemoryTypingTracker`), disconnect-only `last_seen_at` writes, monotonic `messages.receipt_status` avoiding feed joins, conservative partial index `idx_messages_conv_pending_receipts`. |
| **V. Modular Monolith & Clean Architectural Boundaries** | PASS | PASS | Extends existing 5 backend modules keeping DAG strictly acyclic (`messaging -> conversations -> blocking -> realtime -> accounts`) via minimal `RealtimeLifecycleHandler`, `BlockPresenceNotifier`, and `ConversationReceiptHook` ports wired in `app/main.py` (`R-01`). Frontend mirrors cleanly across `features/{realtime,messaging,shell}/`. |
| **VI. Security, Cross-Origin Multi-Device Auth & Real Transactional Email** | PASS | PASS | Reuses `get_current_user` and `WS /api/v1/ws` single-use ticket auth, `Cache-Control: no-store` on `/api/v1/conversations*`, user-keyed rate limits (`30/60s` details, `15/10s` typing), strict server-side authorization (`401`/`403`/`404`/`409`), and silent rejection of unauthorized/blocked typing frames. |
| **VII. Reliability, Multi-Device Consistency & Honest Offline Recovery** | PASS | PASS | Durable PostgreSQL persistence for `last_seen_at`, `messages.receipt_status`, and `message_receipts`; multi-session presence accuracy; multi-tab live receipt/typing/details convergence; WS reconnect catch-up marks newly delivered messages and refreshes presence/receipts/details without reload (`011`/`012` scope preserved cleanly). |
| **VIII. Test-Backed Quality Gates & Spec-Driven Delivery** | PASS | PASS | Full existing CI gates (`ruff`, `mypy --strict`, Alembic round-trip, `pytest` with real PG + WS, `ESLint`, `tsc --noEmit`, `Vitest`, `Playwright E2E`). `V-01`–`V-08` in [quickstart.md](quickstart.md) cover all stories, multi-session presence, blocking, departure recalculation, solo boundary, negative auth paths, rate limits, and `320px` WCAG 2.2 AA. Zero unresolved doubts requiring `grill-me`. |

**Gate status**: **PASS (Pre-Design 8/8, Post-Design 8/8)**. No constitutional violations exist.

---

## Phase 0 & Phase 1 Artifacts

- **Phase 0 Research**: [research.md](research.md) — 7 decisions (`R-01`–`R-07`) in strict `Decision / Rationale / Alternatives considered` format resolving acyclic port wiring, ephemeral multi-session presence & disconnect-only `last_seen_at`, discreet bidirectional block suppression, typing protocol/TTL (`A-001`)/ordering (`A-003`)/throttling (`A-007`), durable per-recipient receipts & monotonic `messages.receipt_status`, group **Message details** sorting (`A-004`)/rate-limiting (`A-007`), and zero-dependency WCAG 2.2 AA UI (`A-002`, `A-005`).
- **Phase 1 Data Model**: [data-model.md](data-model.md) — Alembic migration `0015_presence_and_receipts.py`, `users.last_seen_at`, `messages.receipt_status`, `message_receipts`, deterministic `E(m)` eligibility & aggregate receipt formulas, in-memory presence/typing runtime models, and frontend `usePresenceTypingStore`.
- **Phase 1 Contracts**:
  - [contracts/rest-api.md](contracts/rest-api.md) — New `GET /api/v1/conversations/{id}/messages/{mid}/details` endpoint, backward-compatible deltas on existing endpoints, error codes, and rate limits.
  - [contracts/websocket-protocol.md](contracts/websocket-protocol.md) — `typing_start` / `typing_stop` client frames, `presence_updated` / `typing_updated` / `message_receipt_updated` `v: 1` server events, and client cache/store reconciliation.
  - [contracts/ui-routes.md](contracts/ui-routes.md) — 3-line DM header stack, dual-placement typing indicator, `MessageReceiptIndicator` check icons & labels, permanent `"Message details"` menu item, `MessageDetailsDrawer`, and WCAG 2.2 AA rules.
- **Phase 1 Validation Guide**: [quickstart.md](quickstart.md) — Prerequisites, migration/CI commands, and `V-01`–`V-08` E2E validation scenarios mapped to `US` and `SC`.

---

## Full Requirement, Invariant, Success Criteria, Clarification & Edge-Case Traceability

### User Stories (`US-37`, `US-38`, `US-14`, `US-36`) → Design Map

- **`US-37` (DM delivery & read receipts, P1, 3 SP)** → `R-05`, `R-07`, `data-model.md` §1–§2, `contracts/rest-api.md` §2, `contracts/websocket-protocol.md` §3.3, `contracts/ui-routes.md` §3, `quickstart.md` `V-01`, `V-06`
- **`US-38` (Group receipts & Message details, P1, 5 SP)** → `R-05`–`R-07`, `data-model.md` §1–§2, `contracts/rest-api.md` §1–§2, `contracts/websocket-protocol.md` §3.3, `contracts/ui-routes.md` §3–§4, `quickstart.md` `V-02`, `V-03`, `V-07`
- **`US-14` (DM header & Online/Last seen presence, P2, 3 SP)** → `R-01`–`R-03`, `R-07`, `data-model.md` §1.1/§3.1, `contracts/rest-api.md` §2, `contracts/websocket-protocol.md` §3.1, `contracts/ui-routes.md` §1, `quickstart.md` `V-04`, `V-06`
- **`US-36` (Live typing indicators in DMs & groups, P3, 3 SP)** → `R-01`, `R-03`, `R-04`, `R-07`, `data-model.md` §3.2, `contracts/websocket-protocol.md` §2/§3.2, `contracts/ui-routes.md` §2, `quickstart.md` `V-05`, `V-06`, `V-07`

### Functional Requirements (`FR-001`–`FR-024`) → Plan / Artifact Map

| FR | Summary | Design Location |
| --- | --- | --- |
| `FR-001` | Active session & participant authorization; `0` leakage to non-participants/departed members | `R-01`, `R-04`, `R-06`, `contracts/rest-api.md` §1, `contracts/websocket-protocol.md` §2–§3 |
| `FR-002` | Own bubble receipt check icons (`Sent` / `Delivered` / `Read`) with accessible labels & tooltips | `R-07`, `contracts/ui-routes.md` §3 |
| `FR-003` | Unblocked DM live `Sent -> Delivered` on reaching `>= 1` active recipient session (online or reconnect) | `R-05`, `data-model.md` §2, `contracts/websocket-protocol.md` §3.3 |
| `FR-004` | Unblocked DM holds at `Sent` while recipient has `0` active sessions (offline) | `R-05`, `data-model.md` §1.2–§1.3/§2, `quickstart.md` `V-01` |
| `FR-005` | Unblocked DM live `-> Read` when recipient advances read cursor; strictly monotonic | `R-05`, `data-model.md` §2.2, `contracts/rest-api.md` §2, `contracts/websocket-protocol.md` §3.3 |
| `FR-006` | Blocked-period DM sends remain permanently at `Sent` (during and forever after unblock) | `R-05`, `data-model.md` §1.2/§2.1, `quickstart.md` `V-06` |
| `FR-007` | Group monotonic `Sent -> Delivered -> Read` over eligible active recipients `E(m)` | `R-05`, `data-model.md` §2.1–§2.2, `contracts/websocket-protocol.md` §3.3 |
| `FR-008` | Partial group read holds at `Delivered` (or `Sent` if another eligible member is offline) | `R-05`, `data-model.md` §2.2, `quickstart.md` `V-02` |
| `FR-009` | Immediate live group receipt recalculation on unread member departure/removal | `R-05`, `data-model.md` §2.1–§2.2, `contracts/rest-api.md` §2, `quickstart.md` `V-02` |
| `FR-010` | Solo-member / `0`-eligible boundary never falsely transitions to `Read` | `R-05`, `data-model.md` §2.2, `contracts/rest-api.md` §1.1, `contracts/ui-routes.md` §4.2 |
| `FR-011` | Permanent `"Message details"` menu item (independent of 15-min window) opening slide-over drawer with `Read by` (24h date/time) & `Not yet read` | `R-06`, `R-07`, `contracts/rest-api.md` §1.1, `contracts/ui-routes.md` §4 |
| `FR-012` | Group **Message details** excludes departed/post-join/gap members, updates live while open, server-restricted to active sender | `R-06`, `data-model.md` §2.1/§2.3, `contracts/rest-api.md` §1.1, `contracts/websocket-protocol.md` §4 |
| `FR-013` | Deleted messages & system notices show no receipts or **Message details**; open drawer handles deletion cleanly | `R-05`–`R-07`, `contracts/rest-api.md` §1.1/§2, `contracts/websocket-protocol.md` §4, `contracts/ui-routes.md` §3–§4 |
| `FR-014` | Unblocked DM 3-line header: `display_name`, `"Online"` / `"Last seen <24h>"` (or typing), `@username` | `R-02`, `R-07`, `contracts/rest-api.md` §2, `contracts/ui-routes.md` §1 |
| `FR-015` | Live `Online` <-> `Last seen` header transitions without reload; multi-session stability | `R-02`, `data-model.md` §3.1, `contracts/websocket-protocol.md` §3.1, `quickstart.md` `V-04` |
| `FR-016` | Bidirectional block hides Line 2 (`Online`/`Last seen`) live for both users; restores live on unblock when no reverse block | `R-03`, `contracts/rest-api.md` §2, `contracts/websocket-protocol.md` §3.1, `contracts/ui-routes.md` §1 |
| `FR-017` | Presence restricted strictly to DM headers (never groups or sidebar rows) | `R-02`, `R-07`, `contracts/ui-routes.md` §1 |
| `FR-018` | Unblocked DM live `"[Name] is typing..."` (self excluded across tabs) | `R-04`, `contracts/websocket-protocol.md` §2/§3.2, `contracts/ui-routes.md` §2 |
| `FR-019` | Group live typing formatting (1, 2, 3+ active typers, deterministic ordering, self excluded) | `R-04`, `data-model.md` §3.2, `contracts/websocket-protocol.md` §3.2, `contracts/ui-routes.md` §2 |
| `FR-020` | Prompt typing clearance on send, draft clear, pause (`3.5s`/`5.0s`), switch, disconnect, or group departure/removal | `R-04`, `data-model.md` §3.2, `contracts/rest-api.md` §2, `contracts/websocket-protocol.md` §2–§4 |
| `FR-021` | Bidirectional typing suppression in blocked DMs (incl. mid-typing block, `0` disclosure) | `R-03`, `R-04`, `contracts/rest-api.md` §2, `contracts/websocket-protocol.md` §2.1 |
| `FR-022` | Dual-placement typing strictly inside open conversation (header subtitle + non-yanking bottom bubble); disabled in departed groups | `R-04`, `R-07`, `contracts/ui-routes.md` §2 |
| `FR-023` | Durable `last_seen_at`, delivery/read receipts, and group `read_at`; ephemeral `Online` & typing | `R-02`, `R-04`, `R-05`, `data-model.md` §1/§3 |
| `FR-024` | `001`–`009` integration, WCAG 2.2 AA (`320px`, `4.5:1`, `44x44px`, focus trap/restore, `Escape`), 100% English, rate limits, `0` prohibited controls | `R-04`, `R-06`, `R-07`, `contracts/rest-api.md` §3, `contracts/ui-routes.md` §1–§4, `quickstart.md` `V-08` |

### Invariants (`INV-1`–`INV-9`), Success Criteria (`SC-001`–`SC-006`), Clarifications & Edge Cases

- `INV-1` → `R-01`, `R-04`, `R-06` · `INV-2` → `R-02` · `INV-3` → `R-03` · `INV-4` → `R-05` · `INV-5` → `R-04`, `R-07` · `INV-6` → `R-05` · `INV-7` → `R-05`, `data-model.md` §2 · `INV-8` → `R-06`, `data-model.md` §2.3 · `INV-9` → `R-02`, `R-04`–`R-07`.
- `SC-001`–`SC-006` → Directly verified by `V-01`–`V-08` in [quickstart.md](quickstart.md) and CI gates.
- **Clarifications (Session 2026-12-30)**: All 5 Q&As and the repository-evidence note are incorporated verbatim: permanent `"Message details"` menu item opening slide-over drawer (`R-07`, `contracts/ui-routes.md` §4), dual-placement typing indicator (`R-07`, `contracts/ui-routes.md` §2), WhatsApp check icons + accessible labels/tooltips (`R-07`, `contracts/ui-routes.md` §3), 3-line DM header stack keeping `@username` visible alongside PartnerProfilePopover (`R-07`, `contracts/ui-routes.md` §1), compact left-aligned ephemeral typing bubble with animated dots (`R-07`, `contracts/ui-routes.md` §2), and shared-group block continuity (`quickstart.md` `V-07`).
- **Edge Cases**: Every edge case in `spec.md` maps directly to a concrete decision: multi-session presence & reading (`R-02`, `R-05`), live block/unblock while DM open (`R-03`), blocked sender fixed at `Sent` (`R-05`), active typer leaves/removed from group (`R-04`), typing auto-expiration/self-exclusion/display-name update (`R-04`), offline recipient reconnection catch-up & `>50`-unread cursor (`R-05`), deleted messages & system notices (`R-05`, `R-06`, `contracts/websocket-protocol.md` §4), post-send joiners & absence gaps (`data-model.md` §2.1), solo-member & all-unread-departed boundaries (`data-model.md` §2.2), non-sender/departed `Message details` refusal (`R-06`), mixed online/offline group members (`R-05`, `data-model.md` §2.2), brand-new user with no prior disconnect (`R-02`, `contracts/ui-routes.md` §1), and `320px` WCAG 2.2 AA / `Escape` continuity (`R-07`, `contracts/ui-routes.md` §4.2).

## Project Structure

### Documentation (this feature)

```text
specs/010-presence-typing-and-receipts/
├── spec.md                              # Source specification (untouched)
├── plan.md                              # This file (/speckit-plan output)
├── research.md                          # Phase 0 output (R-01 to R-07)
├── data-model.md                        # Phase 1 output (migration 0015, eligibility SQL, runtime state)
├── quickstart.md                        # Phase 1 output (V-01 to V-08 validation guide)
└── contracts/                           # Phase 1 output
    ├── rest-api.md                      # GET .../messages/{mid}/details, additive deltas, rate limits
    ├── websocket-protocol.md            # typing_start/stop frames & presence/typing/receipt events
    └── ui-routes.md                     # 3-line DM header, dual typing, check icons, MessageDetailsDrawer
```

### Source Code (repository root — affected paths only)

```text
RealTimeChat/
├── backend/
│   ├── alembic/versions/
│   │   └── 0015_presence_and_receipts.py # New migration (down_revision: 0014_member_interval_checks)
│   ├── app/
│   │   ├── main.py                      # Instantiate InMemoryTypingTracker, wire RealtimeLifecycleHandler, BlockPresenceNotifier, ConversationReceiptHook & broker offline callback on app.state
│   │   ├── core/
│   │   │   └── rate_limit.py            # Add MESSAGE_DETAILS_USER_RULE & TYPING_SIGNAL_USER_RULE
│   │   └── modules/
│   │       ├── accounts/
│   │       │   ├── infrastructure/
│   │       │   │   ├── models.py        # Add last_seen_at column + ck_users_last_seen_after_created on UserModel
│   │       │   │   └── repository.py    # Add update_last_seen(user_id, now_utc) & get_last_seen_map(user_ids)
│   │       │   └── api/dependencies.py  # Add get_typing_tracker / get_realtime_lifecycle_handler / get_block_presence_notifier / get_conversation_receipt_hook
│   │       ├── blocking/
│   │       │   ├── domain/ports.py      # Add minimal BlockPresenceNotifier protocol
│   │       │   ├── application/service.py # Notify BlockPresenceNotifier post-commit on block/unblock
│   │       │   └── api/router.py        # Pass block_presence_notifier to BlockingService
│   │       ├── realtime/
│   │       │   ├── domain/
│   │       │   │   ├── events.py        # Add presence_updated, typing_updated, message_receipt_updated; additive partner_presence & receipt_status
│   │       │   │   └── ports.py         # Add is_user_online & set_offline_callback on RealtimeBroker; add RealtimeLifecycleHandler protocol
│   │       │   ├── infrastructure/
│   │       │   │   ├── in_memory_broker.py # Implement is_user_online, became_online on register, and centralized 1 -> 0 offline callback in unregister_connection (covering WS close, disconnect_sessions, disconnect_user, close_connection, _deliver eviction)
│   │       │   │   └── typing_tracker.py   # New InMemoryTypingTracker (5.0s TTL, (started_at_utc, user_id) ordering)
│   │       │   └── api/router.py        # Handle typing_start/typing_stop frames (rate-limited), raise MAX_CLIENT_FRAMES_PER_WINDOW=40, invoke RealtimeLifecycleHandler.on_user_connected on connect
│   │       ├── conversations/
│   │       │   ├── domain/
│   │       │   │   ├── entities.py      # Add PartnerPresence; additive partner_presence on ConversationSummary
│   │       │   │   └── ports.py         # New minimal ConversationReceiptHook protocol (read receipts, departure receipt recalc, typing clear)
│   │       │   ├── infrastructure/repository.py # Query unblocked DM partner IDs & partner last_seen_at
│   │       │   ├── application/service.py # Populate partner_presence (null when blocked or group); invoke ConversationReceiptHook on mark_conversation_read, leave_group, remove_group_member
│   │       │   └── api/
│   │       │       ├── schemas.py       # Add PartnerPresenceResponse; additive partner_presence on ConversationSummaryResponse
│   │       │       └── router.py        # Inject realtime_broker into list_conversations/get_conversation/search_combined and ConversationReceiptHook into mark_read/leave_group/remove_group_member
│   │       └── messaging/
│   │           ├── domain/
│   │           │   ├── entities.py      # Add ReceiptStatus, MessageReaderEntry, MessageUnreadMemberEntry, MessageDetailsResult; additive receipt_status on MessageRecord
│   │           │   └── errors.py        # Add MessageDetailsForbiddenError (403); reuse existing MessageAlreadyDeletedError (409 message_already_deleted)
│   │           ├── infrastructure/
│   │           │   ├── models.py        # Add receipt_status on MessageModel; add MessageReceiptModel (message_receipts)
│   │           │   └── repository.py    # Single authoritative owner of all message_receipts & E(m) SQL: delivery/read upserts, monotonic aggregate & departure recalc, get_group_message_details
│   │           ├── application/
│   │           │   ├── service.py       # Record delivery after WS push on send_message, clear sender typing, get_group_message_details
│   │           │   └── realtime_lifecycle.py # Concrete RealtimeLifecycleHandler, BlockPresenceNotifier & ConversationReceiptHook implementation (keeps DAG strictly acyclic)
│   │           └── api/
│   │               ├── schemas.py       # Additive receipt_status on MessageItemResponse; MessageReaderResponse, MessageUnreadMemberResponse, MessageDetailsResponse
│   │               └── router.py        # Add GET /api/v1/conversations/{conversation_id}/messages/{message_id}/details
│   └── tests/
│       ├── conftest.py                  # Add message_receipts to TRUNCATE
│       ├── unit/                        # Typing tracker TTL/ordering, monotonic receipt lattice, presence/typing/receipt WS payloads, rate limits
│       └── integration/
│           └── test_presence_typing_and_receipts.py # US-14, US-36, US-37, US-38, multi-session presence, bidirectional block suppression, blocked-send Sent isolation, offline catch-up, departure recalc, solo boundary, post-join/gap exclusion, details auth/403/404/409/429
└── frontend/
    ├── src/
    │   ├── index.css                    # Add WCAG AA --receipt-read token (light & dark) + reduced-motion typing dot keyframes
    │   ├── app/
    │   │   └── App.tsx                  # Clear usePresenceTypingStore on sign-out
    │   └── features/
    │       ├── realtime/
    │       │   ├── types.ts             # Add TypingStartClientFrame, TypingStopClientFrame, PresenceUpdatedEvent, TypingUpdatedEvent, MessageReceiptUpdatedEvent; additive partner_presence & receipt_status
    │       │   ├── presence-typing-store.ts # New in-memory Zustand store (presenceByUserId, typingByConversationId, sendWsFrame handle)
    │       │   ├── control-store.ts     # Add messageDetailsCloseHandler / deleted notification for open MessageDetailsDrawer
    │       │   ├── event-handlers.ts    # Reconcile presence_updated, typing_updated, message_receipt_updated, message_created (clear typer), message_deleted (clear receipt & notify drawer), group_updated
    │       │   └── use-realtime-sync.ts # Register WS frame sender for typing_start/stop; clear typing & invalidate active message-details on reconnect
    │       ├── conversations/
    │       │   ├── types.ts             # Add PartnerPresenceResponse; additive partner_presence on ConversationSummaryResponse
    │       │   └── api.ts               # Map partnerPresence in toConversationSummary
    │       ├── messaging/
    │       │   ├── types.ts             # Add ReceiptStatus, MessageReaderEntry, MessageUnreadMemberEntry, MessageDetailsResponse; additive receipt_status / receiptStatus
    │       │   ├── api.ts               # Add MESSAGE_DETAILS_QUERY_KEY & useMessageDetailsQuery
    │       │   ├── date-format.ts       # Add shared formatRelativeDateTime ("Today, HH:MM" / "Yesterday, HH:MM" / "21 December 2026, HH:MM"), formatLastSeenLabel ("Last seen " + formatRelativeDateTime), & formatTypingLabel
    │       │   ├── use-typing-emitter.ts # Throttled typing_start (2.5s) & typing_stop (3.5s pause / empty / send / unmount)
    │       │   └── components/
    │       │       ├── MessageReceiptIndicator.tsx # WhatsApp Check / CheckCheck / accent CheckCheck + aria-label & title
    │       │       ├── TypingIndicatorBubble.tsx   # Compact left-aligned ephemeral typing bubble (DM dots + group text/dots)
    │       │       ├── MessageDetailsDrawer.tsx    # Slide-over right / full-width mobile drawer (Read by + Not yet read + solo empty + live updates)
    │       │       ├── MessageActionMenu.tsx       # Add permanent "Message details" menu item for own non-deleted active-group messages
    │       │       ├── MessageBubble.tsx           # Render MessageReceiptIndicator on own non-deleted bubbles; wire onOpenMessageDetails
    │       │       ├── MessageFeed.tsx             # Render TypingIndicatorBubble at bottom (only when near bottom); pass onOpenMessageDetails
    │       │       └── MessageComposer.tsx         # Wire useTypingEmitter (disabled when blocked/departed)
    │       └── shell/
    │           ├── conversation-data.tsx # Additive partnerPresence?: PartnerPresence | null
    │           ├── AppShell.tsx          # Wire MessageDetailsDrawer, live presence/typing selectors, Escape overlay precedence
    │           └── components/
    │               └── ConversationPanel.tsx # 3-line DM header (display_name, Online/Last seen/typing collapsing when blocked, @username) & group header typing subtitle replacement
    └── tests/
        ├── unit/
        │   ├── date-format-presence.test.ts
        │   ├── message-receipt-indicator.test.tsx
        │   ├── typing-indicator-bubble.test.tsx
        │   ├── message-details-drawer.test.tsx
        │   ├── message-action-menu-details.test.tsx
        │   └── realtime-presence-typing-receipts.test.ts
        └── e2e/
            └── presence-typing-and-receipts.spec.ts # V-01..V-08 Playwright E2E journeys (multi-tab, offline/online, 320px mobile)
```

**Structure Decision**: Extends the existing monorepo modular monolith cleanly across `accounts`, `blocking`, `conversations`, `messaging`, `realtime`, and `shell` with zero new top-level modules, zero new dependencies, zero external services, strictly acyclic backend dependencies (`messaging -> conversations -> blocking -> realtime -> accounts`), and 100% backward compatibility with `001`–`009`.

## Complexity Tracking

No Constitution Check violations require justification. `RealtimeLifecycleHandler`, `BlockPresenceNotifier`, and `ConversationReceiptHook` directly mirror `004`'s `SessionDisconnector` seam to preserve Constitution Principle V's acyclic module boundaries.
