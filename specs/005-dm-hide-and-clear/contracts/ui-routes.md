# UI & Accessibility Contract (Delta): Direct Message Hide and Clear

**Feature**: `005-dm-hide-and-clear` | **Date**: 2026-12-27 | **Spec**: [spec.md](spec.md)

Extends `specs/002-responsive-app-shell/contracts/ui-routes.md`, `specs/003-direct-messages-and-text-core/contracts/ui-routes.md`, and `specs/004-realtime-sidebar-and-navigation/contracts/ui-routes.md`. Zero new routes are added. All user-facing strings are 100% English and meet WCAG 2.2 AA (`>= 4.5:1` contrast, `>= 44x44px` primary touch targets, `0` horizontal overflow down to `320px`).

---

## 1. Entry Points (`INV-5`, `FR-003`, `FR-012`)

### 1.1 Sidebar Direct Message Row Action Menu (`ShellSidebar`)

- **Structure**: Each DM row renders a flex container holding the existing selection `<button data-conversation-id="..." aria-current="...">` (`flex-1 min-w-0`) and a sibling action menu trigger button (`shrink-0 min-h-11 min-w-11`, `MoreVertical` icon, `aria-label="Conversation actions for {conversation.title}"`, `aria-haspopup="menu"`, `aria-expanded`). Never nests `<button>` inside `<button>`.
- **Menu (`role="menu"`)**:
  - `"Hide chat"` (`role="menuitem"`, `min-h-11`, `EyeOff` icon).
- **Behavior**: Selecting `"Hide chat"` invokes `POST /api/v1/conversations/{id}/hide` immediately with no confirmation modal (`A-001`). While pending, trigger/item disables cleanly. On success: removes row from all filter views, discards unsent draft (`FR-022`), and closes the active view cleanly if that DM was open (`FR-014`).

### 1.2 Open Direct Message Header Menu (`ConversationPanel`)

- **Structure**: Inside `<header>` on the right of the conversation title/`@username` block, renders a menu trigger button (`shrink-0 min-h-11 min-w-11`, `MoreVertical` icon, `aria-label="Conversation options"`, `aria-haspopup="menu"`, `aria-expanded`).
- **Menu (`role="menu"`)**:
  - `"Hide chat"` (`role="menuitem"`, `min-h-11`, `EyeOff` icon) — hides immediately (`A-001`), closes active view cleanly, discards draft.
  - `"Clear chat"` (`role="menuitem"`, `min-h-11`, `Trash2` icon, destructive text color) — opens `ClearConversationDialog` (`FR-003`, `FR-004`).

---

## 2. Clear Confirmation Dialog (`ClearConversationDialog`)

- **Semantics**: Rendered via `createPortal(..., document.body)` with `role="alertdialog"`, `aria-modal="true"`, `aria-labelledby`, and `aria-describedby`.
- **Exact English Copy (`FR-004`, `A-002`)**:
  - Heading: `"Clear this chat?"`
  - Description: `"This permanently removes all previous messages from your view and clears the sidebar preview. The other person's copy of the conversation will not be affected."`
  - Cancel button: `"Cancel"` (`variant="outline"`, `min-h-11`, receives initial focus).
  - Confirm button: `"Clear chat"` (`variant="destructive"`, `min-h-11`; displays `"Clearing..."` while pending).
- **Dismissal & No-Op Guarantee (`FR-005`, `INV-5`)**:
  - Clicking `"Cancel"`, clicking the backdrop (when not pending), or pressing `Escape` closes the dialog with zero API call, zero message/preview/unread/draft mutation, and restores focus to the `"Conversation options"` header button.
- **Confirmed Success (`FR-006`, `FR-007`, `FR-022`)**:
  - Closes dialog, empties `MessageFeed` immediately (zero messages, zero day separators, zero `"Unread messages"` divider, zero `"Jump to latest"`, shows calm `"No messages yet. Say hello to start the conversation."` prompt), clears sidebar preview text while keeping sort position and activity timestamp unchanged, resets unread badge to `0`, and discards unsent composer draft.

---

## 3. Direct Link Navigation to a Hidden DM (`FR-015`, `A-003`)

- When a signed-in user navigates directly to `/conversations/:conversationId` for a DM they previously hid:
  1. `useConversationDetail` fetches `GET /api/v1/conversations/:conversationId` and receives `is_hidden: true`.
  2. `AppShell` invokes `openDm.mutate(detail.partner.id)` once (guarded by a ref per `conversationId` so it never loops and never fires after a `dm_hidden` close; the ref resets whenever `conversationId` changes away or when Hide / `dm_hidden` fires for that `conversationId`, so a subsequent direct-link visit to a re-hidden DM in the same SPA session still un-hides cleanly).
  3. The DM reappears in the sidebar across all active sessions of that user (`dm_unhidden`) and displays all un-cleared messages and preserved unread state (or empty if previously cleared).

---

## 4. Honest Error & Rate-Limit Feedback (`FR-019`, `FR-020`, `INV-7`)

- **Visibility across viewports**: `actionErrorNotice` (`role="alert"`, dismissible `min-h-11 min-w-11` close button) renders in `ShellSidebar` when viewing the list AND in `ConversationPanel` when a conversation is open (ensuring mobile open-DM errors from Hide or Clear are always visible).
- **Error copy**:
  - `429 rate_limited`: displays server's neutral retry-later message (e.g., `"Too many requests. Please try again later."`).
  - Offline / network / `5xx` failure on Hide: `"Could not hide this chat. Please check your connection and try again."`
  - Offline / network / `5xx` failure on Clear: `"Could not clear this chat. Please check your connection and try again."`
- On any failure, local messages, sidebar rows, preview, unread count, and unsent composer draft remain completely unchanged so the user can retry cleanly.

---

## 5. Keyboard Ergonomics, `Escape` Continuity & Backward Compatibility (`INV-8`, `FR-021`)

- **Menu keyboard support**: `Enter`/`Space`/`ArrowDown` opens menu and focuses first item; `ArrowDown`/`ArrowUp`/`Home`/`End` moves focus across items; `Escape` calls `event.preventDefault(); event.stopPropagation()`, closes only the menu, and restores focus to its trigger.
- **Dialog keyboard support**: `Tab`/`Shift+Tab` traps focus strictly between `"Cancel"` and `"Clear chat"`; `Escape` calls `event.preventDefault(); event.stopPropagation()`, closes only the dialog, and restores focus to `"Conversation options"`.
- **`AppShell` `Escape` guard**: Global conversation-deselection `Escape` listener does nothing while any menu or `ClearConversationDialog` is open (`event.defaultPrevented` + `isOverlayOpen` defense-in-depth).
- **Mobile active-view close on Hide**: Clears `pendingRestoreConversationIdRef` and moves focus to `listContainerRef` (`Conversation list`) cleanly with zero `"That conversation is not available."` notice.
- **Backward compatibility with `001`–`004` tests**:
  - `ShellSidebar` row action menu renders only when `onHideConversation` is supplied; `ConversationPanel` header menu renders only when `actionsMenu` is supplied.
  - All primary controls (`min-h-11 min-w-11` icon buttons, `min-h-11` menu items and dialog buttons) satisfy `responsive-app-shell.spec.ts`'s `assertTouchTargetsAtLeast44px` and `assertNoProhibitedControls` with zero modifications required to `001`–`004` E2E assertions.
