# Epic 1 — Accounts, identity, and session management

**Date:** 21 December 2026  
**Stories:** `US-01` to `US-05`

---

## US-01: Register a new personal account

- **Epic:** Accounts, identity, and session management
- **Priority:** High
- **Story points:** 3
- **Target sprint:** Sprint 1 (`001-accounts-and-sessions`)
- **Dependencies:** None

**Story:** As a new visitor, I want to register a permanent personal account with my display name, unique username, email address, and password, so that I can identify myself reliably and keep my conversations saved.

### Acceptance criteria

#### Scenario 1: Successful registration
- **Given** a visitor is on the registration screen
- **When** they enter a display name of 1 to 50 characters, a unique username of 3 to 30 characters containing only letters, numbers, underscores, or hyphens with no spaces, a unique properly formatted email address, and a password of at least 8 characters
- **And** they confirm registration
- **Then** the account is created permanently
- **And** the user is signed in to their new account and taken to the main chat view showing a helpful empty state

#### Scenario 2: Duplicate username rejected regardless of letter casing
- **Given** an account already exists with the username "alex_rivera"
- **When** a visitor tries to register with the username "Alex_Rivera"
- **Then** registration is declined
- **And** a clear error message explains that the username is already taken

#### Scenario 3: Duplicate email address rejected regardless of letter casing
- **Given** an account already exists with the email address "alex@example.com"
- **When** a visitor tries to register with "Alex@Example.com"
- **Then** registration is declined
- **And** a clear error message explains that the email address is already registered

#### Scenario 4: Invalid field formats or lengths rejected
- **Given** a visitor is on the registration screen
- **When** they submit an empty or whitespace-only display name, a display name longer than 50 characters, a username shorter than 3 or longer than 30 characters, a username containing spaces or disallowed symbols, a malformed email address, or a password shorter than 8 characters
- **Then** registration is declined
- **And** a clear inline message explains exactly which field needs to be corrected

---

## US-02: Sign in to an existing account

- **Epic:** Accounts, identity, and session management
- **Priority:** High
- **Story points:** 2
- **Target sprint:** Sprint 1 (`001-accounts-and-sessions`)
- **Dependencies:** US-01

**Story:** As a registered user, I want to sign in with my credentials and stay signed in across visits, so that I can access my conversations effortlessly without re-entering my password every time.

### Acceptance criteria

#### Scenario 1: Successful sign-in and persistent session
- **Given** a registered user is on the sign-in screen
- **When** they enter their registered username or email address (regardless of letter casing) and their matching password
- **Then** they are signed in and taken to the main chat view with their existing conversations and settings intact
- **And** closing and reopening the application later keeps them signed in until they explicitly sign out

#### Scenario 2: Incorrect credentials handled safely
- **Given** a visitor is on the sign-in screen
- **When** they submit a wrong password or an unregistered username or email address
- **Then** sign-in is declined
- **And** a clear, neutral error message states that the credentials are invalid without revealing whether the account exists

#### Scenario 3: Missing required fields
- **Given** a visitor is on the sign-in screen
- **When** they attempt to sign in with either the identifier or the password field blank
- **Then** sign-in is prevented
- **And** a clear message prompts them to complete both fields

---

## US-03: Sign out of an account

- **Epic:** Accounts, identity, and session management
- **Priority:** High
- **Story points:** 1
- **Target sprint:** Sprint 1 (`001-accounts-and-sessions`)
- **Dependencies:** US-02

**Story:** As a signed-in user, I want to sign out cleanly, so that nobody else using this device or window can read or send messages as me.

### Acceptance criteria

#### Scenario 1: Clean sign-out returns to sign-in screen
- **Given** a user is signed in to RealTimeChat
- **When** they choose the sign-out option
- **Then** their session ends immediately on that device or window
- **And** they are returned to the sign-in screen

#### Scenario 2: Protected views remain inaccessible after signing out
- **Given** a user has just signed out on a device or window
- **When** someone tries to reopen a previous conversation view directly or navigate back in that window
- **Then** no messages, contacts, or group details are shown
- **And** the person is directed to sign in again

#### Scenario 3: Saved history remains untouched
- **Given** a user signs out of their account
- **When** they sign back in later on the same or another device
- **Then** all of their conversations, settings, blocked list, and visible message history are still completely intact

---

## US-04: Edit display name

- **Epic:** Accounts, identity, and session management
- **Priority:** Medium
- **Story points:** 2
- **Target sprint:** Sprint 1 (`001-accounts-and-sessions`)
- **Dependencies:** US-02

**Story:** As a signed-in user, I want to update my display name from my account settings, so that other people see the name I prefer while my unique username continues to identify me.

### Acceptance criteria

#### Scenario 1: Updating display name reflects everywhere
- **Given** a user is signed in with display name "Alex R." and username "alex_rivera"
- **When** they open account settings, change their display name to "Alex Rivera", and save
- **Then** their new display name "Alex Rivera" appears consistently in their own profile, direct message headers for other users, unified sidebars, group member lists, and message sender labels
- **And** their unique username remains "alex_rivera"

#### Scenario 2: Invalid display names rejected
- **Given** a user is editing their display name in settings
- **When** they try to save an empty or whitespace-only display name, or a name exceeding 50 characters
- **Then** the change is rejected
- **And** a clear message explains that the display name must be between 1 and 50 characters
- **And** the previous valid display name remains unchanged

#### Scenario 3: Leading and trailing spaces trimmed automatically
- **Given** a user enters "  Alex Rivera  " as their new display name
- **When** they save the change
- **Then** the saved display name becomes "Alex Rivera"

---

## US-05: Recover a forgotten password via email

- **Epic:** Accounts, identity, and session management
- **Priority:** Medium
- **Story points:** 5
- **Target sprint:** Sprint 1 (`001-accounts-and-sessions`)
- **Dependencies:** US-01, US-02

**Story:** As a registered user who forgot my password, I want to reset it through my registered email address, so that I can regain full access to my account and conversation history.

### Acceptance criteria

#### Scenario 1: Requesting recovery with a registered email
- **Given** a user is on the password recovery screen
- **When** they submit their registered email address
- **Then** a password reset message with a recovery link is sent to that email address
- **And** a clear confirmation tells them to check their inbox

#### Scenario 2: Setting a new valid password restores access
- **Given** a user opens a valid password recovery link from their email
- **When** they enter and confirm a new password of at least 8 characters
- **Then** their password is updated
- **And** they can sign in using the new password with all existing conversations, groups, and settings intact
- **And** their old password no longer works

#### Scenario 3: Weak new password or mismatched confirmation rejected
- **Given** a user is on the choose-new-password screen
- **When** they enter a password shorter than 8 characters or a confirmation that does not match
- **Then** the update is rejected with a clear explanation of what needs to be fixed

#### Scenario 4: Unregistered email handled neutrally
- **Given** a visitor is on the password recovery screen
- **When** they submit an email address that is not registered
- **Then** the screen displays the same neutral confirmation message without revealing whether an account exists for that email

#### Scenario 5: Expired or already-used recovery link rejected
- **Given** a user tries to reuse a recovery link that was already used or has expired
- **When** they open the link
- **Then** the application rejects it with a clear message
- **And** offers a straightforward option to request a new recovery link
