# UI & Accessibility Contract: Groups Governance and Departures

**Feature**: `009-groups-governance-and-departures`  
**Date**: 2026-12-29  
**Spec**: [spec.md](spec.md) · **Research**: [../research.md](../research.md)

All UI copy is 100% English preserving exact upstream literals (`"Admin"`, `"Regular Member"`, `"Groups"`, `"Edited"`, `"This message was deleted"`). All surfaces comply with WCAG 2.2 AA (`>= 4.5:1` contrast, `>= 44x44px` primary touch targets, focus trapping & restoration, `Escape` overlay isolation, `0` horizontal overflow down to `320px`). Zero new npm dependencies; `.agents/skills/shadcn/SKILL.md` explicitly excluded.

---

## 1. Group Details Drawer Governance Controls (`GroupDetailsDrawer.tsx`)

### 1.1. Member Row Governance Menu (`GroupMemberActionMenu.tsx`)

- **Visibility**: Rendered **strictly** when `group.viewer_role === "admin"`. Never rendered for `Regular Member`s (`US-18` S2, `US-19` S4).
- **Trigger**: Single `44x44px` icon button (`aria-haspopup="menu"`, `aria-expanded`, `aria-label="Member actions for <display_name>"`) next to the member's role badge so rows stay overflow-free down to `320px`.
- **Menu Items by Target Row**:
  - **Other active `Regular Member`**:
    - `"Make Admin"` -> executes `PATCH .../role` (`{ role: "admin" }`) directly without a confirmation modal (`spec.md` §`Clarifications`).
    - `"Remove from group"` -> opens **Remove Member** confirmation dialog (`GroupConfirmDialog`).
  - **Other active `Admin`**:
    - `"Remove as Admin"` -> executes `PATCH .../role` (`{ role: "member" }`) directly without a confirmation modal.
    - `"Remove from group"` -> opens **Remove Member** confirmation dialog (`GroupConfirmDialog`).
  - **Admin's own row (`member.id === currentUser.id`)**:
    - `"Step down as Admin"` (or `"Remove as Admin"`):
      - When `activeAdminCount >= 2`: executes `PATCH .../role` (`{ role: "member" }`) directly without a confirmation modal.
      - When `activeAdminCount === 1`: prevents self-demotion and displays a clear inline `role="alert"` explanation inside the drawer: `"A group must have at least one Admin. Promote another member or leave the group instead."` (also enforced authoritatively server-side with `409 group_last_admin_cannot_demote`).
    - Never exposes `"Remove from group"` on own row (self-exit always goes through `"Leave group"`).

### 1.2. `"Leave group"` Placement (`spec.md` §`Clarifications`)

- Placed **exclusively** inside `GroupDetailsDrawer` (footer action section, available to every active `Admin` and `Regular Member`; zero separate extra header action menu).
- Button label: `"Leave group"` (`min-h-11 w-full`, destructive/outline styling with `>= 4.5:1` contrast).
- Clicking `"Leave group"` opens the **Leave Group** confirmation dialog (`GroupConfirmDialog`).

---

## 2. Mandatory Confirmation Dialogs (`GroupConfirmDialog.tsx`)

Reusable zero-dependency portal `role="alertdialog"` (`aria-modal="true"`, focus trap, focus restoration to trigger on cancel/dismiss, `Escape` & backdrop click = 100% no-op without deselecting active conversation, `min-h-11` buttons):

| Dialog Variant | Title | Body Copy | Confirm Label | Cancel Label |
| --- | --- | --- | --- | --- |
| **Remove member** (`FR-003`) | `"Remove member?"` | `"Remove <display_name> from <group_name>? They will no longer receive new messages from this group."` | `"Remove"` | `"Cancel"` |
| **Leave group** (`FR-010`) | `"Leave group?"` | `"Leave <group_name>? You will no longer receive new messages, and you can still read past history until you remove it from your sidebar."` | `"Leave group"` | `"Cancel"` |
| **Remove from sidebar** (`FR-017`) | `"Remove group from sidebar?"` | `"Remove <group_name> from your sidebar? Your past history for this group will be permanently discarded if you are added back later."` | `"Remove from sidebar"` | `"Cancel"` |

- **No confirmation modal** for `"Make Admin"`, `"Remove as Admin"`, or `"Step down as Admin"` (`spec.md` §`Clarifications`: immediately reversible actions execute directly).

---

## 3. Departed Group Read-Only View (`ConversationPanel.tsx`, `DepartedGroupComposerNotice.tsx`, `ShellSidebar.tsx`)

When `conversation.type === "group"` and `conversation.membershipStatus` is `"left"` or `"removed"`:

1. **Header (`ConversationPanel.tsx`)**:
   - Displays `conversation.title` (frozen pre-departure group name snapshot) as **static non-interactive `<h1>` text** (no `<button>` trigger, `onOpenGroupDetails` omitted).
   - Omits the member-count subtitle completely (`activeMemberCount` is `null`).
   - Keeps in-conversation Search toggle button available so the former member can search strictly within their allowed pre-departure history (`INV-1`, `INV-6`).
   - Auto-closes `GroupDetailsDrawer` immediately if it was open when departure/removal occurred.
2. **Message Feed (`MessageFeed.tsx` / `MessageBubble.tsx`)**:
   - Displays allowed pre-departure history up to and including the user's own `member_left` or `member_removed` centered system notice.
   - Hides/disables message action menus (`Reply`, `Edit`, `Delete`) because `canModifyMessages === false` and `isDepartedGroup === true`.
   - Any active inline edit box, delete dialog, or composer reply quote is closed/discarded immediately upon transitioning to departed state (`A-001`).
3. **Composer Replacement (`DepartedGroupComposerNotice.tsx`)**:
   - Completely replaces `MessageComposer` with a `role="region" aria-label="Departed group notice"` banner:
     - Copy: `"You are no longer a member of this group."`
     - Primary button (`min-h-11`): `"Remove from sidebar"` -> opens **Remove from sidebar** confirmation dialog (`GroupConfirmDialog`).
4. **Sidebar Row (`ShellSidebar.tsx`)**:
   - Shows the departed group at its frozen `effectiveActivityAt` with its frozen `title`, latest visible preview (typically the departure/removal notice), and preserved pre-departure `unreadCount` badge (if any).
   - Exposes `ConversationActionMenu` with `"Remove from sidebar"` on departed group rows (`membershipStatus === "left" || membershipStatus === "removed"`). Active group rows continue to have **no** sidebar-removal menu (`FR-017`).
5. **Post-Removal Navigation**:
   - Upon confirming `"Remove from sidebar"` (locally or via `group_sidebar_removed` WS event), if the departed group is currently open, `AppShell` navigates cleanly to `/` (`replace: true, state: null`) without showing `"That conversation is not available."` (`FR-017`).

---

## 4. Error Feedback & Overlay `Escape` Precedence

- Failed governance, departure, or sidebar-removal requests (including `429 rate_limited`, `409` conflicts, or network failures) render a clear, neutral English `Alert` (`role="alert"`) inside the active drawer/panel/sidebar without falsely mutating local state (`FR-022`).
- `Escape` precedence (`002` `INV-6`): closes the innermost active overlay first (`GroupConfirmDialog` -> `GroupMemberActionMenu` -> `GroupDetailsDrawer` -> `ConversationActionMenu`) via `preventDefault()` / `stopPropagation()` without ever deselecting the active conversation.
- Zero backward-compatibility regressions on `001`–`008` routes or automated tests.
