# Implementation Plan: Direct Messages and Text Core

**Branch**: `003-direct-messages-and-text-core` | **Date**: 2026-12-26 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/003-direct-messages-and-text-core/spec.md` (covering `US-10`, `US-11`, `US-28`, `US-29`, `US-30`, 16 SP, Sprint 2)

## Summary

`003-direct-messages-and-text-core` builds directly on `001-accounts-and-sessions` and `002-responsive-app-shell` to deliver the open user directory (`US-10`), unique one-on-one direct messages with zero self-chat and zero duplicates (`US-11`), durable plain-text composing and sending with emojis and safe clickable `http://`/`https://` links (`US-28`), pure WhatsApp visual message anatomy (`US-29`), and strict text-only media rejection with zero prohibited controls (`US-30`).

The backend extends the existing FastAPI modular monolith (`accounts` adds `GET /api/v1/users/search`; new `conversations` and `messaging` modules follow strict acyclic `messaging -> conversations -> accounts` dependencies) backed by Alembic migration `0003_direct_messages_and_messages.py` (`conversations`, `conversation_members`, `messages` with canonical `dm_user_low_id < dm_user_high_id` uniqueness, per-member `opened_at` pre-first-message sidebar visibility, and monotonic `seq` keyset pagination). The frontend adds cohesive `features/conversations/` and `features/messaging/` slices plugging directly into `002`'s `ConversationDataProvider` and `ConversationPanel` seams with zero new dependencies, zero external services, session-only in-memory drafts, pure JSX linkification, atomic mixed-paste/drag-drop rejection, native `Intl.DateTimeFormat` (`hourCycle: "h23"`) formatting, WCAG 2.2 AA compliance, and 100% English UI strings.

## Technical Context

**Language/Version**: Backend Python 3.13+ (`uv`); Frontend TypeScript 5.7+ (`strict: true`, `noUncheckedIndexedAccess: true`) on Node.js 22 LTS (verified from `backend/pyproject.toml`, `frontend/package.json`, `.github/workflows/ci.yml`)  
**Primary Dependencies** (zero additions):
- *Backend*: FastAPI, Pydantic v2, Uvicorn (single async worker), SQLAlchemy 2.0 async (`asyncpg`), Alembic, `pwdlib[argon2]`, `PyJWT`, `httpx`
- *Frontend*: React `19.0.0`, `react-dom` `19.0.0`, `react-router-dom` `7.2.0`, Vite `6.1.0`, Tailwind CSS `4.0.6` (`@tailwindcss/vite`), `@tanstack/react-query` `5.66.0`, `zustand` `5.0.3`, `lucide-react` `0.475.0`, `@radix-ui/react-label`, `@radix-ui/react-slot`, `class-variance-authority`, `clsx`, `tailwind-merge`  
**Storage**: PostgreSQL 17 (`postgres:17-alpine` locally/CI; Neon PostgreSQL Free Tier with PgBouncer transaction pooling in prod). Existing migrations `0001_accounts_and_sessions.py` and `0002_hardening_idx_and_checks`; new migration `0003_direct_messages_and_messages.py` adds `conversations`, `conversation_members`, `messages`. Zero new browser storage keys (`localStorage` stays strictly `rtc_refresh_token`; drafts live in memory only).  
**Testing**:
- *Backend*: `ruff check`, `ruff format --check`, `mypy --strict app tests`, Alembic round-trip, `pytest --cov=app` (unit + real PostgreSQL integration, `fail_under = 85`)
- *Frontend*: `ESLint`, `tsc --noEmit`, `Vitest` + React Testing Library + `jsdom` (`test:coverage`: lines/statements >= 85%, functions >= 90%, branches >= 80%), `Playwright` E2E (Chromium)  
**Target Platform**: Render Free Tier Web Service (backend Linux container, 512 MB RAM, 0.1 shared CPU, single async worker) + Render Static Site (frontend SPA, viewports `320px` to wide desktop)  
**Project Type**: Full-stack web application monorepo (`backend/`, `frontend/`, `docker-compose.yml`)  
**Performance Goals**: Directory search capped at 20 rows (`250ms` client debounce); newest-page-first keyset message pagination (`50` default, `1..100` max, O(log n + limit) via `(conversation_id, created_at DESC, seq DESC)`); sender sees sent message immediately upon server commit; zero Neon Free Tier extension overhead (no `pg_trgm`)  
**Constraints**:
- Strictly text-only: zero media uploads, zero multipart endpoints, zero link previews, zero prohibited controls (`Constitution Principle I`)
- Zero new dependencies or external services (no Redis, no search service, no date/linkify/tooltip packages)
- Server UTC authority everywhere; client formats 24-hour (`hourCycle: "h23"`) in viewer local timezone
- Unicode code-point counting parity (`len(s)` in Python, `Array.from(s).length` in TS; no HTML `maxLength`)
- `InMemoryRateLimiter` keyed by authenticated `user_id` (`30/60s` directory search, `20/10s` message send)
- Private message bodies omitted from structured JSON logs; `Cache-Control: no-store` on `/api/v1/users/search` and `/api/v1/conversations*`
- WCAG 2.2 AA (`>= 4.5:1` contrast, `>= 44x44px` touch targets, `h-dvh`, zero overflow down to `320px`), 100% English UI; `.agents/skills/shadcn/SKILL.md` explicitly NOT applicable
- Backward compatibility with `001` routes/tests (`"No conversations yet"` heading preserved) and `002` shell history/focus/`Escape`/unavailable-notice contracts; `002`'s temporary `VITE_ENABLE_SHELL_TEST_SEAM` window seam is retired cleanly in `003` with `responsive-app-shell.spec.ts` `V-02`–`V-07` migrated to real PostgreSQL DMs (documented in [contracts/ui-routes.md](contracts/ui-routes.md) §5)  
**Scale/Scope**: Sprint 2 (`003-direct-messages-and-text-core`) — 5 backlog stories (`US-10`, `US-11`, `US-28`, `US-29`, `US-30`, 16 SP), 32 functional requirements (`FR-001`–`FR-032`), 9 invariants (`INV-1`–`INV-9`), 9 success criteria (`SC-001`–`SC-009`), 3 new PostgreSQL tables, 6 new REST endpoints, zero WebSocket changes (`004` deferred).

> **Environment Note (verified 2026-12-26)**: Active branch is `003-direct-messages-and-text-core`. Backend currently contains `app/core/*`, `app/modules/accounts/*`, and Alembic revisions `0001_accounts_and_sessions` and `0002_hardening_idx_and_checks`. Frontend contains `features/accounts/*` and `features/shell/*` matching `002-responsive-app-shell`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Pre-Design & Post-Design Gate Evaluation (`.specify/memory/constitution.md` v1.1.0)

| Principle | Pre-Design | Post-Design | Evidence / Notes |
| --- | --- | --- | --- |
| **I. Strict Text-Only Scope & Explicit Exclusions** | PASS | PASS | Zero media/upload endpoints, `extra="forbid"` on message send DTO, atomic rejection of image/file/mixed pastes and drag/drop (`R-08`), pure JSX literal formatting + `http://`/`https://` plain-text links with zero previews (`R-07`), zero prohibited controls, `EmptyStatePanel` removes `"or create a new group"` until `008` (`R-14`). |
| **II. Pure WhatsApp Message Anatomy & Accessible UI** | PASS | PASS | Chronological oldest-top feed, right own / left other / centered system-notice alignment, local calendar day separators (`"Today"`, `"Yesterday"`, `"21 December 2026"`), 24-hour `HH:MM` + inspectable full date/time, sender name strictly on left-aligned group messages (`R-10`, `R-13`, `contracts/feed-integration-seam.md`), WCAG 2.2 AA tokens (`R-14`), 100% English UI, `.agents/skills/shadcn/SKILL.md` excluded. |
| **III. Authoritative Domain Invariants & Privacy Boundaries** | PASS | PASS | Server-enforced UTC timestamps, `CHECK (dm_user_low_id < dm_user_high_id)` + `UNIQUE` pair preventing self-chat and duplicates under concurrency (`R-03`), uniform `404 conversation_unavailable` preventing existence leakage (`R-05`), literal `LIKE` escaping + self-exclusion + capped directory (`R-02`), server-side `1..2000` Unicode code-point validation (`R-06`). |
| **IV. Resource-Efficient Modern Stack (Render & Neon Free Tiers)** | PASS | PASS | Exact existing stack, zero new dependencies, zero Redis/search extensions, PgBouncer-compatible async pooling reused unmodified, capped directory (`20`) and keyset pagination (`50` default) bound memory/bandwidth (`R-02`, `R-04`). |
| **V. Modular Monolith & Clean Architectural Boundaries** | PASS | PASS | Strict acyclic `messaging -> conversations -> accounts` module layout (`R-01`). Frontend mirrors domain boundaries with `features/conversations/` and `features/messaging/` plugging cleanly into `002`'s `ConversationDataProvider` and `ConversationPanel` seams. No speculative empty folders (`blocking`, `realtime`) created. |
| **VI. Security, Cross-Origin Multi-Device Auth & Real Transactional Email** | PASS | PASS | Reuses `001`'s `get_current_user` (JWT + active `device_sessions` check) on all 6 endpoints; `Cache-Control: no-store` extended to search and conversation routes; `message_body` key added to JSON log redaction (`R-13`); user-keyed neutral `429` rate limiting (`R-09`). Zero email/auth contract changes. |
| **VII. Reliability, Multi-Device Consistency & Honest Offline Recovery** | PASS | PASS | Permanent PostgreSQL persistence for DMs and messages; atomic `INSERT ... ON CONFLICT` DM creation; transient send failures and `429` throttles preserve drafts without falsely showing messages as sent (`FR-018`, `FR-032`). Live push/catch-up and offline `"Not sent"`/`"Retry"` queue remain cleanly scoped to `004`/`012`. |
| **VIII. Test-Backed Quality Gates & Spec-Driven Delivery** | PASS | PASS | Full existing CI parity planned (`ruff`, `mypy --strict`, Alembic round-trip, `pytest`, `ESLint`, `tsc --noEmit`, `Vitest`, `Playwright E2E`). `V-01`–`V-09` in [quickstart.md](quickstart.md) cover all stories and negative/concurrency paths. Zero unresolved ambiguities requiring `grill-me`. |

**Gate status**: **PASS (Pre-Design 8/8, Post-Design 8/8)**. No constitutional violations exist.

---

## Phase 0 & Phase 1 Artifacts

- **Phase 0 Research**: [research.md](research.md) — 14 decisions (`R-01`–`R-14`) in strict `Decision / Rationale / Alternatives considered` format resolving all deferred items (`MAX_DIRECTORY_RESULTS = 20`, `MESSAGE_PAGE_SIZE = 50`, counter threshold `1,800`/`1,950`/`2,000`, rate limits `30/60s` & `20/10s`, atomic mixed-paste rejection, `hourCycle: "h23"` formatting, direct-link resolution, reusable group feed seam, and WCAG 2.2 AA styling tokens).
- **Phase 1 Data Model**: [data-model.md](data-model.md) — `users` directory projection (unchanged table), `conversations`, `conversation_members`, `messages` (migration `0003_direct_messages_and_messages.py`), constraints, indexes, race-safe upsert SQL, keyset pagination cursor math, client-only `DraftStore` / `DaySeparator` / `BubbleTimeDisplay` rules, and `004`–`012` forward compatibility.
- **Phase 1 Contracts**:
  - [contracts/rest-api.md](contracts/rest-api.md) — 6 new REST endpoints under `/api/v1` with auth, headers, rate limits, DTOs, neutral errors, and backward compatibility guarantees.
  - [contracts/ui-routes.md](contracts/ui-routes.md) — Delta over `002` routes, directory search & DM list UX, exact English copy, pure WhatsApp anatomy, composer & media-rejection rules, WCAG 2.2 AA requirements, and intentional `002` test deltas.
  - [contracts/feed-integration-seam.md](contracts/feed-integration-seam.md) — Pure props-driven `<MessageFeed>` / `FeedItem` interface verifying group sender-label and centered system-notice variants without exposing synthetic groups in production.
- **Phase 1 Validation Guide**: [quickstart.md](quickstart.md) — Prerequisites, setup/migration/CI commands, and `V-01`–`V-09` E2E scenarios mapped to `US` and `SC`.

---

## Full Requirement, Invariant & Edge-Case Traceability

### User Stories (`US-10`, `US-11`, `US-28`, `US-29`, `US-30`) → Design Map

- **`US-10` (Open user directory, 2 SP)** → `R-01`, `R-02`, `R-09`, `data-model.md` §1, `contracts/rest-api.md` §1, `contracts/ui-routes.md` §2, `quickstart.md` `V-01`/`V-09`
- **`US-11` (Unique 1-on-1 DM, 3 SP)** → `R-01`, `R-03`, `R-05`, `R-12`, `data-model.md` §2–§3, `contracts/rest-api.md` §2–§4, `contracts/ui-routes.md` §1–§2, `quickstart.md` `V-02`
- **`US-28` (Plain-text composing & sending, 5 SP)** → `R-04`, `R-06`, `R-07`, `R-09`, `R-11`, `data-model.md` §4–§5, `contracts/rest-api.md` §5–§6, `contracts/ui-routes.md` §4, `quickstart.md` `V-03`/`V-04`/`V-07`/`V-09`
- **`US-29` (Pure WhatsApp visual anatomy, 3 SP)** → `R-04`, `R-10`, `R-13`, `R-14`, `data-model.md` §4–§5, `contracts/feed-integration-seam.md`, `contracts/ui-routes.md` §4, `quickstart.md` `V-05`/`V-07`
- **`US-30` (Strict text-only media rejection, 3 SP)** → `R-07`, `R-08`, `R-14`, `contracts/rest-api.md` §6, `contracts/ui-routes.md` §3–§4, `quickstart.md` `V-04`/`V-06`

### Functional Requirements (`FR-001`–`FR-032`) → Plan / Artifact Map

| FR | Summary | Design Location |
| --- | --- | --- |
| `FR-001` | Active authenticated session required for all directory/DM/message operations | `contracts/rest-api.md` (all 6 endpoints reuse `get_current_user`), `R-05` |
| `FR-002` | Open user directory search control inside sidebar, zero friend requests | `contracts/ui-routes.md` §2, `contracts/rest-api.md` §1 |
| `FR-003` | Case-insensitive partial matching (`display_name`/`username`, optional leading `@`, literal special chars) | `R-02`, `data-model.md` §1, `contracts/rest-api.md` §1 |
| `FR-004` | Empty/whitespace/lone-`@` input never dumps all users | `R-02`, `data-model.md` §1, `contracts/rest-api.md` §1, `contracts/ui-routes.md` §2 |
| `FR-005` | Display authoritative `display_name` (spaces preserved) and `@username` (original casing) as selectable targets | `data-model.md` §1, `contracts/rest-api.md` §1, `contracts/ui-routes.md` §2 |
| `FR-006` | Exclude signed-in user from directory results; self-only match shows empty state | `R-02`, `data-model.md` §1, `contracts/rest-api.md` §1 |
| `FR-007` | Deterministic ordering, bounded cap (`20`), friendly empty state (`"No users found."`) | `R-02`, `data-model.md` §1, `contracts/ui-routes.md` §2–§3 |
| `FR-008` | Brand-new DM created immediately, search bar cleared, empty prompt, visible to initiator only until 1st message | `R-03`, `R-11`, `data-model.md` §2–§3, `contracts/rest-api.md` §3, `contracts/ui-routes.md` §2–§3 |
| `FR-009` | Reopening existing DM preserves history, clears search bar, zero duplicates | `R-03`, `R-11`, `contracts/rest-api.md` §3, `contracts/ui-routes.md` §2 |
| `FR-010` | Strictly 1 unique DM per unordered pair `{A, B}` incl. concurrent requests | `R-03`, `data-model.md` §2 (`uq_conversations_dm_pair`, `ON CONFLICT DO NOTHING`) |
| `FR-011` | Self-chat strictly disallowed across UI, direct links, and API | `R-03`, `R-05`, `data-model.md` §2 (`ck_conversations_dm_pair_ordered`), `contracts/rest-api.md` §3 |
| `FR-012` | Missing user / non-participant / malformed ID returns neutral `"That conversation is not available."` | `R-05`, `R-12`, `contracts/rest-api.md` §3–§6, `contracts/ui-routes.md` §1 |
| `FR-013` | Sidebar lists user's real DMs (partner `display_name` + `@username`; empty DMs only for opener until 1st message) | `R-03`, `R-11`, `data-model.md` §3, `contracts/rest-api.md` §2, `contracts/ui-routes.md` §2 |
| `FR-014` | Plain-text/emoji composer, session-only in-memory per-conversation drafts, outer trim preserving internal whitespace/newlines | `R-06`, `R-11`, `data-model.md` §4–§5, `contracts/ui-routes.md` §4 |
| `FR-015` | 2,000 Unicode code-point limit, counter/warning (`1,800`/`1,950`/`2,000`), paste truncation + warning, server rejection | `R-06`, `data-model.md` §4, `contracts/rest-api.md` §6, `contracts/ui-routes.md` §4 |
| `FR-016` | Block empty/whitespace-only sends client- and server-side | `R-06`, `data-model.md` §4, `contracts/rest-api.md` §6, `contracts/ui-routes.md` §4 |
| `FR-017` | `Shift+Enter` inserts newline; `Enter` and visible `Send` button send and clear composer | `contracts/ui-routes.md` §4, `quickstart.md` `V-03` |
| `FR-018` | Sent message appears immediately, persists UTC; transient error preserves draft without false send | `R-04`, `contracts/rest-api.md` §6, `contracts/ui-routes.md` §3–§4 |
| `FR-019` | Formatting characters (`*`, `_`, `~`, `` ` ``, `#`) stay strictly literal plain text | `R-07`, `contracts/ui-routes.md` §4 |
| `FR-020` | Safe linkification for explicit `http://`/`https://` only; trailing punctuation outside; balanced parens preserved; unsafe/bare inert | `R-07`, `contracts/ui-routes.md` §4, `quickstart.md` `V-04` |
| `FR-021` | Chronological feed (`created_at`, `seq`), newest-page-first (`50`), older-page loading with stable scroll | `R-04`, `R-11`, `data-model.md` §4, `contracts/rest-api.md` §5, `contracts/ui-routes.md` §4 |
| `FR-022` | Own right, other left, group system notice centered & distinct | `R-13`, `contracts/feed-integration-seam.md`, `contracts/ui-routes.md` §4 |
| `FR-023` | Horizontal day separators (`"Today"`, `"Yesterday"`, `"21 December 2026"`) in viewer local calendar day | `R-10`, `data-model.md` §5, `contracts/ui-routes.md` §4 |
| `FR-024` | 24-hour `HH:MM` on every bubble + inspectable full 24-hour date/time (desktop hover/focus & touch/keyboard trigger) | `R-10`, `data-model.md` §5, `contracts/ui-routes.md` §4 |
| `FR-025` | Sender `display_name` shown only on left-aligned messages in groups; omitted in own bubbles and all DMs | `R-13`, `contracts/feed-integration-seam.md`, `contracts/ui-routes.md` §4 |
| `FR-026` | Real DMs verified E2E; reusable `<MessageFeed>` seam verifies group sender-label & system-notice variants with zero synthetic prod groups | `R-13`, `contracts/feed-integration-seam.md`, `quickstart.md` `V-05` |
| `FR-027` | Clean atomic rejection of pasted, dragged, dropped, multi-file, and mixed text+media payloads with polite notice | `R-08`, `contracts/ui-routes.md` §4, `quickstart.md` `V-06` |
| `FR-028` | Zero prohibited/out-of-scope controls (incl. no dead `"New group"` or disabled filters) | `R-14`, `contracts/ui-routes.md` §3–§5, `quickstart.md` `V-06` |
| `FR-029` | Zero link previews, thumbnails, cards, titles, or embedded players | `R-07`, `contracts/ui-routes.md` §4, `quickstart.md` `V-04` |
| `FR-030` | Authoritative `display_name` (spaces preserved) & original-casing `@username` across directory, sidebar, header, group seam | `R-02`, `R-11`, `data-model.md` §1–§4, `contracts/ui-routes.md` §2/§4 |
| `FR-031` | Seamless `002` shell integration, `Escape` guard, focus movement/restoration, WCAG 2.2 AA, 320px overflow 0, 100% English | `R-11`, `R-12`, `R-14`, `contracts/ui-routes.md` §1/§6, `quickstart.md` `V-08` |
| `FR-032` | Rate limiting on directory search and message sending with neutral retry-later notice and draft preservation | `R-09`, `contracts/rest-api.md` Rate Limiting Summary, `quickstart.md` `V-09` |

### Invariants (`INV-1`–`INV-9`), Success Criteria (`SC-001`–`SC-009`), Clarifications & Edge Cases

- `INV-1` → `R-05`, `R-12`, `contracts/rest-api.md` (all 6 endpoints) · `INV-2` → `R-02`, `data-model.md` §1 · `INV-3` → `R-03`, `data-model.md` §2–§3 · `INV-4` → `R-06`, `R-07`, `data-model.md` §4 · `INV-5` → `R-04`, `R-10`, `R-13`, `contracts/feed-integration-seam.md` · `INV-6` → `R-08`, `R-14` · `INV-7` → `R-03`, `R-04`, `R-11` · `INV-8` → `R-11`, `R-14`, `contracts/ui-routes.md` §6 · `INV-9` → `R-09`, `contracts/rest-api.md`.
- `SC-001`–`SC-009` → Directly verified by `V-01`–`V-09` in [quickstart.md](quickstart.md) and existing CI gates.
- **Clarifications (Session 2026-12-26)**: All 9 Q&As and both repository-evidence notes are incorporated without deviation (pre-first-message visibility `R-03`; newest-page-first pagination `R-04`/`R-11`; paste truncation at 2,000 code points `R-06`; atomic mixed-paste rejection `R-08`; observable rate limiting `R-09`; search auto-clear on selection `R-11`; session-only in-memory drafts `R-11`; explicit `http://`/`https://` linkification only `R-07`; 24-hour `hourCycle: "h23"` format + desktop hover/focus & touch/keyboard detail inspection `R-10`).
- **Edge Cases**: Every edge case group in `spec.md` maps directly to a concrete decision (`ON CONFLICT DO NOTHING` concurrent DM creation `R-03`; `CHECK (low < high)` self-chat prevention `R-03`; uniform `404` non-existent/non-participant/malformed ID `R-05`; `""`/`"   "`/`"@"`/literal `\`, `%`, `_`/self-only/single-char directory guards `R-02`; 0/1/2000/paste-truncation/internal-newline message bounds `R-06`; trailing punctuation/balanced parens/multiple links/unsafe schemes `R-07`; mixed/multi-file/feed-drop rejection `R-08`; midnight/same-minute `seq`/reload/pagination scroll anchor `R-04`/`R-10`/`R-11`; `429`/transient error draft preservation `R-09`/`contracts/ui-routes.md` §4; `320px`/mobile focus/`Escape` continuity `R-11`/`R-14`).

## Project Structure

### Documentation (this feature)

```text
specs/003-direct-messages-and-text-core/
├── spec.md                              # Source specification (untouched)
├── checklists/
│   └── requirements.md                  # Phase 1 checklist (untouched)
├── plan.md                              # This file (/speckit-plan output)
├── research.md                          # Phase 0 output (R-01 to R-14)
├── data-model.md                        # Phase 1 output (DB schema, queries, client rules)
├── quickstart.md                        # Phase 1 output (V-01 to V-09 validation guide)
└── contracts/                           # Phase 1 output
    ├── rest-api.md                      # 6 new /api/v1/* endpoints & rate limits
    ├── ui-routes.md                     # Delta over 002 UI contract & WCAG 2.2 AA
    └── feed-integration-seam.md         # Reusable MessageFeed group/notice seam
```

### Source Code (repository root — affected paths only)

```text
RealTimeChat/
├── backend/
│   ├── alembic/
│   │   ├── env.py                       # Import conversations & messaging ORM models
│   │   └── versions/
│   │       └── 0003_direct_messages_and_messages.py
│   ├── app/
│   │   ├── main.py                      # Mount conversations_router & messaging_router; extend _NO_STORE_PREFIXES
│   │   ├── core/
│   │   │   ├── logging.py               # Add "message_body" to _SENSITIVE_KEY_PARTS
│   │   │   └── rate_limit.py            # Add DIRECTORY_SEARCH_USER_RULE & MESSAGE_SEND_USER_RULE
│   │   └── modules/
│   │       ├── accounts/                # Extend existing module (zero circular deps)
│   │       │   ├── domain/entities.py   # Add DirectoryUserEntry
│   │       │   ├── infrastructure/repository.py # Add search_directory_users() & get_users_by_ids()
│   │       │   ├── application/service.py # Add search_directory()
│   │       │   └── api/
│   │       │       ├── schemas.py       # Add DirectoryUserEntryResponse & DirectorySearchResponse
│   │       │       └── router.py        # Add GET /api/v1/users/search
│   │       ├── conversations/           # New module for DM lifecycle & membership
│   │       │   ├── domain/
│   │       │   │   ├── entities.py      # ConversationSummary, DmMember
│   │       │   │   └── errors.py        # ConversationUnavailableError (404), SelfChatNotAllowedError (400)
│   │       │   ├── infrastructure/
│   │       │   │   ├── models.py        # ConversationModel, ConversationMemberModel
│   │       │   │   └── repository.py    # Race-safe DM upsert, sidebar query, membership check
│   │       │   ├── application/
│   │       │   │   └── service.py       # list_visible_dms, open_or_create_dm, get_conversation, require_participant
│   │       │   └── api/
│   │       │       ├── schemas.py       # OpenDmRequest (extra="forbid", recipient_id: str), ConversationSummaryResponse, ConversationListResponse, OpenDmResponse
│   │       │       └── router.py        # GET /conversations, POST /conversations/dm, GET /conversations/{id}
│   │       └── messaging/               # New module for plain-text messages & pagination
│   │           ├── domain/
│   │           │   ├── entities.py      # MessageRecord, MessagePage
│   │           │   ├── errors.py        # MessageValidationError (422)
│   │           │   └── validators.py    # trim & 1..2000 Unicode code-point validator
│   │           ├── infrastructure/
│   │           │   ├── models.py        # MessageModel
│   │           │   └── repository.py    # Keyset page query, insert + update last_message_at
│   │           ├── application/
│   │           │   ├── cursor.py        # Base64url (created_at, seq) cursor encode/decode
│   │           │   └── service.py       # list_messages, send_message (imports accounts.domain.errors.RateLimitedError)
│   │           └── api/
│   │               ├── schemas.py       # SendMessageRequest (extra="forbid"), MessageItemResponse, MessagePageResponse
│   │               ├── router.py        # GET/POST /api/v1/conversations/{conversation_id}/messages
│   │               └── test_router.py   # Test-only POST /api/v1/__test__/seed-messages (APP_ENV=test + stub only)
│   └── tests/
│       ├── conftest.py                  # Add messages, conversation_members, conversations to TRUNCATE
│       ├── unit/                        # Directory escaping, message validator, cursor codec, DM pair ordering
│       └── integration/                 # Directory search, concurrent DM race, self-chat, pagination, auth isolation, rate limits
└── frontend/
    ├── src/
    │   ├── index.css                    # Add WCAG AA bubble/separator/notice semantic tokens (light & dark)
    │   ├── app/
    │   │   ├── App.tsx                  # Clear draft store in handleSignedOut
    │   │   └── router.tsx               # Keep existing routes; RealConversationsProvider inside AuthGuard (parent pass-through)
    │   └── features/
    │       ├── shell/
    │       │   ├── conversation-data.tsx # Backward-compat optional partnerUsername/type, useHasConversationDataProvider(), retire VITE_ENABLE_SHELL_TEST_SEAM
    │       │   ├── AppShell.tsx         # Integrate DirectorySearch, direct-link fallback GET /conversations/:id, MessageFeed/Composer
    │       │   └── components/
    │       │       ├── ShellSidebar.tsx # Mount DirectorySearch above DM list; show @username on DM rows
    │       │       ├── EmptyStatePanel.tsx # Update copy per A-006 (remove "or create a new group")
    │       │       └── ConversationPanel.tsx # Host @username subtitle, drag/drop media guard, MessageFeed, MessageComposer
    │       ├── conversations/           # New frontend slice (mirrors backend)
    │       │   ├── api.ts               # TanStack Query hooks (useDirectorySearch, useConversationsQuery, useOpenDm, useConversationDetail)
    │       │   ├── types.ts             # DirectoryUserEntry, ConversationSummaryResponse, OpenDmResponse
    │       │   └── components/
    │       │       └── DirectorySearch.tsx # Debounced search input, empty/loading/429 states, selectable rows
    │       └── messaging/               # New frontend slice (mirrors backend)
    │           ├── api.ts               # useMessagesInfiniteQuery, useSendMessage
    │           ├── types.ts             # MessageItemResponse, MessagePageResponse, FeedItem union
    │           ├── draft-store.ts       # In-memory Zustand per-conversation drafts
    │           ├── validation.ts        # Code-point count/slice, trim check, counter threshold helpers
    │           ├── linkify.tsx          # Safe JSX http/https tokenizer (no previews, trailing punctuation rules)
    │           ├── date-format.ts       # Local day separator & h23 24-hour time formatting
    │           └── components/
    │               ├── MessageFeed.tsx  # Reusable pure props-driven feed (DM + group seam), scroll anchor
    │               ├── MessageBubble.tsx # Own/other alignment, literal text + links, hover/focus/tap time popover
    │               ├── DaySeparator.tsx # Centered "Today" / "Yesterday" / "21 December 2026"
    │               ├── SystemNotice.tsx # Centered visually distinct group notice (seam)
    │               └── MessageComposer.tsx # Auto-grow textarea, Enter/Shift+Enter/Send, counter, paste media rejection
    └── tests/
        ├── unit/
        │   ├── app-shell.test.tsx       # Update copy assertions for A-006 & searchbox assertions (L309, L1179)
        │   ├── conversation-data.test.tsx # Remove obsolete VITE_ENABLE_SHELL_TEST_SEAM tests
        │   ├── logout-and-guard.test.tsx # Verify clearAllDrafts() on current-tab sign-out
        │   ├── directory-search.test.tsx
        │   ├── message-validation.test.ts
        │   ├── linkify.test.tsx
        │   ├── date-format.test.ts
        │   ├── message-feed.test.tsx    # Covers DM + reusable group sender-label & system-notice seam
        │   └── message-composer.test.tsx
        └── e2e/
            ├── responsive-app-shell.spec.ts # Retire window seam; migrate V-02..V-07 to real PostgreSQL DMs per contracts/ui-routes.md §5
            └── direct-messages-and-text-core.spec.ts # V-01..V-09 Playwright journeys
├── frontend/.env.example                # Remove obsolete VITE_ENABLE_SHELL_TEST_SEAM comment
└── .github/workflows/ci.yml             # Remove VITE_ENABLE_SHELL_TEST_SEAM env var & seam-stripping grep step
```

**Structure Decision**: Extends the existing monorepo modular monolith cleanly with `conversations` and `messaging` modules on both backend and frontend, keeping `messaging -> conversations -> accounts` strictly acyclic (`messaging` imports `app.modules.accounts.domain.errors.RateLimitedError` directly, and test-only `POST /api/v1/__test__/seed-messages` lives in `backend/app/modules/messaging/api/test_router.py` gated on `APP_ENV == "test"` and `EMAIL_PROVIDER == "stub"`). Zero speculative future-sprint directories, zero new dependencies, and zero modifications to `001` auth/profile APIs or `001` E2E tests. `002`'s temporary `VITE_ENABLE_SHELL_TEST_SEAM` window seam is retired cleanly in `003` per `002` `contracts/conversation-data-seam.md` §3.

## Complexity Tracking

No Constitution Check violations require justification. The reusable `<MessageFeed>` props-driven seam (`contracts/feed-integration-seam.md`) directly satisfies `FR-026` with zero production overhead or synthetic routes.
