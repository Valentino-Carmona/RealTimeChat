# UI & Interaction Contract: Blocking and Privacy

**Feature**: `006-blocking-and-privacy` | **Date**: 2026-12-27 | **Scope**: Delta over `001`–`005` UI contracts

This contract defines the UI entry points, copy, keyboard/focus behavior, error handling, and WCAG 2.2 AA rules for discreet blocking, direct unblocking, partner profile popover/sheet, and Account Settings -> Blocked users. All `001`–`005` routes, landmarks, and accessibility guarantees remain intact.

---

## 1. Entry Points Inside an Open Direct Message (`FR-004`, `FR-013`, `INV-8`)

### 1.1 Partner Identity Trigger in DM Header (`Clarification Q5`)

- Inside `ConversationPanel` header:
  - Keep `<h1 ref={titleHeadingRef} tabIndex={-1}>` as the programmatic mobile focus target (`002` `INV-6` continuity).
  - Place an accessible button inside `<h1>` (`<button type="button" aria-haspopup="dialog" aria-expanded={isProfileOpen} aria-label="View profile for {conversation.title}">`) rendering `conversation.title` (`whitespace-pre truncate`) with at least `44px` height (`min-h-11`), keeping `@username` directly below (`truncate`).
  - Activating this trigger opens `PartnerProfilePopover` for the DM partner.

### 1.2 Open DM Header Menu (`ConversationActionMenu` from `005`)

- Extends the open DM header menu (`aria-label="Conversation options"`, matching `005`) with:
  1. `"View profile"` — opens `PartnerProfilePopover`.
  2. `"Hide chat"` — existing `005` action.
  3. `"Clear chat"` — existing `005` action.
  4. `"Block"` (when `!conversation.isBlockedByMe`) — opens `BlockUserDialog`.
     OR `"Unblock"` (when `conversation.isBlockedByMe`) — calls `DELETE /api/v1/blocks/{partner.id}` directly with **no** confirmation modal (`FR-013`).
- Sidebar DM row menu (`005`) remains strictly `"Hide chat"` only.
- Blocked DM rows in the unified sidebar remain visually unchanged (partner `display_name`, last pre-block visible preview, pre-block activity timestamp, untouched pre-block unread badge, and **no** `"Blocked"` badge) (`Clarification Q3`, `INV-3`, `INV-5`).

---

## 2. Lightweight Partner Profile Popover / Sheet (`PartnerProfilePopover`)

- Triggered by the DM header partner identity button OR `"View profile"` in the DM header menu.
- Semantics: `role="dialog"`, `aria-label="{display_name} profile"`, keyboard accessible, closes on Close button (`min-h-11 min-w-11`), outside click, or `Escape` (without deselecting the active conversation), and restores focus cleanly to the triggering control.
- Content:
  - Partner's authoritative `display_name` (`whitespace-pre break-words`, reflecting `US-04` updates).
  - Partner's immutable `@username` (original letter casing preserved).
  - Primary action button (`min-h-11`, `>= 44x44px`):
    - When `!isBlockedByMe`: `"Block"` (closes popover and opens `BlockUserDialog`).
    - When `isBlockedByMe`: `"Unblock"` (acts directly without extra confirmation modal, closes popover on success).
- Zero prohibited controls (no avatar upload, bio, phone number, report/flag button, or media gallery).

---

## 3. Block Confirmation Modal (`BlockUserDialog`, `FR-005`, `INV-8`)

- Semantics: Zero-dependency portal `role="alertdialog"`, `aria-modal="true"`, `aria-labelledby`, `aria-describedby`.
- Exact English copy:
  - Heading: `Block {display_name}?`
  - Body: `You will no longer receive direct messages from this person. They will not be notified.`
  - Actions (`min-h-11`, `>= 44x44px`):
    - Secondary: `Cancel`
    - Destructive primary: `Block` (loading label: `Blocking...`)
- Dismissal rules:
  - Clicking `Cancel`, clicking the backdrop, or pressing `Escape` closes the modal as a **100% no-op** (zero API call, composer unchanged, unsent draft preserved, focus restored to trigger).
- Confirm behavior:
  - Calls `PUT /api/v1/blocks/{partner.id}`.
  - On success: closes modal, discards unsent in-memory composer draft for that DM (`useDraftStore.getState().clearDraft(conversationId)`), replaces composer with `BlockedComposerNotice`, updates `["blocks"]` cache.
  - On failure (network/offline/`429`/server error): closes `BlockUserDialog` and displays the honest English `role="alert"` notice via `005`'s cross-viewport `actionErrorNotice` slot (`ConversationPanel` + `ShellSidebar`, matching `ClearConversationDialog`), never falsely reporting success and preserving local state and draft consistent with server state (`FR-023`, `FR-024`).

---

## 4. Blocked Direct Message Notice (`BlockedComposerNotice`, `Clarification Q1`, `FR-006`, `FR-013`)

- Rendered in `ConversationPanel` in place of `<MessageComposer />` whenever `conversation.isBlockedByMe === true`.
- **Complete replacement**: zero `<textarea>` and zero `Send` button exist in the DOM while `isBlockedByMe === true`.
- Layout & copy (`role="region"`, `aria-label="Blocked contact notice"`):
  - Text: `You blocked {display_name}. Unblock to send messages.`
  - Button (`min-h-11`, `>= 44x44px`): `Unblock` (loading label: `Unblocking...`).
  - Clicking `Unblock` calls `DELETE /api/v1/blocks/{partner.id}` directly without any confirmation modal; on success, immediately restores `<MessageComposer />`.
- Pre-block message history above the notice remains fully scrollable and readable (including any pre-block `"Unread messages"` divider if present, `INV-5`).

---

## 5. Account Settings -> Blocked Users Section (`BlockedUsersSection`, `US-08`, `FR-018`–`FR-020`)

- Mounted inside `SettingsPage.tsx` (`<main>`) directly below the existing profile `<Card>`, preserving all `001`–`005` form labels, inputs, and tests untouched.
- Section heading: `<h2>Blocked users</h2>` with brief subtitle `People you block cannot send you direct messages or add you to groups. They are not notified.`
- States:
  - **Loading**: `role="status"` — `Loading blocked users...`
  - **Empty (`items.length === 0`)**: calm, friendly English empty state — `No blocked users` + `You have not blocked anyone.`
  - **Populated (`items.length >= 1`)**: accessible list (`<ul>` / `<li>`) where each row renders:
    - Live authoritative `display_name` (`min-w-0 truncate whitespace-pre`, reflecting `US-04` updates).
    - Unchanged immutable `@username` (`min-w-0 truncate`, original letter casing).
    - Direct `Unblock` button (`min-h-11`, `shrink-0`, `aria-label="Unblock {display_name}"`, loading label `Unblocking...`), acting directly without confirmation modal (`FR-013`).
  - **Error**: honest `role="alert"` English error notice (including neutral retry-later message on `429`) without corrupting list state (`FR-023`, `FR-024`).

---

## 6. Accessibility, Responsive Layout & Compatibility (`FR-025`, `INV-10`)

- **Viewport range**: Desktop split view (`>= 768px`) and mobile single-pane view (`< 768px`) down to `320px` width with `scrollWidth <= clientWidth` (zero horizontal overflow).
- **Touch targets**: All primary controls (partner identity trigger, header menu button, popover Close & Block/Unblock buttons, modal Cancel & Block buttons, blocked notice Unblock button, Settings Blocked users Unblock buttons) meet `min-h-11 min-w-11` (`>= 44x44px`).
- **Contrast**: `>= 4.5:1` for all text and controls in light and dark tokens.
- **Keyboard & `Escape` continuity**:
  - `BlockUserDialog` traps `Tab`/`Shift+Tab` focus and restores focus on close.
  - Pressing `Escape` while `PartnerProfilePopover`, `BlockUserDialog`, `ConversationActionMenu`, or `ClearConversationDialog` is open closes **only** that overlay and never triggers `AppShell` conversation deselection.
- **Backward compatibility with `001`–`005` tests**:
  - `SettingsPage` keeps single `<h1>Account settings</h1>`, existing form controls, and `"Back to app"` unchanged (`BlockedUsersSection` uses `<h2>Blocked users</h2>`).
  - `ConversationPanel` keeps `<h1 ref={titleHeadingRef} tabIndex={-1}>` as the mobile focus target and keeps all existing `003`–`005` test assertions valid.
