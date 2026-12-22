<!--
Sync Impact Report
- Version change: 1.0.0 -> 1.1.0
- Bump rationale: MINOR — materially expanded mandatory workflow and governance rules to require consulting the project owner via `/grill-me` on any doubt, error, discrepancy, incoherence, incongruity, or inconsistency.
- Modified principles:
  - VIII. Test-Backed Quality Gates & Spec-Driven Delivery (added mandatory `grill-me` escalation rule)
- Modified sections:
  - Development Workflow & Quality Gates (added item 6 enforcing `grill-me` escalation before proceeding)
  - Governance (added explicit escalation rule bullet)
- Added principles: None
- Added sections: None
- Removed sections: None
- Follow-up TODOs / deferred items:
  - Deferred provider selection: choose between Resend and Brevo as the concrete HTTP Email API adapter implementing `EmailSender` during `001-accounts-and-sessions` `/speckit-plan`.
- Scope note: Dependent templates and commands read `.specify/memory/constitution.md` at runtime and were not modified.
-->

# RealTimeChat Constitution

## Core Principles

### I. Strict Text-Only Scope & Explicit Exclusions (NON-NEGOTIABLE)

RealTimeChat is strictly a text-only real-time messaging application. Every specification, design, API contract, and UI screen MUST enforce this boundary without exception.

- **Prohibited media and communication features:** The application MUST NOT support sending or receiving images, photos, graphics, files, documents, attachments, voice notes, audio clips, voice calls, video calls, stickers, animated GIFs, or rich link previews (no thumbnails, summary cards, titles, or embedded media).
- **Explicitly out-of-scope features:** The application MUST NOT include emoji reactions on messages, pinned messages, global message search across all conversations, rich text formatting, self-chat ("personal note" threads), disappearing or self-destructing messages, reply threads, sub-channels, multi-channel communities, automated bots, polls, temporary status stories, or platform-wide administrative moderation, reporting, or analytics dashboards.
- **Clean rejection and absent controls:** Any attempt to paste, drag, drop, or otherwise attach non-text media into the composer MUST be rejected cleanly with a brief, polite notice explaining that only text messages are supported. Controls for prohibited or out-of-scope features MUST NOT exist in the UI or API.
- **Plain-text message contract:** Messages MUST contain plain text only, supporting standard keyboard emojis. Web addresses MUST render as clickable plain-text links without previews. Formatting characters (such as `*hello*` or `# title`) MUST render literally as plain text. Each message MUST be non-empty after trimming whitespace and MUST NOT exceed 2,000 characters, with clear visual feedback as the user approaches or reaches the limit. Pressing `Enter` MUST send the message, `Shift+Enter` MUST insert a newline, and a clearly visible `Send` button MUST support mouse and touch input.

**Rationale:** Bounding the product strictly to plain-text messaging keeps delivery predictable, avoids unnecessary storage and media-processing overhead on free-tier infrastructure, and guarantees precision on core messaging semantics.

### II. Pure WhatsApp Message Anatomy & Accessible UI

The user interface MUST follow pure WhatsApp-style messaging conventions in a modern, responsive, accessible web experience.

- **Responsive split layout:** Desktop viewports MUST display the unified conversation sidebar on the left and the active conversation panel on the right simultaneously. Mobile viewports MUST switch cleanly between the full-screen conversation list and the open conversation with a clear Back control. Brand-new accounts and unselected desktop views MUST display calm, helpful empty states.
- **Unified live-sorted sidebar:** Direct messages (DMs) and groups MUST appear together in one unified list ordered strictly from most recent activity at the top to oldest at the bottom, reordering live without reload. Above the list, the sidebar MUST provide quick filters (`All`, `Direct messages`, `Groups`, `Unread`) and a single search bar matching existing conversation names and registered users from the open directory (never message bodies across conversations). Each row MUST show the conversation name, a short preview of the latest visible message or system notice (empty after a DM clear until new activity), timestamp, and an unread count badge when unread messages exist.
- **Pure WhatsApp feed anatomy:** Messages MUST flow chronologically from top to bottom (oldest at the top, newest at the bottom). Own messages MUST align right, other participants' messages MUST align left, and group system notices MUST be centered and visually distinct. Horizontal day separators (`"Today"`, `"Yesterday"`, or full calendar dates such as `"21 December 2026"`) MUST divide calendar days. Every message bubble MUST show the exact send time, with full date and time inspectable (e.g., via hover or message details). Sender display names MUST appear above the text ONLY on other participants' left-aligned messages inside groups, and MUST be omitted on own messages and inside 1-on-1 DMs.
- **Unread divider and reading stability:** Opening a conversation with unread messages MUST display an `"Unread messages"` divider directly above the first unread message and clear the unread badge once viewed. When near the bottom, incoming messages MUST scroll gently into view. When scrolled upward reading older history, incoming messages MUST NOT yank the viewport; reading position MUST remain stable and a `"Jump to latest"` button MUST appear to return to the bottom in one click or tap.
- **Accessibility and visual governance:** All user-facing screens, contrast ratios, touch targets, focus indicators, and keyboard interactions MUST meet WCAG 2.2 AA standards. The portfolio-specific skill `.agents/skills/shadcn/SKILL.md` (Vanilla HTML/CSS static site rules for GitHub Pages) explicitly does **NOT** apply to RealTimeChat.
- **Language consistency:** All Spec Kit specifications, plans, tasks, code comments, and user-facing UI strings MUST be written in English, preserving the exact UI literals defined in `docs/project-statement.md` and `docs/user-stories/`.

**Rationale:** Familiar WhatsApp visual conventions minimize cognitive load, WCAG 2.2 AA guarantees usability across devices, and a single language across docs, specs, and UI eliminates drift around exact user-facing labels.

### III. Authoritative Domain Invariants & Privacy Boundaries (NON-NEGOTIABLE)

The backend server MUST be the single source of truth for UTC timestamps, chronological ordering, authorization, visibility boundaries, and all domain invariants. Client-side state or hidden UI controls MUST NEVER replace server-side enforcement.

- **Accounts and open directory:** Every user MUST have a permanent account with a trimmed display name (1–50 characters, updated consistently across headers, sidebars, member lists, blocked lists, and message history), a permanent case-insensitive unique username (3–30 characters: letters, numbers, underscores, or hyphens, no spaces), a case-insensitive unique valid email address, and a password of at least 8 characters. The directory MUST be open to all signed-in users without friend requests or approval steps.
- **Direct messages:** Exactly one unique DM conversation MUST exist per distinct pair of users; opening a DM with an existing partner MUST reopen that thread without creating duplicates. Self-chat MUST be prevented. Users MUST be able to hide a DM solely from their own sidebar (reappearing when reopened via search or upon new activity) and permanently clear a DM solely on their own side (removing all earlier messages, preview, and in-conversation search results for them while leaving the other participant's copy completely intact).
- **Group lifecycle, capacity, and roles:** Creating a group MUST require a trimmed name (1–100 characters), allow an optional description (up to 500 characters), require at least 2 total participants (creator plus at least 1 other user), and enforce a maximum of 100 active members. The creator starts as `Admin`; multiple `Admin`s MAY coexist. Only `Admin`s MAY rename the group, update its description, add new members, remove any other member (including another `Admin`), promote a `Regular Member` to `Admin`, or demote another `Admin` to `Regular Member`. The last remaining `Admin` MUST NOT demote themselves. If the last remaining `Admin` leaves while other members remain, the `Admin` role MUST transfer automatically to the longest-standing active member. If a group drops to 1 remaining member, it MUST remain open with that sole `Admin`. Centered chronological system notices MUST be recorded for group creation, member addition, voluntary departure, removal, rename, promotion, and demotion.
- **Strict membership visibility boundaries:** Visibility boundaries MUST be enforced consistently in both the message feed and in-conversation search. Newly added members MUST see only messages sent from their join time onward. Departed or removed members MUST immediately stop receiving post-departure messages and updates, MUST lose send/edit/delete/reply permissions, MUST retain read-only access to the history they could see up to departure, and MUST be able to remove the group from their sidebar. Re-added former members MUST NEVER see messages sent during their absence; if they had removed the departed group from their sidebar before re-joining, they MUST start fresh from their re-join time without reviving pre-departure history or the absence gap.
- **15-minute edit and delete window:** Authors MAY edit or delete only their own messages strictly within 15 minutes of server-recorded UTC `created_at`. After 15 minutes, the server MUST reject edits and deletions even if attempted from an already-open view. Edits MUST keep original chronological order, obey plain-text/non-empty/2,000-character rules, and display an `"Edited"` label. Deletions MUST replace the message in place with `"This message was deleted"` for all participants who could see it and update quoted previews live. Editing and deleting MUST be disabled and rejected in blocked DMs (even within 15 minutes) and in departed read-only groups.
- **Quoted replies:** Active participants MAY reply quoting any visible message. Clicking or tapping a quoted preview MUST jump to and briefly highlight the original when visible. Deleting the original message MUST update all referencing quoted previews live to indicate the original was deleted.
- **Discreet WhatsApp-style blocking:** Blocking MUST remain completely discreet: the server and UI MUST NEVER send a notification or reveal a block state to the blocked user. The blocker MUST see a clear blocked notice with an `Unblock` option. While a block is active, neither user can exchange new DMs. If the blocked user attempts to send a DM, no block error is revealed and the attempt remains isolated to the blocked user's own view marked `"Sent"` (never transitioning to `Delivered` or `Read`); the server MUST NEVER deliver or queue that attempt for the blocker and MUST NEVER deliver it retroactively if unblocked. Pre-block DM history remains visible (unless cleared), editing/deleting prior DM messages is disabled for both users, and `Online`, `Last seen`, and typing indicators MUST be hidden bidirectionally. A blocked user MUST NOT be able to add the blocker to any new or existing group, while already-shared groups MUST continue operating normally for both.
- **Symmetric delivery and read receipts:** In DMs, messages MUST progress `Sent -> Delivered -> Read` (holding at `Sent` while the recipient is offline). In groups, `Delivered` MUST be reached once all current active members (excluding the sender and anyone who left or was removed) have received the message, and `Read` MUST be reached once all current active members have viewed it, recalculating immediately when an unread member leaves or is removed. Group senders MUST be able to inspect per-member message details showing who has read the message, at what exact date and time, and which active members have not.

**Rationale:** Exact server-enforced invariants protect privacy guarantees, eliminate client tampering, and remove ambiguity across multi-user edge cases such as blocking, group succession, and membership gaps.

### IV. Resource-Efficient Modern Stack (Render Free Tier & Neon Free Tier)

RealTimeChat MUST use a modern, typed, low-overhead architecture tailored to run dependably on **Render Free Tier** (single backend Web Service: 512 MB RAM, 0.1 shared CPU, spin-down on idle; frontend hosted on **Render Static Site**) and **Neon PostgreSQL Free Tier** (serverless Postgres with scale-to-zero and PgBouncer pooling).

- **Backend stack:** Python 3.13+, managed with `uv`, using **FastAPI**, **Pydantic v2**, **Uvicorn** (single async worker process), **SQLAlchemy 2.0 async (`asyncpg`)**, and **Alembic** for versioned schema migrations. Database pooling MUST be sized conservatively for Neon free tier (`pool_pre_ping=True`, small pool limits, and PgBouncer-compatible prepared-statement configuration).
- **Frontend stack:** **React 19**, **TypeScript (strict mode)**, **Vite**, **Tailwind CSS v4**, **shadcn/ui (Radix primitives)**, **TanStack Query**, and **Zustand**, deployed as static assets on Render Static Site (zero server RAM and zero frontend cold starts).
- **Transport protocol:** State-changing and query operations MUST use typed **REST APIs** documented via OpenAPI (`/api/v1/...`). Real-time delivery MUST use **native WebSockets** carrying a versioned JSON event protocol.
- **In-memory real-time broker seam:** Single-instance deployments MUST run an `asyncio` in-memory WebSocket broker behind an abstract `RealtimeBroker` port/interface, avoiding external Redis cost and RAM overhead on Render Free Tier while preserving a clean swap-in boundary for Redis Pub/Sub if horizontal scaling is ever required. Live online presence and typing indicators MUST remain ephemeral in memory, persisting `last_seen` only on disconnect or throttled intervals to conserve Neon compute hours.

**Rationale:** Keeping the runtime lean and avoiding unnecessary infrastructure preserves responsiveness, minimizes memory footprint and Neon compute consumption, and keeps zero-cost deployment sustainable without sacrificing type safety or future scalability.

### V. Modular Monolith & Clean Architectural Boundaries

The codebase MUST be organized as a single monorepo with explicit domain boundaries and zero speculative overengineering.

- **Repository layout:** The repository MUST contain `backend/`, `frontend/`, and a root `docker-compose.yml` providing local PostgreSQL for development and integration testing.
- **Backend modular monolith:** Backend code MUST be structured into cohesive domain modules—`accounts`, `blocking`, `conversations`, `messaging`, and `realtime`—separating domain rules, application use cases, infrastructure adapters, and HTTP/WebSocket transport layers. Circular dependencies between domain modules MUST NOT be introduced.
- **Justified abstractions only:** Interfaces and ports (such as `RealtimeBroker` and `EmailSender`) MUST be introduced only where a concrete substitution or testability boundary exists. New dependencies, patterns, or external services MUST solve a concrete project requirement.

**Rationale:** A modular monolith captures the clarity and testability of separated domains without the operational overhead, deployment cost, and network complexity of microservices on free-tier hosting.

### VI. Security, Cross-Origin Multi-Device Auth & Real Transactional Email

Security controls MUST protect user accounts, private conversations, and multi-device sessions across the cross-origin deployment topology of `*.onrender.com`.

- **Core security baseline:** Passwords MUST be hashed with **Argon2id**. All untrusted input MUST be validated once at the API or WebSocket boundary. Secrets, API keys, signing keys, and credentials MUST be supplied solely via environment variables and MUST NEVER be committed to Git or written to logs. Authentication and password-recovery endpoints MUST enforce rate limiting and return neutral responses that prevent account enumeration (`US-02`, `US-05`).
- **Cross-origin multi-device authentication:** Because `onrender.com` sits on the Public Suffix List (making separate frontend and backend subdomains cross-site where third-party cookies fail in strict browsers), sessions MUST be persisted as revocable per-device records in PostgreSQL using short-lived in-memory **Access JWTs** paired with **rotating, revocable per-device Refresh tokens**. Signing out on one device or window MUST revoke only that device's session cleanly without exposing cached protected views. WebSocket handshakes MUST authenticate via short-lived, single-use tickets issued by `POST /api/v1/auth/ws-ticket`; long-lived tokens MUST NOT appear in WebSocket query strings.
- **Real transactional email:** Non-test environments MUST deliver real emails through an async **HTTP Email API** (Resend or Brevo via `httpx`, avoiding Render Free Tier outbound SMTP restrictions) behind an `EmailSender` port/interface. In-memory or fake email stubs MUST be restricted exclusively to automated test runs (`pytest`). Real emails MUST deliver single-use, expiring password-recovery links (`US-05`) and **non-blocking** transactional notifications (welcome on registration, password-change confirmation, and new sign-in alert) so immediate access defined in `US-01` and `US-02` is never gated by email delivery latency or failure.

**Rationale:** Argon2id, revocable rotating per-device tokens, and single-use WebSocket tickets eliminate common credential and cross-site session failures on Render while enabling genuine multi-device sign-in and sign-out. HTTP Email APIs ensure reliable real-world email delivery without SMTP blocks.

### VII. Reliability, Multi-Device Consistency & Honest Offline Recovery

Every user-visible state change MUST be durable, consistent across active sessions, and honest when connectivity is impaired.

- **Durable persistence:** Accounts, settings, display names, blocked lists, group memberships, visibility boundaries, cleared DM boundaries, messages, edits, deletions, quoted references, system notices, and receipts MUST persist permanently in PostgreSQL across page reloads, sign-outs, and device switches (`US-39`).
- **Multi-device convergence:** When the same user is signed into multiple open browser tabs, windows, or devices simultaneously, actions performed in one (sending messages, reading unread threads, editing, deleting, clearing a DM, hiding a chat, blocking/unblocking, updating display name, or group changes) MUST reflect promptly across the others (`US-39`).
- **Honest offline UX and recovery:** When connectivity drops temporarily, the UI MUST display a clear, calm offline notice. Any message send attempted while offline MUST appear locally inside the conversation marked `"Not sent"` with an explicit `"Retry"` action—it MUST NEVER be silently discarded or falsely displayed as `"Sent"`. Upon reconnection, the offline notice MUST clear automatically and missed messages, edits, deletions, receipts, and group updates MUST synchronize automatically via cursor/sequence catch-up without requiring a manual reload (`US-40`).

**Rationale:** Trust in a messaging product depends on never losing data silently, never showing conflicting state across two open tabs, and never lying about delivery status while offline.

### VIII. Test-Backed Quality Gates & Spec-Driven Delivery

Implementation MUST proceed strictly through the Spec Kit workflow backed by executable verification evidence.

- **Spec-Driven Development cadence:** Every sprint in `docs/sprint-roadmap.md` (`1 sprint >= 1 spec`, feature specs `001`–`012`) MUST advance through `/speckit-specify` -> `/speckit-clarify` -> `/speckit-plan` -> `/speckit-tasks` -> `/speckit-analyze` -> `/speckit-implement`. Code MUST NOT be implemented ahead of an approved spec, plan, and task breakdown.
- **Mandatory `grill-me` escalation:** Whenever any doubt, error, discrepancy, incoherence, incongruity, or inconsistency arises across documentation, specifications, plans, tasks, or implementation, agents MUST stop and consult the project owner (Valentino Carmona) via the `grill-me` skill (`/grill-me`) instead of making silent assumptions.
- **Mandatory automated verification gates:** Every sprint and pull request MUST pass all checks locally and in **GitHub Actions CI**:
  - **Backend:** `ruff check`, `ruff format --check`, strict static typing (`mypy` or `pyright` in strict mode), and `pytest` covering both unit tests and integration tests against real PostgreSQL.
  - **Frontend:** `ESLint`, `tsc --noEmit`, `Vitest`, and **Playwright E2E** tests verifying end-to-end user journeys, including all 7 functional walkthrough scenarios defined in `docs/project-statement.md`.
- **Evidence before completion:** No task, spec, or sprint may be declared complete without executed, passing test and check output. Existing assertions MUST NOT be weakened or skipped to mask defects.

**Rationale:** Automated gates across real PostgreSQL and Playwright E2E turn product rules into verifiable contracts and prevent regressions as features layer across Sprints 1 through 9.

## Technical Stack & Deployment Constraints

| Layer | Standard | Key Constraints |
| --- | --- | --- |
| **Repository** | Monorepo (`backend/`, `frontend/`, `docker-compose.yml`) | Single source of truth; local Postgres via Docker Compose |
| **Backend runtime** | Python 3.13+, `uv`, FastAPI, Pydantic v2, Uvicorn | Single async worker for Render Free Tier (512 MB RAM, 0.1 CPU) |
| **Data access & migrations** | SQLAlchemy 2.0 async (`asyncpg`), Alembic | Small pool, `pool_pre_ping=True`, Neon PgBouncer-compatible |
| **Database** | Neon PostgreSQL Free Tier (prod), PostgreSQL via Docker (dev/CI) | UTC timestamps everywhere; strict visibility/uniqueness constraints |
| **Real-time transport** | Native WebSocket + versioned JSON event protocol | `RealtimeBroker` port with in-memory `asyncio` adapter (Redis-ready seam) |
| **Frontend runtime** | React 19, TypeScript (strict), Vite, Tailwind CSS v4, shadcn/ui (Radix) | Deployed as static bundle on Render Static Site (zero server RAM) |
| **Frontend state** | TanStack Query + Zustand | Typed OpenAPI client; offline `"Not sent"` queue and WS catch-up |
| **Auth & email** | Argon2id, Access JWT + rotating per-device Refresh token, `POST /api/v1/auth/ws-ticket`, `EmailSender` HTTP API | No cross-site cookie dependency on `*.onrender.com`; Resend or Brevo in prod, stub only in `pytest` |
| **Quality & CI** | `ruff`, `mypy`/`pyright` strict, `pytest`, `ESLint`, `tsc --noEmit`, `Vitest`, Playwright E2E, GitHub Actions | Blocking gates per sprint and pull request |

- **Environment hygiene:** Each service MUST provide an up-to-date `.env.example` containing placeholder names only (zero real credentials).
- **Explicit deferred decision:** Concrete selection between **Resend** and **Brevo** for the production `EmailSender` HTTP API adapter MUST be finalized during `/speckit-plan` for `001-accounts-and-sessions`.
- **Observability:** Structured JSON logs MUST omit passwords, tokens, email recovery links, and private message bodies.

## Development Workflow & Quality Gates

1. **Roadmap alignment:** Execute specs strictly in dependency order per `docs/sprint-roadmap.md` (`001-accounts-and-sessions` through `012-offline-recovery`), respecting explicit cross-sprint integration checkpoints.
2. **Pre-implementation verification:** Before implementing any spec, confirm:
   - Scope complies with Principle I (strict text-only exclusions).
   - UI behaviors match Principle II (WhatsApp anatomy, WCAG 2.2 AA, English literals).
   - Server invariants and privacy boundaries match Principle III (15-min UTC window, visibility boundaries, discreet blocking, symmetric group receipts).
   - Architecture and resource usage match Principles IV–VI (Render/Neon free tiers, modular monolith, auth, real HTTP email).
3. **Pull request and sprint close-out:** All GitHub Actions CI checks MUST be green before merging or closing a sprint. Any newly introduced cross-sprint invariant or architectural decision MUST be recorded in the relevant spec/plan or ADR.
4. **Database migrations:** Schema changes MUST be delivered through versioned, reviewable Alembic migrations tested against clean PostgreSQL instances.
5. **Security and failure-path coverage:** Every feature touching auth, authorization, blocking, 15-minute limits, group roles, or visibility boundaries MUST include negative tests proving unauthorized or out-of-range actions fail server-side.
6. **Contradiction and ambiguity escalation:** Any detected doubt, error, discrepancy, incoherence, incongruity, or inconsistency across artifacts MUST be escalated to the project owner (Valentino Carmona) via the `grill-me` skill (`/grill-me`) before proceeding with design or implementation.

## Governance

- **Supremacy:** This constitution supersedes ad-hoc practices, informal conventions, and conflicting template defaults for RealTimeChat. In particular, it explicitly marks `.agents/skills/shadcn/SKILL.md` (Valentino's portfolio Vanilla HTML/CSS design guide) as non-applicable to this repository.
- **Amendment procedure:** Amendments require a documented proposal specifying the changed principle(s), rationale, affected specs (`001`–`012`) or architectural components, and explicit approval from the project owner (Valentino Carmona). Approved amendments MUST update `.specify/memory/constitution.md`, prepend a Sync Impact Report comment documenting the diff and follow-ups, and increment the version according to semantic versioning.
- **Versioning policy:** Semantic Versioning (`MAJOR.MINOR.PATCH`):
  - **MAJOR:** Backward-incompatible removal or redefinition of a core principle, domain invariant, or governance rule.
  - **MINOR:** Addition of a new principle/section or material expansion of existing mandatory guidance.
  - **PATCH:** Clarifications, wording improvements, typo fixes, or non-semantic refinements.
- **Escalation rule:** Any doubt, error, discrepancy, incoherence, incongruity, or inconsistency discovered at any phase MUST be consulted with the project owner (Valentino Carmona) via the `grill-me` skill (`/grill-me`) before acting.
- **Compliance review:** Every `/speckit-plan` and `/speckit-analyze` execution MUST include an explicit constitution compliance check against Principles I–VIII. Deviations MUST be rejected or resolved via a formal amendment before implementation proceeds.

**Version**: 1.1.0 | **Ratified**: 2026-12-21 | **Last Amended**: 2026-12-21
