# Contract: Frontend UI Routes & Auth Guard Matrix (`001-accounts-and-sessions`)

**Date**: 2026-12-22  
**Router**: `react-router-dom` v7 (`BrowserRouter`)  
**Language**: 100% English UI copy (`A-010`, `FR-032`, Constitution Principle II)  
**Accessibility**: WCAG 2.2 AA (`FR-032`, `SC-010`)  
**Static hosting**: Render Static Site with SPA fallback rewrite `/* -> /index.html` and `Referrer-Policy: no-referrer`.

---

## Route & Access Guard Matrix

| Path | Screen / View | Guard | Unauthenticated Visitor | Signed-In User | Spec Coverage |
| --- | --- | --- | --- | --- | --- |
| `/register` | Create account form | `GuestOnlyGuard` | Render form | Redirect → `/` (`replace`) | `US-01`, `FR-001`–`FR-008`, `FR-031` |
| `/login` | Sign-in form | `GuestOnlyGuard` | Render form | Redirect → `/` (`replace`) | `US-02`, `FR-011`–`FR-015`, `FR-031` |
| `/forgot-password` | Password recovery request form | **Unguarded** (shared) | Render form | **Render form** (Clarification 2026-12-22) | `US-05`, `FR-023`–`FR-026` |
| `/reset-password` | Token validation → choose new password OR invalid/expired link screen | **Unguarded** (shared) | Render flow | **Render flow**; on success revokes all sessions, clears state, redirects → `/login` with confirmation banner | `US-05`, `FR-026`–`FR-029`, `A-004` |
| `/` | Minimal authenticated main view (`INV-10`) | `AuthGuard` | Render zero private data; redirect → `/login` (`replace`) | Render empty state, display name, username, link to `/settings`, sign-out button | `US-01`, `US-02`, `US-03`, `INV-10`, `INV-11`, `FR-031` |
| `/settings` | Account settings (edit display name; read-only username & email; sign-out) | `AuthGuard` | Render zero private data; redirect → `/login` (`replace`) | Render settings form & sign-out | `US-04`, `US-03`, `FR-016`–`FR-022`, `INV-11` |
| `*` | Unknown path fallback | Redirect | Redirect → `/login` (`replace`) | Redirect → `/` (`replace`) | `INV-11` |

---

## Auth Hydration & Protected-View Enforcement

1. **Initial app boot (`AuthBootstrap`)**:
   - While checking `localStorage.getItem("rtc_refresh_token")`:
     - If absent → immediately mark auth status `unauthenticated` (no API round-trip, zero flash of protected content).
     - If present → acquire Web Lock (`rtc_auth_refresh`), call `POST /api/v1/auth/refresh`, store Access JWT in Zustand memory, store rotated Refresh Token in `localStorage`, populate user in Zustand/TanStack Query cache, mark `authenticated`. On `401` → wipe `localStorage`, mark `unauthenticated`. On `409 refresh_in_progress` → retry once after reading latest `localStorage` token.
   - Protected routes render a neutral accessible loading state (never private cached content) until hydration settles.
2. **Sign-out (`FR-016`, `FR-017`, `INV-11`)**:
   - Calls `POST /api/v1/auth/logout` with current Access JWT and `{ refresh_token }` (best-effort).
   - Removes `rtc_refresh_token` from `localStorage`.
   - Clears Zustand auth state and calls `queryClient.clear()`.
   - Posts `{ type: "signed_out" }` on `BroadcastChannel("rtc_auth")`.
   - Navigates to `/login` with `{ replace: true }`.
3. **Multi-tab synchronization (`A-009`)**:
   - Listening tabs receiving `signed_out` via `BroadcastChannel` (or `storage` event removal of `rtc_refresh_token`) immediately wipe in-memory Access JWT + `queryClient.clear()` and redirect protected routes to `/login` (`replace: true`).
   - Listening tabs receiving `token_rotated` update state smoothly without losing focus.
4. **Browser Back button / `bfcache` (`AC-3.2`, `FR-017`)**:
   - On `window` `pageshow` event where `event.persisted === true`, re-verify auth status immediately; if `unauthenticated`, clear state and redirect to `/login` (`replace: true`).
5. **Password reset token URL hygiene (`R-06`, `FR-033`)**:
   - `/reset-password` MUST capture `?token=` synchronously on initial render (e.g., via a `useState` lazy initializer or `useRef` guard) **before** calling `window.history.replaceState(null, "", "/reset-password")` inside an effect, so React 19 `StrictMode` double-mount in development cannot wipe the token and trigger a false invalid/expired link screen. It then validates the captured token via `POST /api/v1/auth/password-recovery/validate` (JSON body).
   - A manual full-page reload after `?token=` has been stripped clears the in-memory token and requires re-clicking the recovery link from the email.
   - If the token is missing, malformed, expired, used, or superseded, displays the clear invalid/expired state with a prominent link/button back to `/forgot-password` (`"Request a new recovery link"`).

---

## Screen Contracts & Exact UX Behaviors

- **`/register`**:
  - Fields: `Display name`, `Username`, `Email address`, `Password` (with accessible show/hide toggle).
  - Live/submit inline validation mirroring `INV-1`–`INV-4` (using code-point length `Array.from(value).length`). Displays **all** failing rules simultaneously per field (`Edge Cases`).
  - Links: `"Already have an account? Sign in"` (`/login`).
- **`/login`**:
  - Fields: `Username or email`, `Password` (with accessible show/hide toggle).
  - Client check prevents submitting blank identifier or password with inline prompt (`AC-2.3`, `FR-015`).
  - Displays optional neutral success banner when arriving from completed password reset (`"Your password has been updated. Please sign in with your new password."`).
  - Neutral invalid-credentials error banner (`"Invalid username, email, or password."`).
  - Links: `"Forgot password?"` (`/forgot-password`), `"Create an account"` (`/register`).
- **`/forgot-password`**:
  - Field: `Email address`. Empty/malformed input shows inline format error (`FR-023`).
  - Submitting well-formed email shows identical neutral confirmation (`"If an account exists for that email address, we have sent a password recovery link. Please check your inbox."`) regardless of account existence (`FR-025`).
  - Links: `"Back to sign in"` (`/login`) when unauthenticated; `"Back to app"` (`/`) when signed in.
- **`/reset-password`**:
  - Valid token state: fields `New password` and `Confirm new password` (both with accessible show/hide toggle). Mismatch or weak password shows clear inline explanation without burning the link (`AC-5.3`).
  - Invalid/expired/used/superseded/missing state: clear rejection heading + `"Request a new recovery link"` action targeting `/forgot-password`.
- **`/` (Minimal Authenticated Main View — `INV-10`, `002` Integration Seam)**:
  - Header/bar showing user's current `display_name`, `@username` (original casing), link/button to `Account settings` (`/settings`), and `Sign out` button.
  - Calm empty state explaining no conversations are present yet (structured as a clean container component ready to drop into `002-responsive-app-shell` split layout).
- **`/settings`**:
  - Editable `Display name` field (auto-trims on save, preserves internal spaces, 1–50 code points, inline errors on invalid input leaving displayed persisted name unchanged).
  - Read-only `Username` field (original casing preserved) with concise helper note (`"Your unique username cannot be changed."`).
  - Read-only `Email address` field (original registration casing preserved, Clarification 2026-12-22).
  - Explicit `Save changes` button + inline saved confirmation announcement (`role="status"`).
  - `Sign out` action and link `"Back to app"` (`/`).

---

## WCAG 2.2 AA Requirements (`FR-032`, `SC-010`)

- Every input has a programmatic `<label htmlFor="...">`, explicit `autoComplete` attribute (`name`, `username`, `email`, `new-password`, `current-password`), `aria-invalid`, and `aria-describedby` referencing its inline error element.
- Visible keyboard focus ring on all interactive controls (`focus-visible:ring-2`).
- Primary buttons and touch targets minimum `44px` height/width on touch viewports.
- Color contrast `>= 4.5:1` for text and `>= 3:1` for input borders/focus indicators.
- Form-level error/neutral alerts use `role="alert"`; save confirmations use `role="status"` / `aria-live="polite"`.
- Full keyboard navigation (`Tab`, `Shift+Tab`, `Enter` submits forms) with proper `<main>` landmark and single `<h1>` per screen.
