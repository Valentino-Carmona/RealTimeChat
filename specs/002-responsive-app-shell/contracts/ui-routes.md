# Contract: Frontend UI Routes, Layout Duality & Guard Matrix (`002-responsive-app-shell`)

**Date**: 2026-12-25  
**Router**: `react-router-dom` v7 (`BrowserRouter`)  
**Language**: 100% English UI copy (`FR-023`, Constitution Principle II)  
**Accessibility**: WCAG 2.2 AA (`FR-020`, `FR-021`, `FR-022`, `SC-006`)  
**Backward compatibility**: Extends [001-accounts-and-sessions/contracts/ui-routes.md](../../001-accounts-and-sessions/contracts/ui-routes.md) without altering any existing `001` route, guard, or `SettingsPage` contract.

---

## 1. Route & Guard Matrix (Delta over `001`)

| Path | View / Behavior | Guard | Unauthenticated Visitor | Signed-In User | Spec Coverage |
| --- | --- | --- | --- | --- | --- |
| `/` | `AppShell` unselected root | `AuthGuard` | Zero shell/chat data; redirect → `/login` (`replace`) | Desktop: split view (sidebar + empty right panel). Mobile: single-pane conversation list. | `US-23`, `FR-001`, `FR-003`, `FR-006`, `FR-012`–`FR-014` |
| `/conversations` | Empty conversation segment | `AuthGuard` | Redirect → `/login` (`replace`) | Immediate redirect → `/` (`replace`, no notice) | `FR-010`, `INV-3` |
| `/conversations/:conversationId` | `AppShell` active conversation | `AuthGuard` | Zero shell/chat data; redirect → `/login` (`replace`) | Valid ID in seam: desktop split view or mobile single-pane conversation. Unknown/unavailable ID: redirect → `/` (`replace`) with dismissible notice. | `US-23`, `FR-001`, `FR-004`–`FR-011`, `INV-1`–`INV-3` |
| `/conversations/*` | Malformed nested conversation path (e.g., `/conversations/a/b`) | `AuthGuard` | Redirect → `/login` (`replace`) | Immediate redirect → `/` (`replace`) with dismissible neutral unavailable notice | `FR-011`, `INV-3` |
| `/settings` | Dedicated `SettingsPage` (unchanged from `001`) | `AuthGuard` | Redirect → `/login` (`replace`) | Renders `SettingsPage`; `"Back to app"` always navigates to `/` (unselected shell root) | `FR-019`, `INV-4` |
| `/login`, `/register` | Unchanged from `001` | `GuestOnlyGuard` | Renders form | Redirect → `/` (`replace`) | `001` continuity |
| `/forgot-password`, `/reset-password` | Unchanged from `001` | Unguarded | Renders flow | Renders flow | `001` continuity |
| `*` | Unchanged `FallbackRedirect` from `001` | Redirect | Redirect → `/login` (`replace`) | Redirect → `/` (`replace`) | `001` continuity |

---

## 2. Navigation & History Contract (`INV-3`, `FR-005`, `FR-008`, `FR-010`)

- **Router state payload (`ShellLocationState`)**:
  ```ts
  export interface ShellLocationState {
    fromList?: boolean;
    unavailableConversation?: boolean;
  }
  ```
- **Transitions**:
  1. Unselected (`/`) → Conversation `A`: `navigate("/conversations/" + encodeURIComponent(a), { state: { fromList: true } })`.
  2. Conversation `A` → Conversation `B`: `navigate("/conversations/" + encodeURIComponent(b), { replace: true, state: { fromList: currentState?.fromList === true } })`.
  3. Conversation `A` → Conversation `A`: no-op (zero navigation, zero flicker, zero history push).
  4. Mobile `←` Back or `Escape` (outside text input):
     - If `fromList === true`: `navigate(-1)` (returns to `/` in 1 step, keeping history clean).
     - If `fromList !== true` (cold direct link): `navigate("/", { replace: true })` (returns to unselected list inside RealTimeChat without exiting the app).
  5. Unknown, malformed, or removed `conversationId`: `navigate("/", { replace: true, state: { unavailableConversation: true } })` inside `useEffect`. Zero existence or private-data leakage.
  6. Dismissible notice consumption on `/`: latch into local state keyed by `location.key` (`handledNoticeKeyRef`, safe under React 19 `StrictMode` double-mount and reset when `location.state?.unavailableConversation` clears so subsequent unavailable redirects after dismissal display the notice again), then clear router state via `navigate("/", { replace: true, state: null })`. Dismissing or selecting any valid conversation clears the notice immediately.

---

## 3. Exact Copy & UI Control Contract (`FR-012`–`FR-015`, `FR-017`, `FR-023`, `A-005`)

| Surface | Required Copy / Elements | Prohibited Elements |
| --- | --- | --- |
| Auth loading (`status === "loading"`) | `"Checking your session..."` (`AuthLoadingScreen` from `001`) | Any shell header, sidebar, or conversation data |
| Sidebar / mobile-list `<header>` | First `<p>`: `user.display_name` (`truncate whitespace-pre`). Second `<p>`: `@{user.username}` (`truncate`, original casing). Link: `"Account settings"` (`/settings`). Button: `"Sign out"` (shows `"Signing out..."` while pending). | Disabled search input, filter chips (`All`, `Direct messages`, `Groups`, `Unread`), `"New group"` button, avatars, media controls |
| Desktop sidebar empty (`0` chats) | `<h2>No conversations yet</h2>` (concise heading only) | Duplicate paragraph, duplicate `"Account settings"` or `"Manage display name"` button, demo chats |
| Desktop right-panel empty (`0` chats) | `<h1>Start a conversation</h1>` + calm English paragraph explaining how to search the directory for a person or create a new group (e.g., `"To start chatting, search the directory for a person or create a new group."`) | Duplicate `"No conversations yet"` paragraph, `"Account settings"` / `"Manage display name"` shortcuts, dead buttons |
| Mobile list empty (`0` chats) | `<h1>No conversations yet</h1>` + calm English paragraph explaining how to search the directory for a person or create a new group | Duplicate `"Account settings"` / `"Manage display name"` shortcuts, dead buttons, demo chats |
| Desktop right-panel empty (`>= 1` chats, unselected) | `<h1>Select a conversation</h1>` + calm English paragraph explaining how to select a conversation, search the directory for a person, or create a new group | Dead buttons, fake previews/timestamps/badges |
| Mobile list header (`>= 1` chats, unselected) | `<h1>Conversations</h1>` + `<nav aria-label="Conversation list">` | Filter chips, search bar, `"New group"` button |
| Unavailable-conversation notice | `<Alert variant="info" role="status" aria-live="polite">` containing `"That conversation is not available."` + dismiss `<Button variant="ghost" size="icon" aria-label="Dismiss notice">` (`min-h-11 min-w-11`) | Raw IDs, `"forbidden"`, `"does not exist"`, stack traces, cryptic codes |
| Active conversation `<header>` | Mobile only: `←` Back `<Button variant="ghost" size="icon" aria-label="Back">` (`min-h-11 min-w-11`) immediately preceding `<h1 tabIndex={-1}>{conversation.title}</h1>`. Desktop: `<h1>{conversation.title}</h1>` only (no Back button). | Fabricated messages, composer controls, media/call/attachment buttons, `requestFullscreen()` |

---

## 4. Accessibility & Responsive Contract (`FR-018`, `FR-020`–`FR-022`, `SC-006`)

- **Viewport duality**: `>= 768px` (`desktop`) renders `<aside aria-label="Conversations">` + `<main>` side by side; `< 768px` (`mobile`) renders strictly one `<main>` view at a time (WhatsApp-style single pane, never browser fullscreen API).
- **Zero horizontal overflow**: `document.documentElement.scrollWidth <= document.documentElement.clientWidth` from `320px` mobile to wide desktop viewports, including 50-code-point unspaced display names and emojis.
- **Landmarks & headings**: Strictly one `<main>` and one visible `<h1>` per rendered view state (preserving `001`'s `accessibility.spec.ts`).
- **Focus management**:
  - Opening a conversation on mobile (or transitioning desktop → mobile with a conversation active) moves keyboard focus to the active conversation's `<h1 tabIndex={-1}>`.
  - Activating mobile on-screen `←` Back (or `Escape` on mobile) restores focus to the originating conversation button via ref registry (falling back to the list container `tabIndex={-1}` if unavailable).
  - Pressing `Escape` outside text inputs (`input`, `textarea`, `select`, `isContentEditable`) deselects the active conversation using the same Back logic; inside text inputs or when unselected, `Escape` is a safe no-op.
- **Touch targets & contrast**: All interactive buttons/links (including `←` Back, `Dismiss notice`, `Account settings`, `Sign out`, and conversation rows) meet `>= 44x44px` (`min-h-11`, `min-w-11` for icon buttons). Text contrast meets `>= 4.5:1` (`>= 3.0:1` large text) using existing `frontend/src/index.css` semantic tokens. Visible focus indicators (`focus-visible:outline-2` / `ring`) remain enabled on all interactive controls.
