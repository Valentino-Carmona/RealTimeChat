# UI & Accessibility Contract: Message Actions and Search

**Feature**: `007-message-actions-and-search` | **Date**: 2026-12-28 | **Spec**: [spec.md](spec.md)

Defines all user-facing UI surfaces, exact English copy, keyboard/`Escape` behavior, WCAG 2.2 AA requirements, and backward compatibility over `001`–`006`. Zero new routes are added.

---

## 1. Message Action Menu (`MessageBubble` / `MessageActionMenu`)

- **Trigger**: Compact `MoreVertical` icon button (`aria-label="Message actions"`, `aria-haspopup="menu"`, `aria-expanded`, `min-h-11 min-w-11` hit area) rendered beside non-deleted message bubbles when at least one action is available. Deleted messages (`isDeleted === true`) render **zero** action menu.
- **Dynamic action eligibility** (evaluated on menu open using current `Date.now()`):
  - `Reply`: Shown when the composer is available (`!isBlockedByMe && !isReadOnly`). Never shown on deleted messages (`FR-014`).
  - `Edit`: Shown **only** when `isOwn && !isDeleted && canModifyMessages && isWithinEditDeleteWindow(item.createdAt, nowMs)` (`FR-002`, `FR-004`, `FR-006`).
  - `Delete`: Shown **only** when `isOwn && !isDeleted && canModifyMessages && isWithinEditDeleteWindow(item.createdAt, nowMs)` (`FR-008`, `FR-011`, `FR-012`).
- **Keyboard**: Arrow Up/Down navigates menu items, `Enter`/`Space` activates, `Escape` closes menu and restores focus to the trigger without deselecting the conversation.

---

## 2. Inline Message Editor (`InlineMessageEditor`)

- **Activation**: Choosing `Edit` replaces the bubble's text display with an inline editor pre-filled with `item.body`, auto-focused at the end of text. Leaves main composer draft completely untouched (`FR-007`).
- **Validation & controls** (`FR-005`):
  - Reuses `validation.ts` (`countCodePoints`, `sliceCodePoints`, `capPastedText`, `getCounterState` at `1,800`/`1,950`/`2,000` thresholds, atomic media-paste rejection triggering the polite `"Only text messages are supported."` notice).
  - Keyboard: `Enter` saves, `Shift+Enter` inserts newline, `Escape` cancels cleanly without mutating the message or deselecting the conversation.
  - Buttons: `Save` (disabled when blank/whitespace-only or submitting) and `Cancel`, both `min-h-11`.
  - Identical trimmed text: exits edit mode cleanly without network request, without adding `"Edited"`, and without mutating the message (Clarification #1).
- **Error feedback**: Inline `role="alert"` inside the editor displays exact neutral server errors (e.g., `"The 15-minute window to edit or delete this message has passed."`, `"This message cannot be modified."`, `"Too many attempts. Please wait a moment and try again."`, or `"Your edit could not be saved. Please try again."`), leaving the original message intact.
- **Edited label**: Once `item.editedAt !== null && !item.isDeleted`, render a subtle `"Edited"` label inside the bubble metadata row directly before the 24-hour `HH:MM` time button (`FR-003`).

---

## 3. Delete Message Confirmation Dialog (`DeleteMessageDialog`)

- **Pattern**: Zero-dependency React portal `role="alertdialog"` (`aria-modal="true"`, `aria-labelledby`, `aria-describedby`), identical in focus-trap/restore discipline to `ClearConversationDialog` (`005`) and `BlockUserDialog` (`006`).
- **Exact English copy**:
  - Title: `"Delete message?"`
  - Description: `"This message will be permanently deleted for everyone in this conversation."`
  - Primary destructive button: `"Delete"` (`min-h-11`)
  - Secondary button: `"Cancel"` (`min-h-11`)
- **Dismissal**: `Cancel`, backdrop click, or `Escape` closes the dialog as a 100% no-op, restoring focus to the bubble's action trigger without deselecting the conversation (`FR-008`).
- **Deleted bubble anatomy**: When `item.isDeleted === true`, render `"This message was deleted"` in muted italic plain text inside the bubble at the exact same chronological position, preserving the 24-hour `HH:MM` timestamp, hiding `"Edited"`, and hiding the action menu (`FR-009`, `FR-010`).

---

## 4. Quoted Reply UI (`QuotedReplyBanner` & `QuotedMessagePreview`)

### 4.1. Composer Quote Preview (`QuotedReplyBanner`)

- Rendered directly above the `MessageComposer` textarea whenever `replyTarget` is active for `conversationId`.
- Displays:
  - Header label: `"You"` if `replyTarget.senderId === currentUserId`, otherwise `replyTarget.senderDisplayName` (with `whitespace-pre truncate` preserving internal spaces).
  - Compact single-line truncated snippet of `replyTarget.bodySnippet`.
  - Dismiss button (`aria-label="Cancel reply"`, `min-h-11 min-w-11`): calls `clearReplyTarget(conversationId)` only, keeping any typed composer text intact (`FR-018`).
- Preserved in memory per conversation on conversation switch and mobile Back; cleared on send, manual dismiss, Clear/Hide/Block, page reload, sign-out, or live deletion of the quoted message.

### 4.2. Sent Bubble Quote Preview (`QuotedMessagePreview`)

- Rendered directly above the reply body inside `MessageBubble` whenever `item.quotedMessage !== null && !item.isDeleted`.
- Displays:
  - Header label: `"You"` if `quotedMessage.senderId === currentUserId`, otherwise live `quotedMessage.senderDisplayName`.
  - Snippet:
    - If `quotedMessage.isDeleted`: muted italic `"This message was deleted"` (zero original text; non-jumpable).
    - Else if `!quotedMessage.isVisibleToViewer`: muted italic `"Original message unavailable"` (zero cleared/hidden text; clicking shows polite `role="status"` notice `"Original message is no longer in your visible history."` without fetching hidden history).
    - Else: compact truncated plain-text snippet of `quotedMessage.bodySnippet`; rendered as an accessible `<button type="button">` (`aria-label="Jump to quoted message from <You|senderDisplayName>"`) that smoothly scrolls to the original (auto-loading older visible pages if needed) and applies a 2-second accessible highlight ring (`data-highlighted="true"`, respecting `prefers-reduced-motion`).

---

## 5. In-Conversation Search Bar (`ConversationSearchBar`)

- **Toggle button**: `Search` icon button in `ConversationPanel` header (`aria-label="Search messages in conversation"`, `aria-expanded={isSearchOpen}`, `min-h-11 min-w-11`), placed immediately before `actionsMenu`.
- **Bar layout**: Renders directly below the `ConversationPanel` header when open; zero horizontal overflow down to `320px` width.
  - `<input type="search">` (`aria-label="Search in conversation"`, placeholder `"Search in conversation..."`, `250ms` debounce). Empty/whitespace-only input fires zero requests and clears highlights (`FR-019`).
  - Live status (`role="status"`, `aria-live="polite"`):
    - When `total_matches > 0`: `"<currentIndex + 1> of <total_matches>"` (e.g., `"1 of 3"`).
    - When `total_matches === 0` (after non-empty search completes): `"No matches found"`.
  - Navigation buttons (`min-h-11 min-w-11`):
    - `Previous match` (`ChevronUp`, `aria-label="Previous match"`, disabled when `total_matches <= 1`).
    - `Next match` (`ChevronDown`, `aria-label="Next match"`, disabled when `total_matches <= 1`).
  - `Close search` button (`X`, `aria-label="Close search"`, `min-h-11 min-w-11`).
- **Highlighting**: All literal case-insensitive occurrences of the active trimmed query inside visible non-deleted bubbles are wrapped in pure-JSX `<mark data-search-match="true">` with WCAG AA contrast (`>= 4.5:1`), and the active matched bubble receives `data-search-active="true"` + scroll-into-view (loading older visible pages automatically when needed).
- **Lifecycle**: Closing search or switching conversations (or mobile Back) clears query, match state, and all highlights, restoring focus to the header Search button when closed manually (`FR-019`, `FR-022`, Clarification #5).
- **Sidebar search continuity (`FR-023`)**: `CombinedSidebarSearch` remains 100% untouched — searches strictly conversation names and directory users, never message bodies.

---

## 6. Unified Sidebar Preview Update (`ShellSidebar`)

- Edited latest visible message: shows updated text live, preserving `"You: "` prefix on own DM messages.
- Deleted latest visible message (`conversation.lastMessageIsDeleted === true`): shows strictly `"This message was deleted"` without a `"You: "` prefix for both author and recipient (`FR-013`, Clarification #3).

---

## 7. WCAG 2.2 AA & `001`–`006` Backward Compatibility

- Contrast `>= 4.5:1` on `"Edited"`, `"This message was deleted"`, quote previews, `<mark>` highlights, and search counter in both light and dark themes.
- Primary interactive controls `>= 44x44px` (`min-h-11 min-w-11`); zero horizontal overflow (`scrollWidth <= clientWidth`) down to `320px`.
- `Escape` guard: active menu, inline editor, `DeleteMessageDialog`, and `ConversationSearchBar` each consume `Escape` cleanly without deselecting the open conversation (`002` `INV-6`).
- Zero prohibited controls (no media attachments, no reactions, no pinned messages, no edit history log, no global message search, no rich-text toolbar).
- Existing `001`–`006` tests remain green without selector regressions (all new buttons have distinct accessible names and are strictly additive).
