# UI Routes & Component Contract: Groups Creation and Membership

**Feature**: `008-groups-creation-and-membership`  
**Date**: 2026-12-29  
**Spec**: [spec.md](spec.md) · **Research**: [research.md](research.md)

All UI copy is 100% English preserving exact upstream literals (`"Groups"`, `"Admin"`, `"Regular Member"`, `"Edited"`, `"This message was deleted"`). All surfaces satisfy WCAG 2.2 AA (`>= 4.5:1` contrast, `>= 44x44px` primary touch targets, visible focus indicators, focus trapping & restoration in modals/drawers, `Escape` overlay isolation, and `0` horizontal overflow down to `320px`).

---

## 1. Routes (Zero New Top-Level Routes)

Groups reuse the exact existing conversation routes from `002`–`007`:
- `/` — Desktop split view (unselected empty state on right) or mobile conversation list.
- `/conversations/:conversationId` — Opens either a DM or an active group conversation.
- Group creation (`CreateGroupModal`) and Group details (`GroupDetailsDrawer`) open as accessible overlays without changing the active route or deselecting the active conversation (`FR-017`, Clarification Q3).

---

## 2. Create Group Entry Point & `CreateGroupModal` (`US-15`, `FR-002`–`FR-005`)

- **Entry point**: `"New group"` button (`min-h-11`, `Users` icon + `"New group"`) placed in `ShellSidebar`'s header action bar alongside `"Account settings"` and `"Sign out"`. Zero duplicate `"New group"` buttons inside empty states.
- **Modal (`CreateGroupModal`)**:
  - Portal `role="dialog"`, `aria-modal="true"`, `aria-labelledby="create-group-title"` (`"New group"`).
  - Focus trap inside dialog; `Escape`, backdrop click, or `44x44px` Close/`Cancel` button closes cleanly and restores focus to the `"New group"` trigger button.
  - **Group name input**: required, single-line `<input type="text">`, label `"Group name"`, live Unicode code-point counter (`Array.from(trimmed).length / 100`), inline error feedback for empty/whitespace-only, line breaks/control chars, or `> 100` chars.
  - **Group description textarea**: optional, multi-line `<textarea>`, label `"Description (optional)"`, live Unicode code-point counter (`Array.from(trimmed).length / 500`), inline error feedback for disallowed control chars or `> 500` chars.
  - **Participant selector**: debounced search (`GET /api/v1/users/search`, self automatically excluded by backend) listing registered users (`display_name` + `@username`). Already-selected users show a selected state / cannot be duplicated. Selected participants appear as removable chips (`min-h-11` remove button) alongside a live participant count (`"{selected.length + 1} / 100 members"` including creator).
  - **Client + Server validation**: Submitting with `0` selected users or `> 99` selected users displays `"A group requires between 2 and 100 participants."` without creating a group. Server `403 group_member_not_allowed` displays the discreet neutral message (`"Some selected users cannot be added to this group."`) in a `role="alert"` banner while preserving form inputs.
  - **On `201 Created`**: Closes modal, upserts group into sidebar cache, navigates to `/conversations/${group.id}` (`fromList: true`), and focuses the conversation header/composer cleanly.

---

## 3. Group Header, Unified Sidebar & Message Feed (`US-15`, `US-16`, `US-22`, `FR-017`, `FR-020`–`FR-022`)

### 3.1. Unified Sidebar (`ShellSidebar`)

- **Groups filter (`Groups`)**: Shows all active groups ordered by `effective_activity_at DESC, id ASC`. Empty state when `0` groups: `"No groups yet"` / `"Create a group or wait to be added to one."`.
- **Group row preview (`A-003`)**:
  - `lastMessageKind === "system_notice"` -> `rawPreview` directly (no prefix).
  - `lastMessageIsDeleted === true` -> `"This message was deleted"` directly (no prefix).
  - `lastMessageSenderId === user.id` -> `"You: ${rawPreview}"`.
  - Other member's message -> `"${lastMessageSenderDisplayName}: ${rawPreview}"`.
- **DM-only row menu**: `ConversationActionMenu` (`Hide chat`) remains strictly on `type === "dm"` rows (no hide/clear actions on groups in `008`).

### 3.2. Active Group Conversation Header (`ConversationPanel`)

- **Interactive group name trigger (Clarification Q3, `FR-017`)**:
  - Inside `<h1>`, render the group name as a keyboard-accessible `<button>` (`min-h-11`, `aria-haspopup="dialog"`, `aria-expanded={isGroupDetailsOpen}`, `aria-label="Open group details for ${conversation.title}"`) with **NO separate extra info icon button**.
  - Subtitle below `<h1>`: `"${activeMemberCount} member${activeMemberCount === 1 ? "" : "s"}"` (updates live).
- **Header controls**:
  - `Back` button on mobile (`44x44px`, preserves `002` focus restoration).
  - `Search` toggle button (`US-34` in-conversation search, unchanged).
  - No DM action menu (`Hide chat` / `Clear chat` / `Block`) on group conversations.

### 3.3. Group Message Feed (`MessageFeed` & `MessageBubble`)

- `conversationType="group"` activates `003`'s existing sender-name anatomy:
  - Other members' left-aligned user messages show `senderDisplayName` above the bubble text.
  - Viewer's own right-aligned user messages omit the sender name.
  - System notices (`kind === "system_notice"`) render via existing `<SystemNotice>` centered and visually distinct, with zero action menu (never editable, deletable, or quotable).
- Unread divider (`"Unread messages"`): triggered strictly by user-sent text messages (`unread_count > 0`, `first_unread_seq`); system notices never trigger the divider.

---

## 4. `GroupDetailsDrawer`, `EditGroupForm` & `AddGroupMembersView` (`US-16`, `US-17`, `US-22`)

### 4.1. `GroupDetailsDrawer` (`FR-017`, `FR-018`, Clarification Q3)

- **Layout**:
  - Desktop (`>= 768px`): slide-over sheet (`role="dialog"`, `aria-modal="true"`, `aria-labelledby="group-details-title"`) anchored to the right side of the conversation panel (`w-full max-w-sm border-l border-border bg-card shadow-lg`), with subtle backdrop inside/over the viewport.
  - Mobile (`< 768px`, down to `320px`): full-width sheet (`inset-0 w-full`).
  - **Dismissal**: `44x44px` Close button (`aria-label="Close group details"`), backdrop click, or `Escape` closes the drawer and restores focus to the header group-name trigger button WITHOUT deselecting the active conversation (`AppShell` `isOverlayOpen` includes `isGroupDetailsOpen`).
- **Content**:
  - Group name (preserving consecutive internal spaces, wrapping cleanly).
  - Group description (preserving internal newlines via `whitespace-pre-wrap break-words`), or calm neutral note `"No description set."` when `description` is `null`.
  - Active member count badge/label: `"${active_member_count} / 100 members"`.
  - Admin-only action buttons (strictly omitted for `viewer_role === "member"`):
    - `"Edit group"` (`min-h-11`) — toggles inline `EditGroupForm`.
    - `"Add members"` (`min-h-11`, disabled with clear helper note `"This group has reached its 100-member limit."` when `active_member_count >= 100`) — opens `AddGroupMembersView`.
  - **Active member list**:
    - Each row displays: live `display_name` (spaces preserved, truncated cleanly), immutable `@username` (original casing), and visible role badge: `"Admin"` (distinct accent badge) or `"Regular Member"` (neutral muted badge).

### 4.2. `EditGroupForm` (Admin-only, `FR-006`–`FR-009`)

- Pre-populated with current `name` and `description ?? ""`.
- Enforces `INV-2` (`1..100` single-line name, `0..500` multi-line description, live code-point counters).
- Submitting invalid values displays clear English validation errors and leaves previous saved values intact.
- `"Save changes"` and `"Cancel"` buttons (`min-h-11`). `Escape` while editing closes the edit form first (or drawer cleanly).
- On `200 OK`: exits edit mode, updates drawer/header/sidebar caches live (sidebar ordering unchanged on description-only update).

### 4.3. `AddGroupMembersView` (Admin-only, `FR-010`–`FR-015`)

- Debounced directory search (`GET /api/v1/users/search`).
- **Duplicate exclusion (`FR-011`)**: Users already in `group.members` are excluded/unavailable from selection (marked `"Already in group"` and non-selectable if returned by search, or filtered out so they can never be selected a second time).
- Shows remaining capacity (`"You can add up to ${100 - active_member_count} more member(s)."`). Selecting more than remaining capacity prevents submission with `"This group has reached its 100-member limit."`.
- `"Add selected"` (`min-h-11`) submits `POST /api/v1/conversations/{id}/members`.
- On `403 group_member_not_allowed`: displays discreet neutral `"Some selected users cannot be added to this group."` in `role="alert"`.
- On `409 group_member_limit_reached`: displays `"This group has reached its 100-member limit."` in `role="alert"`.
- On `200 OK`: clears selection, returns to details view showing updated member count and newly added members.

---

## 5. Intentional Backward-Compatibility Test Delta (`002`–`007`)

- `frontend/tests/e2e/responsive-app-shell.spec.ts` (`assertNoProhibitedControls`, lines 187–196): previously asserted `"New group"` button did not exist because group creation was not yet built in Sprints 1–5. With `008` introducing `US-15` (`FR-002`), remove `"New group"` from the prohibited-label list while keeping `"Manage display name"`, `input[type="file"]`, `select`, and the single `"Account settings"` link assertions strictly intact.
- All `001`–`007` unit, integration, and E2E tests remain otherwise 100% passing without modification.
