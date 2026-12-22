# Feature Specification: Accounts and Sessions

**Feature Branch**: `001-accounts-and-sessions`  
**Created**: 2026-12-22  
**Status**: Draft  
**Input**: User stories `US-01` through `US-05` (13 SP) from `docs/user-stories/01-accounts-and-identity.md` for RealTimeChat Sprint 1 (`001-accounts-and-sessions`), governed by `.specify/memory/constitution.md` (v1.1.0).

---

## Clarifications

### Session 2026-12-22

- Q: Should an active device session remain valid indefinitely until explicit sign-out or password reset, or should it expire automatically after a period of inactivity? → A: Sliding inactivity expiration (exact idle duration set during `/speckit-plan`), keeping active users signed in across visits while expiring abandoned devices automatically.
- Q: Should whitespace characters count as the required symbol in a password, and should the 8 to 128 character limit count Unicode characters (code points) rather than raw bytes? → A: Require at least 1 visible non-whitespace symbol (whitespace is allowed and preserved verbatim without trimming, but does not satisfy the symbol requirement) and count the 8 to 128 length limit in Unicode characters (code points).
- Q: When a visitor registers a new account and is signed in automatically, should the system send only the welcome email or both the welcome email and a new sign-in alert email? → A: Send only the welcome email on registration; send the new sign-in alert email only on subsequent explicit sign-ins (`US-02`).
- Q: When a user resets their password through a valid recovery link, should reusing their current password be rejected or allowed? → A: Allow reusing the current password without checking against it; resetting still permanently consumes the recovery link, revokes all active sessions across all devices, and sends the non-blocking password-change confirmation email without disclosing prior password equality (the old password stops working whenever the new password differs).
- Q: Which character rules should apply inside display names beyond trimming leading and trailing whitespace? → A: Allow Unicode letters, numbers, punctuation, spaces, and standard keyboard emojis; reject line breaks and invisible/non-printing control characters; do not collapse internal spaces beyond trimming leading and trailing whitespace.
- Q: What should happen when a user who is already signed in opens a valid password recovery link (or visits the password recovery request screen)? → A: Allow opening the valid recovery link and completing the reset (and accessing the recovery request flow) even while signed in, revoking all active sessions including the current one and directing to the sign-in screen; redirect signed-in users away only from sign-in and registration screens.
- Q: Should registration disallow a small set of reserved usernames (such as `admin`, `system`, `support`, or `realtimechat`) to prevent impersonation or future route conflicts, or allow any valid username? → A: Reject a small case-insensitive list of reserved usernames with a clear inline message stating the username is reserved (exact list deferred to `/speckit-plan`).
- Q: Should account settings also show the user's registered email address as read-only (and if stored/displayed, should it be lowercased automatically)? → A: Display the registered email address as read-only in account settings alongside display name and read-only username, preserving the original letter casing entered at registration for display while keeping uniqueness checks and lookups strictly case-insensitive.

---

## User Scenarios & Testing

Stories are ordered by criticality (`P1` critical MVP access lifecycle, `P2` important account recovery, `P3` complementary profile customization). Each story maps verbatim in scope to its upstream story ID (`US-01`–`US-05`) and can be verified independently.

### User Story 1 - Register a new personal account (Priority: P1)

*Source: `US-01` · 3 SP · Dependencies: None*

As a new visitor, I want to register a permanent personal account with my display name, unique username, email address, and password, so that I can identify myself reliably and keep my conversations saved.

**Why this priority**: Account creation is the entry point to RealTimeChat; no signed-in experience, identity rule, or future messaging capability can exist without permanent personal accounts.

**Independent Test**: Open the registration screen as an unauthenticated visitor, submit valid details, verify the account is created permanently and the user lands signed in on the minimal authenticated main view with a helpful empty state (and receives a non-blocking welcome email), then verify duplicate and invalid submissions are rejected with clear inline field-specific messages.

**Acceptance Scenarios**:

1. **AC-1.1 (Successful registration):** **Given** a visitor is on the registration screen, **When** they enter a display name of 1 to 50 characters after trimming leading and trailing spaces (allowing Unicode letters, numbers, punctuation, spaces, and standard keyboard emojis, with no line breaks or invisible/non-printing control characters — see `INV-1`), a unique username of 3 to 30 characters containing only ASCII letters (`a-z`, `A-Z`), digits (`0-9`), underscores (`_`), or hyphens (`-`) with no spaces, a unique properly formatted email address, and a password satisfying the password policy (8 to 128 Unicode characters, no trimming, containing at least one uppercase ASCII letter, one lowercase ASCII letter, one digit, and one visible non-whitespace symbol — see `INV-4` and `A-001`), and they confirm registration, **Then** the account is created permanently, the user is signed in immediately to the authenticated main view showing a helpful empty state (`INV-10`), and only the welcome email is dispatched (no new sign-in alert email is sent for initial registration) without blocking or delaying access (`INV-8`).
2. **AC-1.2 (Duplicate username rejected regardless of letter casing):** **Given** an account already exists with the username `"alex_rivera"`, **When** a visitor tries to register with the username `"Alex_Rivera"`, **Then** registration is declined and a clear error message explains that the username is already taken.
3. **AC-1.3 (Duplicate email address rejected regardless of letter casing):** **Given** an account already exists with the email address `"alex@example.com"`, **When** a visitor tries to register with `"Alex@Example.com"`, **Then** registration is declined and a clear error message explains that the email address is already registered.
4. **AC-1.4 (Invalid field formats, lengths, or reserved usernames rejected):** **Given** a visitor is on the registration screen, **When** they submit an empty or whitespace-only display name, a display name longer than 50 characters after trimming, a username shorter than 3 or longer than 30 characters, a username containing spaces or disallowed symbols, a reserved username (case-insensitively — see `INV-2`), a malformed email address, or a password violating length or character-class rules (`INV-4`), **Then** registration is declined and a clear inline message explains exactly which field needs to be corrected.

---

### User Story 2 - Sign in to an existing account (Priority: P1)

*Source: `US-02` · 2 SP · Dependencies: `US-01`*

As a registered user, I want to sign in with my credentials and stay signed in across visits, so that I can access my conversations effortlessly without re-entering my password every time.

**Why this priority**: Returning users must be able to authenticate securely with either their username or email address and remain signed in across visits without exposing account existence to failed attempts.

**Independent Test**: Register an account, sign out, sign back in using the registered username in mixed casing and then using the email address in mixed casing, reload and reopen the application to confirm the session persists, and verify wrong credentials, unregistered identifiers, and blank fields produce safe, clear responses.

**Acceptance Scenarios**:

1. **AC-2.1 (Successful sign-in and persistent session):** **Given** a registered user is on the sign-in screen, **When** they enter their registered username or email address (regardless of letter casing) and their matching password, **Then** they are signed in and taken to the main view with their existing conversations and settings intact (in this iteration, the minimal authenticated landing view per `INV-10` and `A-002`), closing and reopening the application later keeps them signed in until they explicitly sign out, reset their password, or the session expires due to inactivity (`INV-6`, `A-013`), and a new sign-in alert email is dispatched on this explicit sign-in without blocking access (`INV-8`).
2. **AC-2.2 (Incorrect credentials handled safely):** **Given** a visitor is on the sign-in screen, **When** they submit a wrong password or an unregistered username or email address, **Then** sign-in is declined and a clear, neutral error message states that the credentials are invalid without revealing whether the account exists (`INV-5`).
3. **AC-2.3 (Missing required fields):** **Given** a visitor is on the sign-in screen, **When** they attempt to sign in with either the identifier or the password field blank, **Then** sign-in is prevented and a clear message prompts them to complete both fields.

---

### User Story 3 - Sign out of an account (Priority: P1)

*Source: `US-03` · 1 SP · Dependencies: `US-02`*

As a signed-in user, I want to sign out cleanly, so that nobody else using this device or window can read or send messages as me.

**Why this priority**: Clean per-device session termination is essential for account privacy on shared devices and completes the minimum viable authentication lifecycle alongside registration and sign-in.

**Independent Test**: Sign in on two separate devices or independent browser sessions (Device A and Device B), sign out on Device A, verify Device A immediately returns to sign-in and cannot expose protected views via browser Back or direct URL while Device B remains signed in, then sign back in on Device A and confirm saved account data remains intact.

**Acceptance Scenarios**:

1. **AC-3.1 (Clean sign-out returns to sign-in screen):** **Given** a user is signed in to RealTimeChat on a device or window, **When** they choose the sign-out option, **Then** their session ends immediately on that device or window only (`INV-6`) and they are returned to the sign-in screen while sessions on other devices remain active.
2. **AC-3.2 (Protected views remain inaccessible after signing out):** **Given** a user has just signed out on a device or window, **When** someone tries to reopen a previous protected view directly or navigate back using the browser Back button in that window, **Then** no messages, contacts, group details, or private account data are shown and the person is directed to sign in again (`INV-6`, `INV-11`).
3. **AC-3.3 (Saved history remains untouched):** **Given** a user signs out of their account, **When** they sign back in later on the same or another device, **Then** all of their conversations, settings, blocked list, and visible message history (and, in this iteration, their saved account profile and display name per `A-002`) remain completely intact.

---

### User Story 4 - Recover a forgotten password via email (Priority: P2)

*Source: `US-05` · 5 SP · Dependencies: `US-01`, `US-02`*

As a registered user who forgot my password, I want to reset it through my registered email address, so that I can regain full access to my account and conversation history.

**Why this priority**: Password recovery prevents permanent account lockout while enforcing strict single-use link expiration, anti-enumeration neutrality, and full session revocation on credential change.

**Independent Test**: Request recovery for a registered email and an unregistered email confirming identical neutral notices; open the delivered link, verify weak or mismatched passwords are rejected without consuming the link, submit a valid new password confirming the old password stops working (when the new password differs), all active sessions across devices are revoked, and a password-change confirmation email is sent; verify expired, already-used, and superseded links are rejected with a direct option to request a new link.

**Acceptance Scenarios**:

1. **AC-5.1 (Requesting recovery with a registered email):** **Given** a user is on the password recovery screen, **When** they submit their registered email address (regardless of letter casing), **Then** a password reset message containing a single-use recovery link valid for 30 minutes is sent to that email address, any prior unused recovery links for that account are immediately invalidated (`INV-7`), and a clear confirmation tells them to check their inbox.
2. **AC-5.2 (Setting a new valid password restores access):** **Given** a user opens a valid password recovery link from their email, **When** they enter and confirm a new password satisfying the password policy (`INV-4`), **Then** their password is updated (reusing the current password is allowed without disclosing prior equality), the recovery link is permanently consumed, the old password stops working whenever the new password differs, all active sessions across all devices are revoked immediately (`INV-6`), a password-change confirmation email is dispatched without blocking completion (`INV-8`), and the user can sign in using the new password with all existing conversations, groups, and settings intact (`A-002`).
3. **AC-5.3 (Weak new password or mismatched confirmation rejected):** **Given** a user is on the choose-new-password screen, **When** they enter a password violating length or character-class rules (`INV-4`) or a confirmation that does not match verbatim, **Then** the update is rejected with a clear explanation of what needs to be fixed, and the valid recovery link remains usable until it expires, is superseded, or succeeds.
4. **AC-5.4 (Unregistered email handled neutrally):** **Given** a visitor is on the password recovery screen, **When** they submit a properly formatted email address that is not registered, **Then** the screen displays the exact same neutral confirmation message shown for a registered email without revealing whether an account exists for that address (`INV-5`).
5. **AC-5.5 (Expired, already-used, or superseded recovery link rejected):** **Given** a user tries to open or submit a recovery link that has expired (30 minutes or more since issuance), was already used, or was superseded by a newer recovery request for the same account, **When** they open the link, **Then** the application rejects it with a clear message and offers a straightforward option to request a new recovery link (`INV-7`).

---

### User Story 5 - Edit display name (Priority: P3)

*Source: `US-04` · 2 SP · Dependencies: `US-02`*

As a signed-in user, I want to update my display name from my account settings, so that other people see the name I prefer while my unique username continues to identify me.

**Why this priority**: Updating a display name enhances personal expression without blocking access or account recovery, and it establishes the single authoritative display-identity contract consumed by downstream conversation specs.

**Independent Test**: Sign in, open account settings, save `"  Alex Rivera  "` confirming it trims to `"Alex Rivera"` and persists across reloads while the unique username stays unchanged, then attempt empty, whitespace-only, and 51-character values confirming each is rejected without altering `"Alex Rivera"`.

**Acceptance Scenarios**:

1. **AC-4.1 (Updating display name reflects everywhere):** **Given** a user is signed in with display name `"Alex R."` and username `"alex_rivera"`, **When** they open account settings, change their display name to `"Alex Rivera"`, and save, **Then** their new display name `"Alex Rivera"` becomes the single authoritative visible name reflected consistently in their own profile, direct message headers for other users, unified sidebars, group member lists, and message sender labels (in this iteration, immediately visible across account settings and the authenticated landing view, and propagated to conversation surfaces as delivered in `002`–`008` per `A-002`), while their unique username remains `"alex_rivera"` (`INV-1`, `INV-2`).
2. **AC-4.2 (Invalid display names rejected):** **Given** a user is editing their display name in settings, **When** they try to save an empty or whitespace-only display name, or a name exceeding 50 characters after trimming, **Then** the change is rejected, a clear message explains that the display name must be between 1 and 50 characters, and the previous valid display name remains unchanged (`INV-1`).
3. **AC-4.3 (Leading and trailing spaces trimmed automatically):** **Given** a user enters `"  Alex Rivera  "` as their new display name, **When** they save the change, **Then** the saved display name becomes `"Alex Rivera"` (`INV-1`).

---

### Edge Cases

- **Concurrent duplicate registration:** Two visitors attempt to register simultaneously with the same username or the same email address differing only in letter casing (for example, `"alex_rivera"` and `"Alex_Rivera"`, or `"alex@example.com"` and `"Alex@Example.com"`). Strictly one registration succeeds; the other is rejected with the corresponding duplicate-field error and creates no partial account record.
- **Display name boundaries, characters, and whitespace handling:**
  - `""` or whitespace-only (e.g., `"   "` or `"\t  "`) trims to length 0 and is rejected on both registration and profile editing.
  - Exact length 1 (e.g., `"A"`) and exact length 50 succeed.
  - Padded value whose trimmed length is 50 (e.g., 2 leading spaces + 50 characters + 2 trailing spaces) trims first and succeeds as the 50-character value.
  - Trimmed length 51 (51 non-padded characters) is rejected without modifying any existing display name.
  - Unicode letters, numbers, punctuation, internal spaces, and standard keyboard emojis (e.g., `"Sofía Méndez"`, `"Alex 👋"`) are accepted, and consecutive internal spaces (e.g., `"Alex  Rivera"`) are preserved as typed rather than collapsed.
  - Line breaks (e.g., `"Alex\nRivera"`) and invisible/non-printing control characters (e.g., zero-width spaces or tab/control codes inside the name) are rejected with a clear inline error.
- **Username boundaries, characters, reserved names, and casing:**
  - Length 2 and length 31 are rejected; exact lengths 3 and 30 succeed.
  - Usernames containing spaces (including leading or trailing spaces), periods (`.`), `@` symbols, or accented/non-ASCII characters (e.g., `"álvaro"`) are rejected with an inline explanation of allowed characters (`a-z`, `A-Z`, `0-9`, `_`, `-`).
  - Reserved usernames (e.g., `"admin"`, `"Admin"`, `"system"`, `"support"`, `"realtimechat"`) are rejected case-insensitively with a clear inline message stating the username is reserved (exact list deferred to `/speckit-plan`).
  - Original casing is preserved for display (e.g., registering `"Alex_Rivera"` stores and displays `"Alex_Rivera"`), while uniqueness checks and sign-in lookup remain strictly case-insensitive.
- **Password boundaries, complexity, and whitespace preservation:**
  - Length 7 and length 129 Unicode characters (code points) are rejected; exact lengths 8 and 128 succeed when all four character classes are present.
  - Passwords missing any required class (no uppercase ASCII letter, no lowercase ASCII letter, no digit, or no visible non-whitespace symbol) are rejected on registration and password reset with clear feedback indicating which rule failed.
  - Whitespace alone never satisfies the symbol requirement: e.g., `"Abcdefg1 "` (length 9, only a trailing space outside letters/digits) is rejected; `"Abcdefg1! "` (length 10, containing `"!"` plus a trailing space) is accepted and preserves the trailing space verbatim.
  - Leading and trailing spaces in passwords are never trimmed: e.g., `" Str0ng!a"` (length 9) is stored and matched verbatim with its leading space, and signing in with `"Str0ng!a"` fails.
  - Confirmation mismatch during password reset rejects the update without consuming the recovery link.
  - Resetting to the exact current password is accepted without disclosing prior equality; the link is still permanently consumed, all active sessions across all devices are revoked immediately, and the password-change confirmation email is sent.
- **Multiple invalid fields on registration:** Submitting multiple invalid or duplicate fields simultaneously surfaces clear inline feedback identifying each affected field without creating an account.
- **Password recovery link lifecycle edge cases:**
  - A link accessed at or after 30 minutes from issuance is rejected as expired with a direct option to request a new link.
  - Reopening an already-used link is rejected with a clear message and a direct option to request a new link.
  - Requesting a second recovery link while the first is still unused immediately invalidates the first link; only the most recent unexpired link works.
  - Opening a malformed or unrecognized recovery link produces the same clear rejection and request-new-link option without leaking account existence.
  - Concurrent password reset submissions using the same valid link: strictly one submission succeeds and consumes the link; the other is rejected as already used (`INV-7`).
  - Submitting a syntactically empty or malformed email address on the recovery form shows an inline format error; submitting any well-formed unregistered email shows the exact same neutral confirmation as a registered email.
- **Protected-view access after sign-out or password reset:**
  - Clicking the browser Back button or navigating directly to a protected view URL immediately after sign-out displays zero cached private UI or account data and redirects to the sign-in screen.
  - If multiple tabs share the same signed-in session on one device and the user signs out in one tab, reloading or attempting any protected action in the other tab denies access and directs to sign in without exposing protected data.
  - Navigating directly to a protected view while never signed in redirects to the sign-in screen.
  - Navigating to sign-in or registration while already signed in redirects to the authenticated main view.
  - Navigating to the password recovery request screen or opening a valid password recovery link while already signed in is permitted without a dead-end redirect; completing the reset revokes all active sessions (including the current one) and directs the user to the sign-in screen.
- **Multi-device session isolation, inactivity expiration, and global reset revocation:**
  - Signing out on Device A immediately terminates only Device A's session while Device B stays signed in and usable.
  - If Device A remains inactive beyond the configured sliding inactivity window (`INV-6`, `A-013`), Device A's session expires automatically and redirects to sign-in with zero private data exposed, while Device B (if active) remains signed in.
  - Completing a password reset immediately terminates active sessions on **both** Device A and Device B (and every other device), requiring fresh sign-in with the new password.
- **Non-blocking transactional email degradation:** Registration dispatches only the welcome email (not a new sign-in alert email), explicit sign-in (`US-02`) dispatches only the new sign-in alert email, and password reset completion dispatches the password-change confirmation email. If delivery of any of these three notifications experiences latency or fails, the primary user action still completes immediately and permanently without rolling back or showing a failure to the user. If delivery of a password recovery email experiences latency or failure, the user-facing confirmation message remains neutral so account existence is never leaked.
- **Rate-limiting boundary:** Repeated rapid attempts against registration, sign-in, or password recovery trigger temporary throttling with a clear, neutral retry-later notice that does not indicate whether any referenced username or email belongs to an existing account.
- **No-op display name save:** Saving the exact same display name already persisted (or differing only by leading/trailing whitespace that trims to the current value) succeeds cleanly without errors or unintended changes to the username.

---

## Requirements

### Mathematical & Business Invariants

- **INV-1 (Display Name Normalization, Character Rules & Bounds):** For every persisted account display name, `trimmed = trim(input)` MUST satisfy `1 <= code_point_count(trimmed) <= 50`. Trimming is applied prior to length checking, while consecutive internal spaces are preserved as typed (not collapsed). Unicode letters, numbers, punctuation, spaces, and standard keyboard emojis are allowed; line breaks and invisible/non-printing control characters MUST be rejected. Any input failing length or character rules MUST be rejected without modifying the previously stored display name. The persisted `trimmed` display name is the single source of truth for visible user identity across the application while leaving the username unchanged. *Example:* `"  Alex Rivera  "` → `"Alex Rivera"` (accepted); `"Alex  Rivera"` → `"Alex  Rivera"` (accepted); `"Sofía 👋"` (accepted); `"Alex\nRivera"` (rejected); `"   "` → `""` (rejected); 51 non-space characters (rejected).
- **INV-2 (Username Format, Reserved Names, Immutability, Case Preservation & Case-Insensitive Uniqueness):** Every account username MUST satisfy `3 <= length(username) <= 30`, contain only characters from `[A-Za-z0-9_-]` (no spaces, punctuation, or non-ASCII characters), NOT match any reserved username case-insensitively (`lower(username) not in reserved_usernames`; exact list deferred to `/speckit-plan` per `A-014`), remain immutable after creation, preserve its original letter casing for display, and satisfy `lower(u1) != lower(u2)` for any two distinct accounts `u1` and `u2`. Sign-in lookup by username MUST match `lower(submitted_identifier) == lower(stored_username)`. *Example:* `"Alex_Rivera"` is displayed as `"Alex_Rivera"`, blocks subsequent registration of `"alex_rivera"`, and matches `"ALEX_RIVERA"` at sign-in; `"Admin"` is rejected as reserved.
- **INV-3 (Email Format, Case Preservation & Case-Insensitive Uniqueness):** Every account email address MUST conform to a valid standard email address format, preserve the original letter casing entered at registration for display (e.g., in account settings), and satisfy `lower(e1) != lower(e2)` for any two distinct accounts `e1` and `e2`. Sign-in lookup by email and password recovery lookup MUST match `lower(submitted_email) == lower(stored_email)`. *Example:* `"Alex@Example.com"` displays as `"Alex@Example.com"`, blocks subsequent registration of `"alex@example.com"`, and matches `"ALEX@EXAMPLE.COM"` during sign-in or recovery.
- **INV-4 (Password Policy — Owner-Approved Refinement):** Every password created at registration (`US-01`) or password reset (`US-05`) MUST satisfy:
  - `8 <= code_point_count(password) <= 128` (measured in Unicode characters/code points, not raw bytes)
  - No trimming of leading or trailing whitespace (`effective_password = raw_input`)
  - At least 1 uppercase ASCII letter (`A-Z`), at least 1 lowercase ASCII letter (`a-z`), at least 1 digit (`0-9`), and at least 1 visible non-whitespace symbol (a non-whitespace character outside `A-Z`, `a-z`, `0-9`). Whitespace characters are permitted and preserved verbatim, but do NOT satisfy the symbol requirement.
  - Password confirmation on reset MUST satisfy exact equality (`confirmation == password`, untrimmed)
  - Reusing the current password during password reset is permitted without checking against or revealing prior password equality; the previous password stops working whenever the new password differs.
  - Sign-in verification MUST compare the untrimmed submitted password against the stored credential without revealing complexity rules. *Example:* `"Ab1!xyz"` (length 7, rejected); `"Abcdefg1 "` (length 9, only whitespace outside letters/digits, rejected); `"Ab1!wxyz"` (length 8, accepted); `"Ab1!wxyz "` (length 9, accepted and requires trailing space at sign-in); `"abcdefgh1!"` (missing uppercase, rejected).
- **INV-5 (Anti-Enumeration Neutrality):** Responses MUST NOT disclose whether an account exists during sign-in failures, password recovery requests, invalid/expired recovery link rejections, or rate-limit notices:
  - `message(wrong_password) == message(unknown_identifier)` on sign-in.
  - `message(registered_email) == message(unregistered_email)` on password recovery requests.
  - Rate-limit notices MUST be identical regardless of whether the submitted identifier or email exists.
- **INV-6 (Per-Device Session Lifecycle, Sliding Inactivity Expiration & Global Revocation on Password Reset):** Sessions persist across visits using sliding inactivity expiration (exact idle timeout duration deferred to `/speckit-plan` per `A-013`): active regular use keeps the session valid indefinitely, while abandoned devices expire automatically after the inactivity window without affecting active sessions on other devices. Signing out on device `D` MUST revoke only session(s) bound to `D` (`revoked(D) = true`, `revoked(D')` unchanged for all `D' != D`) while preserving all saved account data. Completing a password reset MUST immediately revoke every active session across all devices (`forall s in sessions(account): revoked(s) = true`) and invalidate the previous password whenever the new password differs. After sign-out, inactivity expiration, or global revocation, no protected view or cached private data may be displayed on the affected device (including via browser Back or direct URL navigation).
- **INV-7 (Single-Use, 30-Minute Expiring, Superseding Password Recovery Links):** Every recovery link issued at time `t_issued` has expiration `t_expires = t_issued + 30 minutes`. A link is usable at time `t` if and only if: (a) `t < t_expires`, (b) `used == false`, and (c) it has not been superseded by a newer recovery link for the same account (`link == latest_issued_link(account)`). Issuing a new link for an account sets `superseded = true` for all previously unused links of that account. A valid link transitions to `used = true` only upon successful completion of the password reset (never upon opening the page or submitting an invalid/mismatched password). *Example:* Link 1 issued at `10:00` (expires `10:30`); Link 2 issued at `10:05` immediately invalidates Link 1 and expires at `10:35`.
- **INV-8 (Non-Blocking Transactional Email Notifications):** In addition to the password recovery email (`US-05`), the system MUST dispatch three transactional email notifications: (1) welcome email on successful registration (without also sending a new sign-in alert email for the automatic initial sign-in), (2) new sign-in alert email on each subsequent explicit sign-in (`US-02`), and (3) password-change confirmation email on successful password reset. For these three notifications, `outcome(primary_flow)` is independent of `latency(email)` and `outcome(email)`: slow or failed delivery MUST NEVER block, delay, fail, or roll back registration, sign-in, or password reset.
- **INV-9 (Observable Rate Limiting):** Registration, sign-in, and password recovery MUST limit repeated attempts and respond with a clear, neutral retry-later notice when throttled, preserving `INV-5`. Numeric thresholds and time windows are deferred to `/speckit-plan`.
- **INV-10 (001 vs 002 Post-Login Landing Boundary):** Upon successful registration (`US-01`) or sign-in (`US-02`), the user lands on a minimal authenticated main view presenting a helpful empty state, the user's current display name and unique username, access to account settings (display name editing), and a sign-out control, structured to integrate cleanly into the responsive split shell delivered in `002-responsive-app-shell`.
- **INV-11 (Unauthenticated Protected-View Guard):** Any navigation to a protected view without an active, non-revoked session MUST reveal zero private account data, messages, contacts, or group details and MUST direct the visitor to the sign-in screen.

---

### Functional Requirements

#### Registration (`US-01`)

- **FR-001**: The system MUST allow an unauthenticated visitor to register a permanent personal account by providing a display name, unique username, email address, and password. *(Covers AC-1.1)*
- **FR-002**: The system MUST trim leading and trailing whitespace from the display name (without collapsing internal spaces), allow Unicode letters, numbers, punctuation, spaces, and standard keyboard emojis, reject line breaks and invisible/non-printing control characters, and validate that the trimmed length is between 1 and 50 Unicode characters inclusive, rejecting invalid values with a clear inline error targeting the display name field. *(Covers AC-1.1, AC-1.4, INV-1)*
- **FR-003**: The system MUST validate that the username is 3 to 30 characters long, contains only ASCII letters (`a-z`, `A-Z`), digits (`0-9`), underscores (`_`), or hyphens (`-`) with no spaces or other symbols, does not match any reserved username case-insensitively (rejecting reserved names with a clear inline message stating the username is reserved; exact list deferred to `/speckit-plan`), preserve its original letter casing for display, and prevent changes to the username after account creation. *(Covers AC-1.1, AC-1.4, INV-2)*
- **FR-004**: The system MUST reject any registration whose username matches an existing account's username case-insensitively with a clear inline error explaining that the username is already taken, including under concurrent registration attempts (strictly one succeeds). *(Covers AC-1.2, INV-2)*
- **FR-005**: The system MUST validate that the email address has a valid email format, rejecting malformed addresses with a clear inline error targeting the email field. *(Covers AC-1.1, AC-1.4, INV-3)*
- **FR-006**: The system MUST reject any registration whose email address matches an existing account's email address case-insensitively with a clear inline error explaining that the email address is already registered, including under concurrent registration attempts (strictly one succeeds). *(Covers AC-1.3, INV-3)*
- **FR-007**: The system MUST validate passwords on registration without trimming leading or trailing whitespace, enforcing 8 to 128 Unicode characters (code points) inclusive and at least one uppercase ASCII letter, one lowercase ASCII letter, one digit, and one visible non-whitespace symbol (whitespace is preserved verbatim but does not count as the required symbol), rejecting non-conforming passwords with clear inline feedback identifying which requirement(s) failed. *(Covers AC-1.1, AC-1.4, INV-4)*
- **FR-008**: Upon successful registration, the system MUST persist the new account permanently, sign the user in immediately to the minimal authenticated main view displaying a helpful empty state (`INV-10`), and avoid gating access on email verification. *(Covers AC-1.1, INV-10)*
- **FR-009**: Upon successful registration, the system MUST dispatch only the welcome email notification (not a new sign-in alert email) to the registered address without blocking, delaying, failing, or rolling back account creation or immediate sign-in if email delivery is slow or fails. *(Covers AC-1.1, INV-8)*
- **FR-010**: The system MUST store account credentials securely so plaintext passwords are never readable, logged, or exposed to users. *(Covers AC-1.1, AC-2.1, AC-5.2, Constitution Principle VI)*

#### Sign-in and Session Persistence (`US-02`)

- **FR-011**: The system MUST allow registered users to sign in using either their username or their email address (matched case-insensitively) together with their matching untrimmed password. *(Covers AC-2.1, INV-2, INV-3, INV-4)*
- **FR-012**: Upon successful sign-in, the system MUST create a persistent device session with sliding inactivity expiration (exact idle timeout duration deferred to `/speckit-plan`) that keeps active users signed in across page reloads, tab/window closures, and application revisits until they explicitly sign out, complete a password reset, or remain inactive beyond the expiration window, and direct them to the authenticated main view with their saved data intact. *(Covers AC-2.1, INV-6, INV-10)*
- **FR-013**: Upon successful explicit sign-in (`US-02`), the system MUST dispatch a new sign-in alert email notification to the account's registered email address without blocking, delaying, failing, or rolling back sign-in if email delivery is slow or fails. *(Covers AC-2.1, INV-8)*
- **FR-014**: When sign-in fails due to an unregistered username/email or an incorrect password, the system MUST decline sign-in and display the exact same clear, neutral invalid-credentials message without revealing whether the account exists. *(Covers AC-2.2, INV-5)*
- **FR-015**: When a visitor attempts to sign in with a blank identifier or a blank password, the system MUST prevent submission and display a clear message prompting them to complete both fields. *(Covers AC-2.3)*

#### Sign-out and Protected-View Enforcement (`US-03`)

- **FR-016**: The system MUST provide a clear sign-out action inside the authenticated view that immediately terminates only the session on the current device or window and returns the user to the sign-in screen, leaving active sessions on other devices unaffected. *(Covers AC-3.1, INV-6)*
- **FR-017**: After sign-out, session inactivity expiration, or whenever no active session exists, the system MUST prevent access to all protected views—including via browser Back navigation, direct URLs, or stale tabs sharing the revoked or expired session—displaying no cached private account data, messages, contacts, or group details and redirecting to the sign-in screen. *(Covers AC-3.2, INV-6, INV-11)*
- **FR-018**: Signing out MUST preserve all saved account data (profile, display name, settings, and future conversations, blocked list, and visible message history) completely intact for subsequent sign-ins on the same or any other device. *(Covers AC-3.3, INV-6)*

#### Profile Editing — Display Name (`US-04`)

- **FR-019**: The system MUST allow a signed-in user to view their current display name, unique username, and registered email address (preserving its original registration letter casing) from account settings, edit their display name, and keep both the unique username and email address read-only and unchanged. *(Covers AC-4.1, INV-2, INV-3, INV-10)*
- **FR-020**: When saving a new display name, the system MUST automatically trim leading and trailing whitespace (without collapsing internal spaces) and enforce the allowed character rules (Unicode letters, numbers, punctuation, spaces, and standard keyboard emojis; no line breaks or invisible/non-printing control characters) and a trimmed length between 1 and 50 Unicode characters inclusive. *(Covers AC-4.2, AC-4.3, INV-1)*
- **FR-021**: When a submitted display name is empty, whitespace-only, exceeds 50 Unicode characters after trimming, or contains line breaks or invisible/non-printing control characters, the system MUST reject the update with a clear inline explanation of the rule violated and leave the previous valid display name unchanged. *(Covers AC-4.2, INV-1)*
- **FR-022**: Upon saving a valid display name, the system MUST persist it as the single authoritative visible name for the account so it renders consistently across the user's own profile, direct message headers for other users, unified sidebars, group member lists, and message sender labels (within this iteration, immediately on account settings and the authenticated landing view, and consumed directly by conversation surfaces delivered in `002`–`008`). *(Covers AC-4.1, INV-1)*

#### Password Recovery (`US-05`)

- **FR-023**: The system MUST provide a password recovery request screen accepting an email address; empty or syntactically malformed email inputs MUST display an inline format validation error without initiating a reset. *(Covers AC-5.1, AC-5.4)*
- **FR-024**: When a well-formed registered email address is submitted for password recovery (matched case-insensitively), the system MUST generate a single-use recovery link expiring exactly 30 minutes after issuance, immediately invalidate all prior unused recovery links for that account, and send a recovery email containing that link to the registered address. *(Covers AC-5.1, INV-3, INV-7)*
- **FR-025**: Regardless of whether a well-formed email submitted for password recovery is registered or unregistered, the system MUST display the exact same neutral confirmation message instructing the user to check their inbox, without revealing account existence. *(Covers AC-5.1, AC-5.4, INV-5)*
- **FR-026**: When a user opens a valid, unexpired, unused, and non-superseded recovery link (even if already signed in), the system MUST display a choose-new-password screen requiring both a new password and a password confirmation field; signed-in users MUST also be able to access the password recovery request flow without being redirected away. *(Covers AC-5.2, AC-5.3, INV-7)*
- **FR-027**: When submitting a new password during recovery, the system MUST enforce the exact password policy (`INV-4`, untrimmed 8–128 Unicode characters with uppercase ASCII letter, lowercase ASCII letter, digit, and visible non-whitespace symbol) and exact confirmation match; invalid passwords or mismatches MUST be rejected with clear explanations of what needs to be fixed without consuming the recovery link. *(Covers AC-5.3, INV-4, INV-7)*
- **FR-028**: Upon valid password reset submission, the system MUST permanently update the account password (allowing reuse of the current password without disclosing prior equality), mark the recovery link as used, invalidate the previous password immediately whenever the new password differs, revoke all active sessions across all devices immediately, preserve all existing account data, dispatch a non-blocking password-change confirmation email, and allow the user to sign in with the new password. *(Covers AC-5.2, INV-4, INV-6, INV-7, INV-8)*
- **FR-029**: When a user attempts to open or submit a recovery link that is expired (30 minutes or more since issuance), already used, superseded by a newer request, or unrecognized/malformed, the system MUST reject it with a clear message and offer a direct option to request a new recovery link without leaking account existence. *(Covers AC-5.5, INV-5, INV-7)*

#### Cross-Cutting Safety, Boundary, and Accessibility Requirements

- **FR-030**: The system MUST enforce rate limiting on registration, sign-in, and password recovery requests, returning a clear, neutral retry-later notice when throttled without revealing whether an account exists. *(Covers INV-5, INV-9)*
- **FR-031**: Upon successful registration or sign-in, the system MUST present the minimal authenticated main view containing a helpful empty state, the user's current display name and unique username, access to account settings (display name editing), and a sign-out control; already signed-in users visiting the sign-in or registration screens (and not the password recovery request screen or recovery links) MUST be directed to this main view. *(Covers AC-1.1, AC-2.1, INV-10)*
- **FR-032**: All screens introduced by this specification (registration, sign-in, password recovery request, choose new password, invalid/expired recovery link, minimal authenticated main view, and display name settings) MUST satisfy WCAG 2.2 AA accessibility basics—clear labels, keyboard operability, visible focus indicators, readable contrast, comfortable touch targets, and accessible inline error messages—and MUST be written in English. *(Covers Constitution Principle II)*
- **FR-033**: The system MUST never expose passwords, recovery links, or private session credentials in user-visible error messages or operational logs. *(Covers Constitution Principle VI)*

---

### Key Entities

Conceptual domain entities and relationships only (no storage or implementation structure prescribed):

- **User Account**: Represents a permanent personal identity in RealTimeChat.
  - Attributes: unique immutable identifier; `display_name` (trimmed Unicode string, 1–50 code points, no line breaks or control characters, mutable, single source of visible identity); `username` (3–30 ASCII `[A-Za-z0-9_-]`, non-reserved, original casing preserved, case-insensitively unique, immutable); `email_address` (valid format, original registration casing preserved for display, case-insensitively unique, immutable in this iteration); protected password credential (never readable).
  - Relationships: owns zero or more **Device Sessions**; has zero or more **Password Recovery Links** (at most one active unused link at any moment); triggers **Transactional Email Notifications**; will own conversations, memberships, messages, and blocked-user relationships in later specs (`003`–`009`).
- **Device Session**: Represents an authenticated, persistent session tied to a single device or browser window.
  - Attributes: session status (`active`, `revoked`, or `expired`), creation timestamp (UTC), last-activity timestamp (UTC, refreshed on active use for sliding inactivity expiration), expiration timestamp (UTC), revocation timestamp (UTC, when revoked).
  - Relationships: belongs to exactly one **User Account**. Revoked individually on explicit sign-out (`US-03`), globally across all active sessions of the account upon password reset (`US-05`), or marked `expired` after exceeding the sliding inactivity window (`INV-6`, `A-013`).
- **Password Recovery Link**: Represents a time-limited, single-use authorization issued to reset a forgotten password.
  - Attributes: issuance timestamp (UTC), expiration timestamp (UTC, exactly 30 minutes after issuance), lifecycle state (`active`, `used`, `expired`, or `superseded`).
  - Relationships: belongs to exactly one **User Account**. Issuing a new link transitions any previously `active` link for that account to `superseded`. Completing a reset transitions the `active` link to `used`.
- **Transactional Email Notification**: Represents an outbound informational message sent to a user's registered email address.
  - Types: `password_recovery` (delivers the recovery link), `welcome` (non-blocking, sent on registration only without a sign-in alert), `sign_in_alert` (non-blocking, sent on subsequent explicit sign-ins only), `password_changed` (non-blocking, sent on password reset completion).
  - Relationships: addressed to one **User Account**'s registered email address.

---

## Success Criteria

### Measurable Outcomes

- **SC-001 (Validation & uniqueness integrity):** 100% of invalid format, length, password-complexity, confirmation-mismatch, or case-insensitive duplicate attempts across registration, display name editing, and password reset—including simultaneous duplicate registrations—are rejected with field-specific inline feedback without creating or mutating account records.
- **SC-002 (Zero account enumeration leakage):** 0% of sign-in errors (`US-02`), password recovery requests (`US-05`), invalid/expired recovery link notices (`US-05`), and rate-limit responses disclose whether an account exists (100% identical neutral wording for registered and unregistered inputs).
- **SC-003 (Session persistence & post-logout protection):** 100% of active authenticated sessions persist across page reloads, closures, and revisits until explicit sign-out, password reset, or inactivity expiration; after sign-out or inactivity expiration on a device, 0% of protected views or private account data remain accessible on that device via browser Back navigation, direct URLs, or stale tabs, while 100% of other active devices' sessions remain valid until individually signed out, expired, or globally revoked by password reset.
- **SC-004 (Recovery link security & global reset revocation):** 100% of password recovery links enforce single-use consumption (only on successful reset), 30-minute expiration, and immediate superseding invalidation when a newer link is requested; 100% of completed password resets immediately revoke 100% of active sessions across all devices and invalidate the previous password whenever the new password differs.
- **SC-005 (Display name single source of truth):** 100% of valid display name updates automatically trim surrounding whitespace, persist across reloads and device switches, and display consistently wherever visible identity appears, while 100% of usernames remain unchanged and preserve original casing.
- **SC-006 (Non-blocking notification resilience):** 100% of valid primary account flows (registration, sign-in, and password reset) complete successfully and without user-facing error or delay even when non-blocking transactional email notifications (`welcome`, `sign_in_alert`, `password_changed`) fail or experience latency.
- **SC-007 (Data durability across sign-out and password reset):** 100% of persisted account data (display name, username, email, and associated data attached by downstream specs) remains intact after signing out, switching devices, or completing a password reset.
- **SC-008 (First-attempt flow completion):** Visitors can complete registration or sign-in in under 1 minute, update their display name in under 30 seconds, and complete a password reset (from opening a valid recovery link to signing in with the new password) in under 2 minutes without confusion or hidden error states.
- **SC-009 (Throttling enforcement):** 100% of repeated-attempt bursts exceeding configured thresholds on registration, sign-in, and password recovery are throttled with a clear, neutral retry-later notice without mutating account records or leaking account existence.
- **SC-010 (Accessibility and language compliance):** 100% of screens delivered in this specification meet WCAG 2.2 AA accessibility basics (including complete keyboard navigation, visible focus states, contrast, and inline error association) with 100% of user-facing text in English.

---

## Assumptions

- **A-001 (Owner-approved password policy refinement):** This specification enforces a refined password policy (`INV-4`: 8 to 128 Unicode characters/code points, untrimmed, requiring at least 1 uppercase ASCII letter, 1 lowercase ASCII letter, 1 digit, and 1 visible non-whitespace symbol; whitespace is allowed and preserved verbatim but does not satisfy the symbol rule) approved explicitly by the project owner (Valentino Carmona). It refines the minimum 8-character baseline stated in `.specify/memory/constitution.md` (v1.1.0) and `docs/user-stories/01-accounts-and-identity.md` without modifying those upstream files.
- **A-002 (Continuity with downstream specs `002`–`009`):** Because `001-accounts-and-sessions` precedes `002-responsive-app-shell` and all messaging/group/blocking specs (`003`–`009`), references in `AC-2.1`, `AC-3.3`, `AC-4.1`, and `AC-5.2` to conversations, unified sidebars, direct message headers, group member lists, sender labels, and blocked lists establish forward-compatible contracts. Within `001`, verification covers the minimal authenticated landing view (`INV-10`), account settings, and single-source-of-truth persisted account data; downstream specs consume these automatically.
- **A-003 (No email verification gate):** Newly registered accounts sign in immediately (`US-01` Scenario 1). Email verification is not required before accessing the application; the welcome email is purely informational and non-blocking (`INV-8`).
- **A-004 (Sign-in after password reset):** Completing a password reset (`US-05` Scenario 2) does not automatically sign the user in; it revokes all active sessions and directs the user to sign in using the new password, confirming the new credential works.
- **A-005 (Email, username, and password whitespace handling):** Leading and trailing whitespace on email inputs and sign-in identifiers is trimmed before format checking and case-insensitive matching; emails containing internal whitespace are rejected as malformed, and original email letter casing after trimming is preserved for display. Registration usernames strictly reject all whitespace (including leading or trailing spaces). Passwords are never trimmed in any flow.
- **A-006 (Recovery link consumption timing):** A valid recovery link is consumed only when a valid new password and matching confirmation are submitted and accepted. Simply opening the link or encountering a validation error on the new password form does not burn the link.
- **A-007 (Operational recovery email failure handling):** If delivery of the password recovery email itself fails operationally, the user-facing response stays neutral to preserve anti-enumeration (`INV-5`). Operational handling, retries, and concrete email-delivery provider selection are deferred to `/speckit-plan`.
- **A-008 (Rate-limiting parameters deferred):** Exact rate-limit thresholds, burst limits, and cooldown durations for `INV-9` are deferred to `/speckit-plan`; this specification mandates only the observable throttling behavior and neutral retry-later notice.
- **A-009 (Multi-tab session sharing on the same device):** Multiple browser tabs or windows sharing the same device session reflect sign-out upon reload or the next protected action without exposing cached private data; sessions on distinct devices or isolated browser profiles remain independent.
- **A-010 (Single language for UI and artifacts):** Per `.specify/memory/constitution.md` Principle II, all UI text, inline error messages, confirmations, transactional email copy, and Spec Kit artifacts for this feature are written in English.
- **A-011 (Authoritative time evaluation):** All expiration checks (such as the 30-minute recovery link lifetime) and timestamps are evaluated authoritatively in UTC rather than relying on the user's device clock.
- **A-012 (Real transactional email in non-test environments):** Per `.specify/memory/constitution.md` Principle VI, non-test deployments deliver real emails; simulated or stubbed email delivery is restricted exclusively to automated test runs.
- **A-013 (Sliding inactivity expiration duration deferred):** Exact duration of the sliding inactivity session window (`INV-6`, e.g., number of idle days) is deferred to `/speckit-plan`; this specification mandates only that active regular use preserves the session across visits while abandoned devices expire automatically without affecting other active devices.
- **A-014 (Reserved usernames list deferred):** The exact case-insensitive list of reserved usernames rejected during registration (`INV-2`, e.g., `admin`, `system`, `support`, `realtimechat`, `settings`, `me`, `null`) is deferred to `/speckit-plan`.

---

## Out of Scope

The following capabilities are explicitly excluded from `001-accounts-and-sessions`:

- **Responsive split app shell and conversation navigation** (`002-responsive-app-shell` — left conversation sidebar, right active conversation panel, mobile list/detail transitions).
- **Open user directory search, direct messages, group conversations, message composing/editing/deleting/quoting/searching, real-time updates, presence, typing indicators, receipts, and offline recovery** (`003`–`012`).
- **Blocking, unblocking, and blocked-users list management** (`006-blocking-and-privacy`).
- **Mandatory email verification** gating access after registration (explicitly incompatible with immediate sign-in in `US-01`).
- **Changing a username or email address** after account creation.
- **Self-service account deletion** or deactivation flows.
- **Social / third-party sign-in providers** (OAuth / SSO) and **two-factor / multi-factor authentication** (2FA / MFA).
- **Manual active-sessions management UI** (listing or selectively revoking individual sessions on other devices; global revocation occurs only via password reset, and single-device revocation occurs via sign-out on that device).
- **Profile avatars, profile photos, bios, or status stories** (prohibited media and out-of-scope features per `.specify/memory/constitution.md` Principle I).
- **All non-text media, voice/video calls, emoji reactions, pinned messages, global message search, rich text formatting, self-chat, disappearing messages, threads, sub-channels, bots, polls, and moderation dashboards** (per `.specify/memory/constitution.md` Principle I).
