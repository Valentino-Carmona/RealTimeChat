# Research & Technical Decisions: Groups Governance and Departures

**Feature**: `009-groups-governance-and-departures`  
**Date**: 2026-12-29  
**Spec**: [spec.md](spec.md)

Every material technical decision for Sprint 7 (`US-18`, `US-19`, `US-20`, `US-21`) is resolved below against the verified repository implementation (`001`–`008`), `.specify/memory/constitution.md` (v1.1.0), and `spec.md` §`Clarifications` (Session 2026-12-29), with zero new dependencies and zero external services.

---

### R-01: Multi-Interval Membership Visibility Storage (`group_membership_intervals`)
*Traces to: `FR-016`, `FR-017`, `FR-018`, `FR-019`, `INV-6`, `INV-7`, `SC-003`, `SC-004`, Edge Cases (Multiple departure/re-addition cycles and cumulative absence gaps)*

- **Decision**: Introduce a normalized `group_membership_intervals` table in Alembic migration `0012_groups_governance_and_departures.py` (`id`, `conversation_id`, `user_id`, `start_seq`, `start_at`, `end_seq`, `end_at`, `is_discarded`) with composite FK `(conversation_id, user_id) -> conversation_members(conversation_id, user_id) ON DELETE CASCADE`, a partial unique index `uq_group_membership_intervals_one_open` guaranteeing at most one open active interval per `(conversation_id, user_id)`, and an index `idx_group_membership_intervals_conv_user_visible` on `(conversation_id, user_id, start_seq) WHERE is_discarded = FALSE`. Backfill one open interval per existing active group row in `conversation_members`. Evaluate group message visibility across feed pagination, in-conversation search, quoted previews, sidebar latest preview, unread counts, and `POST .../read` clamping via `EXISTS (SELECT 1 FROM group_membership_intervals ...)`.
- **Rationale**: A single `joined_after_seq` / `left_at` pair on `conversation_members` cannot represent multiple leave/re-join cycles with cumulative absence gaps (`INV-7`). Storing each active segment as an explicit `(start_seq, start_at, end_seq, end_at, is_discarded)` row makes union-of-intervals filtering exact in SQL and Python (`is_message_row_visible_to_viewer`), makes sidebar-removal history erasure a single atomic `UPDATE ... SET is_discarded = TRUE`, and guarantees `m.seq <= end_seq` includes the user's own `member_left` / `member_removed` system notice while strictly excluding any same-timestamp automatic `member_promoted` notice (`promoted_seq > end_seq`).
- **Alternatives considered**:
  - *Single `joined_after_seq` + `left_at` on `conversation_members`*: Rejected because a second leave/re-join cycle would either overwrite the first gap (leaking gap messages) or drop the first kept interval (violating `US-21` S2).
  - *PostgreSQL `int8multirange` column on `conversation_members`*: Rejected because `start_at` UTC timestamps are also needed for microsecond-safe `created_at >= start_at` checks, and `asyncpg`/SQLAlchemy multirange type adapters add unnecessary complexity compared to a simple relational table.

---

### R-02: Frozen Departed Group Metadata, Preserved Unread Count & Read-Only Re-Join Semantics
*Traces to: `FR-016`, `FR-017`, `FR-018`, `FR-019`, `INV-6`, `INV-7`, `SC-003`, Clarifications (Session 2026-12-29: frozen group name, preserved `unread_count`)*

- **Decision**: Extend `conversation_members` in migration `0012` with three nullable columns: `departed_group_name_snapshot VARCHAR(100)`, `departed_last_activity_at TIMESTAMPTZ`, and `sidebar_removed_at TIMESTAMPTZ`. On departure/removal (`status` -> `'left'` or `'removed'`), persist `departed_group_name_snapshot = conversations.group_name` and `departed_last_activity_at = effective_now`, leave `last_read_seq` and `last_read_at` untouched, and close the open `group_membership_intervals` row with `end_seq = departure_notice_seq`. Allow `GET /api/v1/conversations/{id}`, `GET .../messages`, `GET .../messages/search`, and `POST .../read` for non-removed departed members (`sidebar_removed_at IS NULL`), projecting `title = departed_group_name_snapshot`, `effective_activity_at = departed_last_activity_at`, `active_member_count = NULL`, `viewer_role = NULL`, `can_modify_messages = FALSE`, and `membership_status = cm.status`. On re-addition (`POST .../members`), clear the three departed columns, set `status = 'active'`, `role = 'member'`, `is_hidden = FALSE`, and **preserve** `last_read_seq`/`last_read_at` when `sidebar_removed_at IS NULL` (resetting them to `NULL` only when `sidebar_removed_at IS NOT NULL`).
- **Rationale**: Persisting the pre-departure name and activity timestamp directly on `conversation_members` guarantees that post-departure renames and messages never leak to departed members across reloads, sidebar sorting, or combined sidebar search (`GET /api/v1/search`), while keeping `conversations.group_name` and `conversations.last_message_at` authoritative for active members. Preserving `last_read_seq` when keeping the departed group in the sidebar prevents already-read pre-departure messages from regressing to unread upon re-addition while still allowing unread pre-departure messages to clear when viewed.
- **Alternatives considered**:
  - *Deriving frozen name by scanning `messages` for the last `group_renamed` notice `<= end_seq`*: Rejected because it adds a correlated subquery to every sidebar and search row and fails cleanly when a group was never renamed after creation (`group_created` does not store the initial name).
  - *Zeroing `unread_count` automatically on departure*: Rejected because `spec.md` §`Clarifications` explicitly requires preserving pre-departure `unread_count` until viewed or removed from sidebar.

---

### R-03: Deterministic Longest-Standing Automatic Admin Succession & Concurrency Serialization
*Traces to: `FR-004`, `FR-005`, `FR-008`, `FR-009`, `FR-012`, `FR-013`, `FR-014`, `FR-015`, `INV-3`, `INV-4`, `INV-5`, `SC-002`*

- **Decision**: Add `joined_order_seq BIGINT NOT NULL` backed by a PostgreSQL sequence `conversation_members_joined_order_seq` to `conversation_members` (populated on insert and explicitly advanced via `nextval('conversation_members_joined_order_seq')` whenever a former member is re-added). Serialize every group governance mutation (`remove_group_member`, `update_group_member_role`, `leave_group`, `add_group_members`, `update_group`) by acquiring `SELECT ... FROM conversations WHERE id = :id AND type = 'group' FOR UPDATE` as the first lock in the transaction. When the last active `Admin` leaves voluntarily and `>= 1` active member remains, select the sole successor via `ORDER BY cm.joined_at ASC, cm.joined_order_seq ASC, cm.user_id ASC LIMIT 1`, promote them to `'admin'`, and insert the automatic `member_promoted` notice in the same transaction immediately after `member_left`.
- **Rationale**: Acquiring the single `conversations` row lock first prevents deadlocks with `send_message` and serializes concurrent Admin-vs-Admin removals, demotions, and voluntary departures so `|ActiveMembers(G)| >= 1 => |ActiveAdmins(G)| >= 1` (`INV-3`) holds unconditionally and stale concurrent mutations fail cleanly with `409 group_member_not_active` and zero duplicate notices. Advancing `joined_order_seq` on re-addition guarantees that seniority reflects strictly the **current active membership** (`INV-4`) with deterministic tie-breaking when multiple users were added in the same batch/microsecond.
- **Alternatives considered**:
  - *Row-locking only `conversation_members` rows*: Rejected because two concurrent Admins removing or demoting each other could lock rows in opposite orders (deadlock) or miss a concurrent `add_group_members` / `leave_group` mutation.
  - *Using only `(joined_at, user_id)` without `joined_order_seq`*: Rejected because `INV-4` specifies breaking exact timestamp ties by earliest membership creation order before falling back to user identifier order.

---

### R-04: Governance System Notice Formatting & Live `US-04` Display-Name Resolution
*Traces to: `FR-004`, `FR-007`, `FR-008`, `FR-011`, `FR-012`, `FR-020`, `INV-8`, `A-004`*

- **Decision**: Reuse `008`'s unified `messages` timeline (`kind = 'system_notice'`) and extend `format_system_notice_text` (joined live to `users actor` and `LEFT JOIN users target ON target.id = m.system_target_user_id`) for the four Sprint 7 notice types already permitted by `ck_messages_kind_fields`:
  - `member_removed` (`sender_id = actor_admin`, `system_target_user_id = removed_user`): `"{actor} removed {target}"`
  - `member_left` (`sender_id = leaving_user`, `system_target_user_id = NULL`): `"{actor} left"`
  - `member_promoted`:
    - Manual (`sender_id = actor_admin`, `system_target_user_id = target_user`): `"{actor} promoted {target} to Admin"`
    - Automatic succession (`sender_id = successor_user`, `system_target_user_id = NULL`): `"{actor} became Admin"`
  - `member_demoted`:
    - Demoting another Admin (`sender_id = actor_admin`, `system_target_user_id = target_user`): `"{actor} removed {target} as Admin"`
    - Self-demotion (`sender_id = actor_admin`, `system_target_user_id = actor_admin`): `"{actor} stepped down as Admin"`
  Update `ck_messages_system_notice_target` in migration `0012` to require `system_target_user_id IS NOT NULL` for `member_added`, `member_removed`, and `member_demoted`, while keeping it nullable for `member_promoted` (distinguishing manual vs. automatic promotion without adding a new column).
- **Rationale**: Keeps `008`'s single-timeline `seq` ordering, live `US-04` display-name projection, zero-unread semantics (`m.kind = 'user_message'` filter in unread SQL), search exclusion, and edit/delete/quote rejection 100% intact with zero schema bloat.
- **Alternatives considered**:
  - *Adding a boolean `is_automatic` column on `messages`*: Rejected because `system_target_user_id IS NULL` on `member_promoted` unambiguously distinguishes automatic succession from manual promotion with zero extra storage.

---

### R-05: REST Endpoint Surface & Status/Error Code Semantics
*Traces to: `FR-001`–`FR-019`, `FR-022`, `INV-1`–`INV-7`, `SC-001`–`SC-004`*

- **Decision**: Add four focused authenticated endpoints under `/api/v1/conversations` following the existing `005`/`008` conventions:
  1. `DELETE /api/v1/conversations/{conversation_id}/members/{member_user_id}` (`US-18`, Admin-only remove other member)
  2. `PATCH /api/v1/conversations/{conversation_id}/members/{member_user_id}/role` (`US-19`, Admin-only promote/demote, including self-demotion when `>= 2` active Admins exist)
  3. `POST /api/v1/conversations/{conversation_id}/leave` (`US-20`, any active member leaves voluntarily with automatic Admin succession when applicable)
  4. `POST /api/v1/conversations/{conversation_id}/remove-from-sidebar` (`US-21`, departed-only sidebar removal that permanently discards prior visibility intervals)
  Preserve uniform `404 conversation_unavailable` for non-members, DMs (on group-only routes), and already-sidebar-removed departed groups (`existence_leakage == 0`). Introduce focused domain errors: `400 group_self_remove_not_allowed`, `409 group_member_not_active`, `409 group_last_admin_cannot_demote`, and `409 group_must_leave_before_removing`. Keep `GET /api/v1/conversations/{id}/group` strictly for active members (`404 conversation_unavailable` for departed members, matching `FR-016` disabled Group Details drawer).
- **Rationale**: Matches existing REST resource hierarchy (`/members`, `/hide`, `/clear`), keeps every mutation explicit and auditable, and separates `403 group_admin_required` (unauthorized active Regular Member), `409` (state conflicts such as sole-Admin self-demotion or concurrent target departure), and `404 conversation_unavailable` (zero existence leakage for outsiders).
- **Alternatives considered**:
  - *Reusing `POST /api/v1/conversations/{id}/hide` for departed group sidebar removal*: Rejected because DM Hide is non-destructive and reversible without discarding history (`005` `INV-3`), whereas departed group sidebar removal permanently discards pre-departure visibility intervals (`009` `INV-7`) and requires a dedicated confirmation and endpoint semantics.

---

### R-06: Real-Time `v: 1` WebSocket Event Protocol & Departed Cutoff
*Traces to: `FR-004`, `FR-007`, `FR-008`, `FR-011`, `FR-012`, `FR-016`, `FR-017`, `FR-018`, `FR-019`, `FR-021`, `INV-6`, `INV-9`, `SC-003`, `SC-005`*

- **Decision**: Reuse and extend `008`'s `group_updated` `v: 1` event (which already declares `action` literals `"member_removed"`, `"member_left"`, `"role_promoted"`, `"role_demoted"`) with optional additive payload fields (`active_member_count`, `viewer_role`, `membership_status`, `target_user_id`, `new_role`), add one user-scoped `v: 1` event `group_sidebar_removed` (`{ conversation_id }`, mirroring `dm_hidden`), and extend `group_members_added` for re-added former members:
  - **On removal (`member_removed`)**: Broadcast `group_updated(action="member_removed", read_only_for_viewer=false, ...)` to remaining active members, and one final `group_updated(action="member_removed", read_only_for_viewer=true, membership_status="removed", active_member_count=null, viewer_role=null, system_notice=removal_notice)` to the removed user. Zero subsequent events are ever sent to that user unless re-added.
  - **On voluntary leave (`member_left`)**: Broadcast `group_updated(action="member_left", read_only_for_viewer=false, ...)` to remaining active members, followed by `group_updated(action="role_promoted", ...)` **only** to remaining active members if automatic Admin succession occurred. Broadcast only `group_updated(action="member_left", read_only_for_viewer=true, membership_status="left", active_member_count=null, viewer_role=null, system_notice=left_notice)` to the leaving user (strictly excluding the automatic promotion notice).
  - **On role change (`role_promoted` / `role_demoted`)**: Broadcast `group_updated` strictly to active members with each viewer's current `viewer_role`.
  - **On departed sidebar removal**: Broadcast `group_sidebar_removed` strictly to `current_user_id` via `publish_to_user` so all open tabs remove the sidebar row and close the active view cleanly without a spurious unavailable notice.
  - **On re-addition (`group_members_added`)**: Broadcast to all active members (including the re-added user whose snapshot now has `membership_status="active"`, `can_modify_messages=true`, `viewer_role="member"`), triggering `["messages", conversationId]` invalidation for the re-added user so their feed reflects their exact non-discarded intervals + new re-join notices.
- **Rationale**: Reuses the existing `InMemoryRealtimeBroker` and `group_updated` envelope with minimal additive changes, strictly enforces `post_departure_live_updates == 0`, and achieves immediate multi-tab/multi-device convergence without page reloads.
- **Alternatives considered**:
  - *Introducing 4 brand-new top-level WS event types (`group_member_removed`, `group_member_left`, `group_member_promoted`, `group_member_demoted`)*: Rejected because `004` and `008` already established `group_updated` with those exact `action` values in `events.py` and `frontend/src/features/realtime/types.ts`.

---

### R-07: User-Keyed Rate Limiting Rules (`A-003`)
*Traces to: `FR-022`, `INV-9`, `A-003`*

- **Decision**: Add four user-keyed rules to `backend/app/core/rate_limit.py` using the existing `InMemoryRateLimiter` (`429 rate_limited` + `Retry-After` header):
  - `GROUP_MEMBER_REMOVE_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)` (`key = f"group_member_remove:user:{user_id}"`)
  - `GROUP_MEMBER_ROLE_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)` (`key = f"group_member_role:user:{user_id}"`)
  - `GROUP_LEAVE_USER_RULE = RateLimitRule(max_attempts=15, window_seconds=60)` (`key = f"group_leave:user:{user_id}"`)
  - `GROUP_SIDEBAR_REMOVE_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)` (`key = f"group_sidebar_remove:user:{user_id}"`)
- **Rationale**: Matches `005`–`008` user-keyed rate-limit cadence (`20/60s` for standard mutations, `15/60s` for departures), fits comfortably inside `InMemoryRateLimiter`'s bounded LRU cache on Render Free Tier, and satisfies `FR-022` observable rate limiting with zero Redis overhead.
- **Alternatives considered**:
  - *Sharing one combined rate-limit bucket for all group governance actions*: Rejected because an Admin legitimately removing or promoting several members should not accidentally throttle their own subsequent `leave` or `remove-from-sidebar` action.

---

### R-08: Zero-Dependency WCAG 2.2 AA Governance & Departed UI Surfaces
*Traces to: `FR-002`, `FR-003`, `FR-006`, `FR-009`, `FR-010`, `FR-016`, `FR-017`, `FR-023`, `INV-9`, `SC-006`, Clarifications (Session 2026-12-29)*

- **Decision**: Extend the existing zero-dependency frontend components (`GroupDetailsDrawer.tsx`, `ConversationPanel.tsx`, `ShellSidebar.tsx`, `AppShell.tsx`) with four small, focused components in `features/conversations/components/`:
  1. `GroupMemberActionMenu.tsx`: Accessible member-row action menu (only rendered for active `Admin`s) exposing `"Make Admin"` (on active Regular Members), `"Remove as Admin"` (on other active Admins), `"Step down as Admin"` (on the Admin's own row — executing directly when `>= 2` active Admins exist and displaying the clear sole-Admin explanation when `activeAdminCount === 1`), and `"Remove from group"` (on other active members, triggering confirmation). Promote/demote execute directly without a confirmation modal per `spec.md` §`Clarifications`.
  2. `GroupConfirmDialog.tsx`: Reusable zero-dependency portal `role="alertdialog"` (matching `ClearConversationDialog` / `DeleteMessageDialog` focus trap, focus restoration, `Escape`/backdrop dismissal, `>= 44x44px` buttons) handling the three mandatory confirmation prompts: **Remove member**, **Leave group**, and **Remove group from sidebar** (explicitly stating that past history will be discarded if re-added later).
  3. `DepartedGroupComposerNotice.tsx`: Replaces `MessageComposer` when `conversation.type === "group"` and `conversation.membershipStatus` is `"left"` or `"removed"` (mirroring `BlockedComposerNotice`), displaying `"You are no longer a member of this group."` and a primary `"Remove from sidebar"` button (`>= 44x44px`).
  4. **Exact placement per Clarifications**:
     - `"Leave group"` button placed exclusively in the footer of `GroupDetailsDrawer` (available to all active members).
     - `"Remove from sidebar"` placed in both `DepartedGroupComposerNotice` and the departed group's sidebar row `ConversationActionMenu` (never shown for active groups).
     - While departed, `ConversationPanel` renders the frozen group name as static non-interactive `<h1>` text without a member-count subtitle, disables opening `GroupDetailsDrawer` (auto-closing it immediately if open when departure/removal occurs), and hides message action menus (`Reply`/`Edit`/`Delete`).
- **Rationale**: Zero new npm packages, 100% consistent with `005`–`008` dialog/banner patterns, satisfies every placement and confirmation rule in `spec.md` §`Clarifications`, and guarantees WCAG 2.2 AA (`44x44px`, `4.5:1`, focus trap/restore, `Escape` isolation, `0` horizontal overflow at `320px`).
- **Alternatives considered**:
  - *Adding inline icon buttons for Promote, Demote, and Remove directly on each member row*: Rejected because 2–3 `44x44px` buttons per member row would overflow `320px` mobile viewports; a single `44x44px` member action menu trigger keeps rows clean and overflow-free down to `320px`.
