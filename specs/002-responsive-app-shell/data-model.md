# Data Model: Responsive App Shell

**Branch**: `002-responsive-app-shell` | **Date**: 2026-12-25 | **Spec**: [spec.md](spec.md)

`002-responsive-app-shell` is strictly frontend-only: it introduces **zero PostgreSQL tables, zero Alembic migrations, and zero backend DTO changes**. All models below are typed client-side view/navigation entities derived from `specs/002-responsive-app-shell/spec.md` §`Key Entities` and reusing `UserProfile` from `001-accounts-and-sessions`.

---

## 1. Signed-In Shell Context (Reused from `001-accounts-and-sessions`)

Represents the authenticated viewer's active session state consumed by the shell header and guards (`INV-1`, `INV-4`, `FR-001`, `FR-002`, `FR-017`).

- **Source**: `useAuthStore` (`frontend/src/lib/auth-store.ts`) + `AuthGuard` (`frontend/src/app/guards.tsx`).
- **Fields**:

| Field | Type | Validation / Invariant | Origin |
| --- | --- | --- | --- |
| `status` | `"loading" \| "authenticated" \| "unauthenticated"` | When `"loading"`, render neutral `"Checking your session..."` with zero shell/conversation data. When `"unauthenticated"`, redirect to `/login` (`replace`). | `001` `auth-store.ts` |
| `user.id` | `string` (UUID) | Non-empty authenticated user identifier. | `001` `UserProfile` |
| `user.display_name` | `string` | Authoritative persisted display name (`1–50` Unicode code points, trimmed outer spaces, consecutive internal spaces preserved visually via `whitespace-pre` + truncated cleanly). | `001` `INV-1`, `FR-017`, `FR-018` |
| `user.username` | `string` | Immutable unique username (`3–30` chars `[A-Za-z0-9_-]`), original letter casing preserved, displayed prefixed with `"@"`. | `001` `INV-2`, `FR-017` |

- **Relationships**:
  - One active `Signed-In Shell Context` gates access to the entire `AppShell` and owns the `Sign out` and `Account settings` header controls.
  - Updates to `user.display_name` in `SettingsPage` (`001`) immediately propagate to `useAuthStore` and `CURRENT_USER_QUERY_KEY` so returning to `/` reflects the updated name without reload (`FR-019`).
- **State transitions**:
  - `loading -> authenticated` (valid refresh/session hydration)
  - `loading -> unauthenticated` (no token or invalid/expired/revoked session)
  - `authenticated -> unauthenticated` (header Sign out, sibling-tab `BroadcastChannel("rtc_auth")` / `storage` sign-out, `pageshow` `bfcache` check failure, or 401 expiry) — immediately unmounts `AppShell` and discards all transient shell state.

---

## 2. Conversation Summary (Integration Seam Item)

Minimal read-only item representing one entry in the sidebar / mobile conversation list (`FR-015`, `FR-016`, `INV-5`). For real production users in Sprint 1, the list is strictly empty (`[]`); real persisted conversations replace the seam starting in `003-direct-messages-and-text-core`.

- **Source**: `useConversations()` (`frontend/src/features/shell/conversation-data.tsx`).
- **Fields**:

| Field | Type | Validation / Invariant | Notes |
| --- | --- | --- | --- |
| `id` | `string` | Required, non-empty string (`id.trim().length > 0`). Unique within the returned list. Encoded via `encodeURIComponent(id)` when placed in URL paths. | Never exposed or fabricated in production (`[]`). |
| `title` | `string` | Required, non-empty string (`title.trim().length > 0`). Truncated visually with ellipsis (`truncate`) without horizontal overflow at any width `>= 320px`. | Shown in sidebar row and active conversation header `<h1>`. |

- **Validation rules (E2E seam boundary only)**:
  - When `import.meta.env.VITE_ENABLE_SHELL_TEST_SEAM === "true"`, entries read from `window.__RTC_SHELL_TEST_CONVERSATIONS__` are filtered to valid plain objects with non-empty string `id` and `title` (non-array or malformed values safely normalize to `[]`, and duplicate `id`s deduplicate keeping the first entry).
  - In production builds (`VITE_ENABLE_SHELL_TEST_SEAM !== "true"`), the list is always the frozen empty array `[]`.
- **Relationships**:
  - Zero or more `ConversationSummary` items belong to the viewer's conversation list (`conversationCount = conversations.length`).
  - At most one item matches `ShellNavigationState.selectedConversationId` at any time.
- **Out-of-scope fields (explicitly absent in `002`)**: no message preview, no timestamp, no unread count badge, no conversation type filter (`dm` / `group`), no avatars, no online status (`003`, `004`, `010`, Constitution Principle I).

---

## 3. Shell Navigation State

Transient UI and URL-synchronized state governing split vs. single-pane rendering, one-step Back navigation, unavailable-conversation feedback, and focus restoration (`INV-2`, `INV-3`, `INV-6`, `FR-003`–`FR-011`, `FR-021`, `FR-022`).

- **Fields**:

| Field | Type | Derived / Source | Invariant / Purpose |
| --- | --- | --- | --- |
| `requestedConversationId` | `string \| null` | `useParams().conversationId ?? null` | Raw decoded ID requested by the current route (`/conversations/:conversationId`). |
| `activeConversation` | `ConversationSummary \| null` | `conversations.find((c) => c.id === requestedConversationId) ?? null` | Authoritative active item. Non-null iff `requestedConversationId` exists in `conversations`. |
| `viewportMode` | `"desktop" \| "mobile"` | `useViewportMode()` (`>= 768px` → `"desktop"`, `< 768px` → `"mobile"`) | Controls simultaneous split view vs. single-pane WhatsApp-style view (`R-01`). |
| `fromList` | `boolean` | `Boolean((location.state as ShellLocationState \| null)?.fromList)` | `true` iff current conversation entry originated from the in-app unselected list (`/`). Preserved when replacing `A -> B`. |
| `showUnavailableNotice` | `boolean` | Local React state initialized/updated from `location.state?.unavailableConversation === true` | Drives dismissible neutral `<Alert variant="info">`: `"That conversation is not available."`. Cleared on dismiss or when a valid conversation is selected. |
| `pendingRestoreConversationId` | `string \| null` | `useRef<string \| null>(null)` in `AppShell` | Tracks conversation ID to restore keyboard focus to upon returning to the mobile conversation list via on-screen `←` Back or `Escape` on mobile. Populated only when `viewportMode === "mobile"` and cleared when `viewportMode === "desktop"` with `activeConversation === null`. |

- **Derived UI view state (deterministic)**:

| Condition | Rendered Layout | Active `<main>` | `<h1>` |
| --- | --- | --- | --- |
| `viewportMode === "desktop" && conversations.length === 0` | Split: sidebar empty (`<h2>No conversations yet</h2>`) + right empty state | Right panel | `"Start a conversation"` |
| `viewportMode === "desktop" && conversations.length > 0 && activeConversation === null` | Split: sidebar list + right unselected empty state | Right panel | `"Select a conversation"` |
| `viewportMode === "desktop" && activeConversation !== null` | Split: sidebar list (`aria-current="page"`) + right active panel (no Back control) | Right panel | `activeConversation.title` |
| `viewportMode === "mobile" && activeConversation === null && conversations.length === 0` | Single-pane list (header + empty state) | List view | `"No conversations yet"` |
| `viewportMode === "mobile" && activeConversation === null && conversations.length > 0` | Single-pane list (header + `<h1>Conversations</h1>` + list) | List view | `"Conversations"` |
| `viewportMode === "mobile" && activeConversation !== null` | Single-pane active conversation (`←` Back + title + panel body; list unmounted) | Active panel | `activeConversation.title` (focused on open) |

- **State transitions**:

```text
Unselected (/)
  -- select(id) --> Active (/conversations/:id, push, fromList=true)
Active (/conversations/A, fromList=F)
  -- select(A)  --> no-op (no navigation, no flicker)
  -- select(B)  --> Active (/conversations/B, replace, fromList=F)
  -- back / Escape (outside input) [fromList == true]  --> navigate(-1) -> Unselected (/)
  -- back / Escape (outside input) [fromList == false] --> navigate("/", replace) -> Unselected (/)
  -- unavailable / removed id --> navigate("/", replace, state={ unavailableConversation: true })
                                  -> Unselected (/) with showUnavailableNotice=true
  -- Account settings -> /settings -> "Back to app" --> Unselected (/)
  -- resize desktop <-> mobile --> viewportMode toggles; activeConversation preserved identically
  -- sign out (any tab) --> AuthGuard redirects to /login (replace); shell unmounts & resets transient state
```

- **Note on `location.state` clearing**: When `showUnavailableNotice` latches `true` from `location.state?.unavailableConversation`, `AppShell` immediately replaces the route state with `null` (`navigate("/", { replace: true, state: null })`, guarded per occurrence via a `location.key`-keyed `useRef` for React 19 `StrictMode` and reset whenever `location.state?.unavailableConversation` clears so repeated unavailable redirects after dismissal re-display the notice), preventing a later manual reload of `/` from re-displaying a dismissed notice.
- **Note on unavailability validation**: `requestedConversationId !== null && activeConversation === null` triggers the redirect inside `useEffect` (never synchronously during render) and renders zero conversation content or private details while redirecting.

---

## 4. Storage & Backend Impact

- **Database tables / migrations**: None.
- **Local storage / session storage**: Zero new keys introduced (`001`'s `rtc_refresh_token` remains the sole persisted key).
- **Network requests**: Zero new REST or WebSocket requests. `useLogout()` (`POST /api/v1/auth/logout`) and existing auth hydration/profile queries from `001` are reused verbatim.
