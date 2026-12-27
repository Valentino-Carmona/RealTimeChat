# UI Routes & Interaction Contract: Realtime Sidebar and Navigation

**Feature**: `004-realtime-sidebar-and-navigation` | **Date**: 2026-12-26 | **Spec**: [spec.md](spec.md)

Delta UI contract over `002-responsive-app-shell` (`specs/002-responsive-app-shell/contracts/ui-routes.md`) and `003-direct-messages-and-text-core` (`specs/003-direct-messages-and-text-core/contracts/ui-routes.md`). All routes, `AuthGuard`, `GuestOnlyGuard`, mobile single-pane layout (`< 768px`), desktop split view (`>= 768px`), `h-dvh`, focus management, and `003` feed/composer anatomy remain intact.

---

## 1. Routes & Filter Reset Lifecycle

No new URL routes are added (`/` , `/conversations`, `/conversations/:conversationId`, `/conversations/*`, `/settings`, `/login`, `/register`, `/forgot-password`, `/reset-password` remain unchanged).

- **Quick filter state** (`"all" | "dm" | "groups" | "unread"`) lives in React state inside `AppShell` (zero URL query params, zero `localStorage`/`sessionStorage` keys):
  - **Preserved** across combined sidebar search/clear, selecting search results, desktop conversation switching, and mobile `←` Back.
  - **Reset to `All`** on full page reload and when returning from `/settings` via `"Back to app"`.

---

## 2. Unified Live-Sorted Sidebar (`ShellSidebar.tsx`)

### 2.1 Combined Sidebar Search Bar (`CombinedSidebarSearch.tsx` — replaces `DirectorySearch.tsx`)

- Semantic `<input type="search">` with:
  - `aria-label="Search conversations and users"`
  - `placeholder="Search conversations or @username"`
  - `maxLength={100}`, `autoComplete="off"`, `spellCheck={false}`, `250ms` debounce
  - Visible clear button when `rawQuery.length > 0` (`aria-label="Clear search"`, `min-h-11 min-w-11` or cleanly aligned touch target `>= 44x44px` on mobile)
- **`Escape` key override (`FR-030`, `002` `INV-6`)**: `onKeyDown` calls `event.preventDefault(); event.stopPropagation();` for `Escape` unconditionally (even when input is non-empty), ensuring **both** search text and the active conversation stay unchanged across Chromium/WebKit/Firefox.
- **Empty / whitespace / lone `"@"`**: Exits search mode silently without dumping users and restores the active quick filter list (`L_F`).
- **Results display**:
  - Two labeled sections (`role="region"` / heading): **`"Conversations"`** and **`"People"`**.
  - Empty sections are **omitted** (never render an empty sub-header).
  - Deduplication enforced server-side (existing visible DMs appear only under `"Conversations"`).
  - Zero matches across both sections: `"No conversations or people matched your search."`
  - Loading status: `"Searching..."` (`role="status"`).
  - `429` throttle: `"Too many attempts. Please wait a moment and try again."` (neutral, preserves input).
  - Generic error: `"Could not search right now. Please try again."`
  - Selecting a conversation or directory user clears the search box (restoring the previous filter behind the scenes) and opens that conversation cleanly.

### 2.2 Quick Filter Bar (`SidebarFilterTabs.tsx`)

Placed directly below the combined search bar and above the unified conversation list.

- Exact English labels (in order): **`"All"`**, **`"Direct messages"`**, **`"Groups"`**, **`"Unread"`**.
- Accessible semantics: `role="tablist"` or `role="group"` (`aria-label="Filter conversations"`) using buttons with `aria-pressed={isActive}`, `min-h-11` touch targets, visible focus rings, `flex-wrap` or clean horizontal layout with **zero** page horizontal overflow down to `320px`.

### 2.3 Conversation Row Anatomy

Each row (`<button type="button" data-conversation-id={id} aria-current={isActive ? "page" : undefined}>`, `min-h-[56px]`, `min-w-0`):
1. **Top line**: Conversation title (`truncate whitespace-pre`, authoritative `display_name` with internal spaces preserved) + right-aligned 24-hour activity timestamp (`tabular-nums`, `HH:MM` today, `"Yesterday"`, or `"21 December 2026"` via `formatSidebarActivityTime`).
2. **Bottom line**: Concise single-line preview (`truncate`, `"You: "` prefix strictly when `type === "dm" && lastMessageSenderId === currentUser.id`; empty `""` for 0-message DMs or cleared DMs via `005` seam; falls back visually with preserved row height) + right-aligned **Unread count badge** (rendered **only** when `unreadCount > 0`):
   - Visual text: exact integer for `1..99`, `"99+"` for `>= 100`.
   - Accessible label: `aria-label={`${unreadCount} unread message${unreadCount === 1 ? "" : "s"}`}` exposing the exact integer count to assistive tech.
   - Contrast: `>= 4.5:1` in both light and dark modes (e.g., `bg-primary text-primary-foreground`).

### 2.4 On-Demand Pagination

- Bottom sentinel observed via `IntersectionObserver` triggers `fetchNextPage()` when `hasNextPage && !isFetchingNextPage`.
- Accessible fallback button: `"Load more conversations"` (`min-h-11`) whenever `hasNextPage` is true.

### 2.5 Exact Empty States

| State | Primary Heading / Text | Secondary Text |
| --- | --- | --- |
| `All` (0 conversations) | `"No conversations yet"` *(preserves `001`/`002`/`003` heading)* | — |
| `Direct messages` (0 matches) | `"No direct messages yet"` | `"Search for someone above to start a conversation."` |
| `Groups` (0 matches in `004`) | `"No groups yet"` | `"Groups will appear here when you join one."` |
| `Unread` (0 matches) | `"You're all caught up"` | `"No unread conversations right now."` |
| Combined search (0 matches) | `"No conversations or people matched your search."` | — |

**Heading-level invariant (`002` single-`<h1>` landmark rule)**: On mobile viewports (where `ShellSidebar` renders as `<main>`), empty quick-filter states (`"No conversations yet"`, `"No direct messages yet"`, `"No groups yet"`, `"You're all caught up"`) render their primary heading as `<h1>` so exactly one visible `<h1>` exists. On desktop viewports (inside `<aside>`), they render as `<h2>` (while the right panel hosts the single `<h1>`).

---

## 3. Unread Divider & Stable Scroll Navigation (`MessageFeed.tsx`)

### 3.1 `"Unread messages"` Divider

- Rendered as a centered horizontal separator (`role="separator"`, `aria-label="Unread messages"`, exact text **`"Unread messages"`**) directly above the first loaded message where `senderId !== currentUserId && seq >= visitFirstUnreadSeq` (once `hasLoadedFirstUnread === true`).
- Persists for the entire visit even after the sidebar unread badge clears.
- Dismisses cleanly on: switching to another conversation, returning to the mobile list, full page reload, or sending the viewer's own message.
- Styled using semantic surface/foreground tokens (`>= 4.5:1` contrast in light and dark modes).

### 3.2 Auto-Scroll & Reading Position Stability

- Near-bottom threshold: `BOTTOM_STICK_THRESHOLD_PX = 120`.
- When opening any conversation: always start scrolled to the newest message at the bottom (`003` parity).
- Incoming message while `distanceFromBottom <= 120` (in any tab, including hidden/backgrounded tabs):
  - Scroll gently into view (`behavior: prefersReducedMotion ? "auto" : "smooth"`).
  - If `!hasUnloadedUnreadAbove`: immediately mark read (`POST .../read` with `message.seq`).
- Incoming message while `distanceFromBottom > 120`:
  - Strictly preserve `scrollTop` (zero viewport yanking).
  - Do **not** mark read yet.
  - Increment `pendingNewCount` indicator on `"Jump to latest"`.

### 3.3 `"Jump to latest"` Button

- Visible **whenever** `distanceFromBottom > 120` (Clarification 2026-12-26).
- Floating accessible button positioned above the composer (`min-h-11`, `>= 44x44px`, `shadow-card`, `>= 4.5:1` contrast):
  - Label: `ArrowDown` icon + exact text **`"Jump to latest"`**.
  - When `pendingNewCount > 0`: displays compact waiting-count badge (`1`–`99`, `"99+"` for `>= 100`) and sets `aria-label={`Jump to latest, ${pendingNewCount} new message${pendingNewCount === 1 ? "" : "s"}`}`.
- Activating `"Jump to latest"` (click/tap/Enter/Space):
  - Scrolls immediately to bottom (`behavior: "auto"`).
  - Hides the button and resets `pendingNewCount` to `0`.
  - Advances read cursor to newest loaded `seq` when `!hasUnloadedUnreadAbove`.

---

## 4. WCAG 2.2 AA & Strict Text-Only Compliance

- **Landmarks & headings**: Preserves single `<main>` and single visible `<h1>` per active state (`002` `R-06`).
- **Contrast**: `>= 4.5:1` on quick filter active/inactive states, unread badges, preview text, timestamps, `"Unread messages"` divider, and `"Jump to latest"` button in both light and dark modes (`frontend/src/index.css`).
- **Touch targets**: `>= 44x44px` (`min-h-11 min-w-11` where applicable) on quick filters, search clear button, conversation rows, `"Load more conversations"`, and `"Jump to latest"`.
- **Responsive width**: Zero horizontal overflow (`scrollWidth <= clientWidth`) down to `320px`.
- **Motion**: Gentle auto-scroll respects `@media (prefers-reduced-motion: reduce)`.
- **Live announcements**: Unread badge exposes exact count via `aria-label`; search status and empty states use `role="status"`.
- **Prohibited elements**: Zero synthetic groups, zero `"New group"` / hide / clear / block / edit / delete / reply / typing / presence / receipt / offline-banner / media controls (`Constitution Principle I`, `FR-033`).
- **Language**: 100% English copy preserving exact upstream literals: `"All"`, `"Direct messages"`, `"Groups"`, `"Unread"`, `"Unread messages"`, `"Jump to latest"`, `"Edited"`, `"This message was deleted"`.

---

## 5. Intentional Backward-Compatibility Deltas on Existing `003` Tests

Because `FR-017` replaces the `003` directory-only search bar with the combined sidebar search bar (`"Search conversations and users"`) and `FR-013` introduces the four quick filters (`"All"`, `"Direct messages"`, `"Groups"`, `"Unread"`), these exact existing test files require updating during `004` implementation:

| File | Current `003` Selector / Assertion | `004` Replacement |
| --- | --- | --- |
| `frontend/tests/e2e/direct-messages-and-text-core.spec.ts` | `"Search users"`, `"No users found."` (lines ~220, 249, 252, 295, 733) | `"Search conversations and users"`, `"No conversations or people matched your search."` |
| `frontend/tests/e2e/responsive-app-shell.spec.ts` | `assertNoProhibitedControls` (`L190-L199`) forbids `"All"`, `"Direct messages"`, `"Groups"`, `"Unread"` buttons/links | Remove `"All"`, `"Direct messages"`, `"Groups"`, `"Unread"` from the forbidden list while keeping `"New group"`, `"Manage display name"`, and file/select input assertions intact |
| `frontend/tests/unit/app-shell.test.tsx` | `"Search users"` / searchbox mock assertions | `"Search conversations and users"` / combined search mock |
| `frontend/tests/unit/directory-search.test.tsx` | Standalone `DirectorySearch` tests | Delete together with `DirectorySearch.tsx`; all coverage consolidated into `CombinedSidebarSearch.tsx` and `combined-sidebar-search.test.tsx` |

*Preserved unchanged*: `001` tests (`accounts-and-sessions.spec.ts`, `accessibility.spec.ts`, `"No conversations yet"` heading), `002` shell history/focus/`Escape`/unavailable-notice checks, and `003` messaging/linkify/media-rejection/date-format tests.
