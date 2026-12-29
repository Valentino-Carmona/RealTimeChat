# Research & Technical Decisions: Groups Creation and Membership

**Feature**: `008-groups-creation-and-membership`  
**Date**: 2026-12-29  
**Spec**: [spec.md](spec.md)

Every material technical decision for `008-groups-creation-and-membership` is resolved below using verified repository facts, `.specify/memory/constitution.md` (v1.1.0), and prior plans (`001`–`007`), with zero new dependencies and zero external services.

---

## R-01: Unified `conversations` and `conversation_members` Schema Extension (Sprint 7 Readiness)

**Decision**: Extend the existing `conversations` and `conversation_members` tables in Alembic migration `0011_groups_creation_and_membership.py` (`down_revision = "0010_qa_integrity_search"`):
- On `conversations`: relax `type` check to `type IN ('dm', 'group')`, make `dm_user_low_id` and `dm_user_high_id` nullable, add `group_name VARCHAR(100)` and `group_description VARCHAR(500)` with mutually exclusive DM vs. group check constraints, keep `uq_conversations_dm_pair (dm_user_low_id, dm_user_high_id)` intact (PostgreSQL treats `NULL`s as distinct so DM upsert `ON CONFLICT` stays unchanged), and add a partial GIN trigram index `idx_conversations_group_name_lower_trgm` (`WHERE type = 'group'`) reusing `pg_trgm` enabled in `0005`.
- On `conversation_members`: add `role VARCHAR(16) NOT NULL DEFAULT 'member'` (`'admin' | 'member'`), `status VARCHAR(16) NOT NULL DEFAULT 'active'` (`'active' | 'left' | 'removed'`), `left_at TIMESTAMPTZ NULL`, and `joined_after_seq BIGINT NULL` (with check constraints enforcing `left_at IS NULL` when `status = 'active'` and `joined_after_seq >= 0`), plus partial index `idx_conversation_members_active_conv (conversation_id, user_id) WHERE status = 'active'`.

**Rationale**: Reusing `conversations` and `conversation_members` preserves a single unified conversation ID space across DMs and groups, keeps unified sidebar pagination (`GET /api/v1/conversations`), combined search (`GET /api/v1/search`), read cursors (`POST .../read`), and messaging (`.../messages`) cohesive, and directly prepares `status` and `left_at` for Sprint 7 (`009-groups-governance-and-departures`) so active-member scoping (`FR-019`, `US-22` S3) requires zero schema rewrites.

**Alternatives considered**:
- *Separate `groups` and `group_members` tables*: Rejected because unified sidebar sorting, keyset pagination, and `messages.conversation_id` foreign keys would require polymorphic joins or `UNION ALL` queries with higher Neon query overhead.
- *Deferring `status`/`left_at` to Sprint 7*: Rejected because `FR-019` and `INV-9` explicitly require active-member-scoped live delivery and membership state modeling ready for `009`.

---

## R-02: Storing Group System Notices in `messages` with Live Dynamic Display-Name Rendering

**Decision**: Store centered chronological group system notices in the existing `messages` table via additive columns:
- `kind VARCHAR(24) NOT NULL DEFAULT 'user_message'` (`'user_message' | 'system_notice'`)
- `system_notice_type VARCHAR(32) NULL` (`'group_created' | 'group_renamed' | 'member_added'` in `008`; check constraint also allows Sprint 7 types `'member_left' | 'member_removed' | 'member_promoted' | 'member_demoted'`)
- `system_target_user_id UUID NULL REFERENCES users(id) ON DELETE SET NULL`
- `system_new_group_name VARCHAR(100) NULL`
- `sender_id` holds `actor_user_id` for system notices; `body` stores the rendered fallback text at creation time while read queries `JOIN users actor` and `LEFT JOIN users target` to format live display names dynamically (`"<Actor> created the group"`, `"<Actor> renamed the group to <New Name>"`, `"<Actor> added <Target>"`).
- Check constraints enforce that system notices cannot be edited (`edited_at IS NULL`), deleted (`deleted_at IS NULL`), quoted (`quoted_message_id IS NULL`), or sender-isolated (`visible_only_to_user_id IS NULL`).
- Unread count queries (`unread_count`, `first_unread_seq`) and in-conversation search (`search_messages`) filter strictly on `m.kind = 'user_message'`.

**Rationale**: Sharing `messages` gives system notices the exact same monotonic `seq` identity and `(conversation_id, created_at DESC, seq DESC)` index as user messages, eliminating `UNION ALL` keyset pagination complexity, guaranteeing exact chronological interleaving, allowing unified sidebar latest-activity previews in one lateral scan, and ensuring live `US-04` display-name updates propagate immediately to system notices (`INV-9`). Filtering `m.kind = 'user_message'` enforces Clarification Q1 (`unread_count` and `"Unread messages"` divider count user-sent text messages only) and `INV-8` (never searched, edited, deleted, or quoted).

**Alternatives considered**:
- *Separate `group_system_notices` table merged at query time*: Rejected because keyset pagination across two tables requires `UNION ALL` + re-sorting and complicates `seq`-based post-join boundaries.
- *Static frozen notice text in `body` only*: Rejected because `INV-9` requires live `US-04` display-name updates to reflect consistently in system notices as well as member lists and sender labels.

---

## R-03: Exact Microsecond-Safe Post-Join Visibility Boundary (`joined_after_seq`)

**Decision**: Enforce the WhatsApp-style post-join visibility boundary (`INV-5`, `FR-014`) using both `cm.joined_at` and `cm.joined_after_seq` on `conversation_members`:
- At group creation (`POST /api/v1/conversations/groups`), initial members have `joined_after_seq = NULL` (seeing the `group_created` notice and all subsequent activity).
- On member addition (`POST /api/v1/conversations/{id}/members`), inside the `SELECT ... FOR UPDATE` lock on `conversations`, read `current_max_seq = COALESCE(MAX(seq), 0)` from `messages` BEFORE inserting any `member_added` system notices, set `effective_now = GREATEST(now_utc, COALESCE(last_message_at, created_at))`, insert each added member with `joined_at = effective_now` and `joined_after_seq = current_max_seq`, and then insert one `member_added` notice per added member (each receiving `seq > current_max_seq` and `created_at = effective_now`).
- Extend `ParticipantVisibility` with `joined_at: datetime | None` and `joined_after_seq: int | None`, and enforce inside `apply_message_visibility_cutoff`, `list_messages_page`, quoted-message visibility projection (`is_visible_to_viewer`), `search_messages`, `get_conversation_for_member`, and `list_conversations`:
  - `cm.joined_after_seq IS NULL OR (m.seq > cm.joined_after_seq AND m.created_at >= cm.joined_at)`

**Rationale**: Timestamp-only filtering (`m.created_at >= cm.joined_at`) can leak a pre-join message sent in the exact same clock microsecond as `add_members`. Pairing `joined_at` with `joined_after_seq` serialized under the `conversations` row lock guarantees 0% pre-join leakage across initial feed, pagination, in-conversation search (`US-34`), and quoted-reply previews (`007` `INV-7`), while guaranteeing newly added members see their own `"<Admin> added <Target>"` notice and all post-join messages.

**Alternatives considered**:
- *Timestamp-only `m.created_at >= cm.joined_at`*: Rejected due to same-microsecond tie leakage and clock-skew sensitivity.
- *Reusing `cleared_at`/`cleared_before_seq` for join cutoff*: Rejected because `cleared_at` represents a voluntary DM clear with distinct semantics and Sprint 7 (`009`) re-join logic needs `joined_at`/`joined_after_seq` separate from DM clear state.

---

## R-04: Group Name and Description Validation Parity (`INV-2`)

**Decision**: Add dedicated domain validators in `backend/app/modules/conversations/domain/validators.py` and mirror them in `frontend/src/features/conversations/group-validation.ts`:
- `validate_group_name(raw: str)`: trim outer whitespace (`raw.strip()`), enforce `1 <= len(trimmed) <= 100` Unicode code points (`Array.from(trimmed).length` on frontend; no HTML `maxLength`), preserve consecutive internal spaces verbatim, and reject line breaks (`\r`, `\n`, `\v`, `\f`, `\u0085`, `\u2028`, `\u2029`), Unicode categories `Cc`/`Zl`/`Zp`, disallowed invisible characters (exact set from `accounts/domain/validators.py`), and joiner-only strings.
- `validate_group_description(raw: str | None)`: when `None` or `raw.strip() == ""`, normalize to `None` (cleared/unset); otherwise trim outer whitespace, enforce `len(trimmed) <= 500` Unicode code points, preserve internal newlines (`\n`, normalizing `\r\n`/`\r` to `\n`) and internal spaces, and reject non-printing control characters (`Cc` except `\n`/`\t`, `Zl`/`Zp`, and disallowed invisible characters).

**Rationale**: Directly implements Clarification Q4, `INV-2`, `FR-003`, `FR-008`, and `FR-009` with 100% parity with `001`'s `display_name` validation and `003`'s Unicode code-point counting.

**Alternatives considered**:
- *Collapsing internal spaces in group names*: Rejected by Clarification Q4 (consecutive internal spaces must be preserved verbatim like `display_name`).
- *Using HTML `maxLength`*: Rejected because UTF-16 code units miscount surrogate-pair emojis relative to Python Unicode code points.

---

## R-05: Concurrency-Safe 100-Member Cap & Atomic Discreet Blocking (`INV-3`, `INV-6`)

**Decision**:
- Extend `BlockingQueryPort` (`backend/app/modules/blocking/domain/ports.py`) and `BlockingRepository` with a single batch method: `has_any_blocker_among(*, blocked_id: UUID, candidate_blocker_ids: set[UUID]) -> bool`, querying `user_blocks` via existing `idx_user_blocks_blocked_user_id`.
- On `POST /api/v1/conversations/groups` (`create_group`): deduplicate `member_ids`, exclude `creator_id` (rejecting self-selection), validate `1 <= len(target_ids) <= 99` (`2..100` total), verify all `target_ids` exist in `users`, and call `has_any_blocker_among(blocked_id=creator_id, candidate_blocker_ids=target_ids)`. If `True`, reject atomically with `403 group_member_not_allowed` and neutral message `"Some selected users cannot be added to this group."` (zero groups created, zero disclosure of which user blocked the actor).
- On `POST /api/v1/conversations/{id}/members` (`add_group_members`): lock the `conversations` row (`SELECT ... FOR UPDATE`), verify caller is an active `admin` (`404 conversation_unavailable` for non-members/DMs, `403 group_admin_required` for active `Regular Member`), deduplicate `user_ids`, verify all exist, check none are already active members (`409 group_member_already_exists`), check `active_count + len(target_ids) <= 100` (`409 group_member_limit_reached` with `"This group has reached its 100-member limit."`), and call `has_any_blocker_among(blocked_id=actor_id, candidate_blocker_ids=target_ids)` (`403 group_member_not_allowed`). All checks execute inside the transaction before any insert.

**Rationale**: Locking the `conversations` row serializes concurrent `add_members` calls by multiple Admins so the 100-member cap and active-member uniqueness can never race (`INV-3`). A single batch query against `idx_user_blocks_blocked_user_id` enforces atomic discreet blocking (`INV-6`, `FR-015`) in O(log n + k) while keeping the backend DAG strictly acyclic (`messaging -> conversations -> blocking -> realtime -> accounts`).

**Alternatives considered**:
- *Partial success (adding unblocked users while skipping blocked users)*: Rejected by `INV-6` and `A-002` (atomic rejection required with zero partial state).
- *Revealing which specific user blocked the actor*: Rejected by `INV-6` and Constitution Principle III (`explicit_block_disclosure == 0`).

---

## R-06: Group Member List Deterministic Ordering & Sidebar Preview Rules (`A-003`)

**Decision**:
- **Member list ordering** (`GET /api/v1/conversations/{id}/group` and live UI updates): Sort active members deterministically with `Admin` members first (`role = 'admin'`), then `Regular Member` (`role = 'member'`), and within each role alphabetically by `lower(u.display_name) ASC, u.username_normalized ASC, u.id ASC`.
- **Unified sidebar preview for groups**:
  - Latest visible item is a `system_notice` -> render the live notice text directly (no `"You: "` or `"<Sender>: "` prefix).
  - Latest visible item is a deleted `user_message` -> render `"This message was deleted"` directly (no prefix, consistent with `007`).
  - Latest visible item is the viewer's own non-deleted `user_message` -> render `"You: <preview>"`.
  - Latest visible item is another member's non-deleted `user_message` -> render `"<Sender Display Name>: <preview>"` using `last_message_sender_display_name`.
  - Description-only updates (`PATCH .../group` with unchanged trimmed name) do NOT update `conversations.last_message_at`, do NOT emit a system notice, and leave sidebar position and preview unchanged (Clarification Q5).

**Rationale**: Admins-first alphabetical sorting is intuitive, immediately highlights who manages the group (`US-22`), and is 100% deterministic across reloads (`A-003`). The sidebar preview format follows pure WhatsApp conventions and `004`/`007` continuity.

**Alternatives considered**:
- *Join-order sorting*: Rejected because finding a specific member or identifying Admins in a 50–100 member group is harder than Admins-first alphabetical ordering.

---

## R-07: Real-Time `v: 1` Group Events & Active-Member Scoping (`INV-9`, `FR-018`, `FR-019`)

**Decision**: Extend `backend/app/modules/realtime/domain/events.py` and `frontend/src/features/realtime/` with three cohesive active-member-scoped `v: 1` events (building cleanly on `004`'s existing `group_updated` seam):
1. `group_created`: sent to every initial active member upon `POST /api/v1/conversations/groups`; carries per-viewer `conversation` snapshot (`ConversationSnapshotPayload`) and initial `system_notice` (`MessageItemPayload`).
2. `group_updated`: sent to every current active member upon `PATCH /api/v1/conversations/{id}/group`; carries `conversation_id`, `action` (`"renamed" | "description_updated"` — preserving Sprint 7 actions on the literal union), `group_name`, `group_description`, `read_only_for_viewer`, optional `system_notice` (`null` on description-only update), and `effective_activity_at` (unchanged on description-only update).
3. `group_members_added`: sent to every current active member upon `POST /api/v1/conversations/{id}/members`; carries per-viewer `conversation` snapshot (so newly added members immediately insert the group into their sidebar without a separate fetch), `active_member_count`, `added_members: GroupMemberPayload[]`, `system_notices: MessageItemPayload[]` (one per added member), and `effective_activity_at`.

All three events query recipients strictly with `WHERE cm.conversation_id = :id AND cm.status = 'active'` (`FR-019`).

**Rationale**: Explicitly matches `spec.md` §`Key Entities` (`group_created`, `group_updated`, `group_members_added`), keeps Sprint 7 departure exclusion automatic (`status = 'active'`), avoids N extra client fetches when a group is created or a user is added, and preserves 100% compatibility with `004`–`007` event parsing.

**Alternatives considered**:
- *Forcing clients to refetch `GET /conversations` on every group event*: Rejected because direct cache reconciliation gives instant UI updates across sidebars, feeds, and open details panels while conserving Neon Free Tier compute.

---

## R-08: Rate Limiting Rules for Group Mutations (`A-004`, `INV-10`, `FR-024`)

**Decision**: Add three user-keyed rules to `backend/app/core/rate_limit.py` using the existing `InMemoryRateLimiter`:
- `GROUP_CREATE_USER_RULE = RateLimitRule(max_attempts=10, window_seconds=60)` (key: `group_create:user:{user_id}`)
- `GROUP_UPDATE_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)` (key: `group_update:user:{user_id}`)
- `GROUP_MEMBERS_ADD_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)` (key: `group_members_add:user:{user_id}`)

All return the standard `429 rate_limited` envelope with `Retry-After` header and neutral message.

**Rationale**: Consistent with `003`–`007` user-keyed rate limits, conservative enough to prevent group spam on Render/Neon Free Tier, and generous enough for normal usage and automated E2E tests.

**Alternatives considered**:
- *IP-keyed limits*: Rejected because all group endpoints require an authenticated session and user-keyed limits match `003`–`007` conventions.

---

## R-09: Zero-Dependency WCAG 2.2 AA Group UI Surfaces & `Escape` Isolation (`INV-10`, `FR-017`, `FR-025`)

**Decision**: Build cohesive zero-dependency components in `frontend/src/features/conversations/components/` (reusing existing React 19, `Button`, `Alert`, `lucide-react`, and existing portal/focus-trap patterns from `ClearConversationDialog`/`BlockUserDialog`):
1. **Create Group entry point**: Accessible `"New group"` button (`min-h-11`, `Users` icon + `"New group"` label) in the `ShellSidebar` header action bar alongside `"Account settings"` and `"Sign out"` (zero duplicate controls in empty states).
2. **`CreateGroupModal`**: Portal `role="dialog"` (`aria-modal="true"`) with focus trap, focus restoration to `"New group"`, `Escape` closes modal only, group name input + live code-point counter (`1..100`), optional description textarea + live code-point counter (`0..500`), debounced directory search (`GET /api/v1/users/search`) selecting 1..99 distinct registered users as removable chips with participant count indicator (`"X / 100 members"` including creator), and honest English inline errors.
3. **Interactive Group Header Trigger**: In `ConversationPanel`, for `type === "group"`, the group name inside `<h1>` is a keyboard-accessible button (`aria-haspopup="dialog"`, `aria-expanded`, `aria-label="Open group details for <Name>"`, `min-h-11`) with NO separate extra info icon button (Clarification Q3, `FR-017`). Subtitle displays `"X members"` (live active member count).
4. **`GroupDetailsDrawer`**: Slide-over sheet (`role="dialog"`, `aria-modal="true"`) anchored to the right side of the conversation panel on desktop (`w-full max-w-sm border-l`), adapting to a full-width sheet on mobile (`w-full`), closing via `44x44px` Close button or `Escape` without deselecting the active conversation (`isOverlayOpen` in `AppShell`). Displays group name, description (or calm neutral note `"No description set."`), `"X / 100 members"`, active member list (live `display_name`, `@username`, `"Admin"` / `"Regular Member"` badge), and Admin-only `"Edit group"` and `"Add members"` controls.
5. **`EditGroupForm` & `AddGroupMembersModal` (or inline drawer views)**: Admin-only views inside/over the drawer with validation, live counters, duplicate/existing-member exclusion (`existingMemberIds` filtered out of directory picker results + disabled if shown), 100-member cap handling, and discreet neutral error display.

**Rationale**: Zero new npm packages keeps bundle size minimal on Render Static Site, preserves exact WCAG 2.2 AA compliance (`>= 44x44px`, `>= 4.5:1`, `0` horizontal overflow at `320px`, focus trap/restore, `Escape` isolation), and fulfills Clarification Q3 verbatim.

**Alternatives considered**:
- *Installing `@radix-ui/react-dialog`*: Rejected per zero-new-dependency policy and consistency with `005`–`007` portal dialogs.
- *Dedicated `/conversations/:id/details` route*: Rejected by Clarification Q3 (slide-over drawer anchored to conversation panel without changing route or deselecting conversation).
