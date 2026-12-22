# RealTimeChat — Sprint roadmap

**Date:** 21 December 2026  
**Project statement:** [project-statement.md](project-statement.md)  
**User stories:** [user-stories/README.md](user-stories/README.md)  
**Model:** `1 sprint >= 1 spec` (Spec-Driven Development with Spec Kit)  
**Totals:** 9 sprints | 12 Spec Kit feature specs (`001`–`012`) | 40 user stories (`US-01`–`US-40`) | 145 story points

---

## 1. Executive summary

This roadmap organizes all 40 RealTimeChat user stories into **9 balanced sprints** designed for iterative delivery with Spec Kit. Each sprint produces a testable, usable increment without waiting on future sprints, keeping workload evenly distributed between **14 and 18 story points** (average **16.1 SP per sprint**).

To keep every specification focused and maintainable, the roadmap follows a **`1 sprint >= 1 spec`** model:

- By default, one sprint maps to **one** cohesive Spec Kit feature spec (`specs/NNN-short-name/`).
- Where a sprint contains two clearly separable capabilities (**Sprint 1**, **Sprint 4**, and **Sprint 9**), it splits into **two** smaller, atomic Spec Kit specs executed in order so no single specification mixes unrelated responsibilities or grows unwieldy.

This roadmap intentionally prescribes no specific programming language, storage product, or technical stack; those choices belong inside `/speckit-constitution` and each spec's `/speckit-plan`.

---

## 2. Planning principles and estimation scale

### Modified Fibonacci story points (`1, 2, 3, 5, 8`)

Estimates reflect relative product complexity, number of validation and edge-case scenarios, and cross-participant coordination—not calendar hours:

| Points | Calibration meaning | Representative examples |
| --- | --- | --- |
| **1 SP** | Single straightforward flow with minimal edge cases | `US-03` Sign out |
| **2 SP** | Simple flow with standard validation or read-only inspection | `US-02`, `US-04`, `US-08`, `US-10`, `US-12`, `US-16`, `US-22`, `US-25`, `US-07` |
| **3 SP** | Moderate flow involving multiple states, live updates, or layout rules | `US-01`, `US-11`, `US-14`, `US-18`, `US-19`, `US-23`, `US-24`, `US-26`, `US-27`, `US-29`, `US-30`, `US-32`, `US-36`, `US-37`, `US-09` |
| **5 SP** | Stateful or multi-user flow with strict rules, boundaries, or history isolation | `US-05`, `US-06`, `US-13`, `US-15`, `US-17`, `US-20`, `US-21`, `US-28`, `US-31`, `US-33`, `US-34`, `US-35`, `US-38` |
| **8 SP** | System-wide reliability flow spanning all prior features | `US-39` Persistence & multi-device sync, `US-40` Offline recovery |

### Zero-blocker ordering principles

- **Forward-only progression:** Foundations land first (accounts, shell, direct messages, plain-text rules), followed by live delivery, per-user controls and privacy, message actions and search, groups, presence/receipts, and finally system-wide sync and offline resilience.
- **Early real-time foundation (`Sprint 3`):** Live updates arrive before message actions, groups, and receipts so subsequent sprints plug into live delivery immediately instead of retrofitting refreshes later.
- **Early privacy rules (`Sprint 4`):** Blocking lands before message editing/deleting (`Sprint 5`), group creation (`Sprint 6`), and presence/typing (`Sprint 8`), avoiding rework on every interaction that must respect blocks.
- **Explicit integration checkpoints:** A handful of stories carry secondary acceptance criteria spanning another sprint (for example, `US-13` cleared-DM search exclusion checked once `US-34` lands in Sprint 5, or `US-35` extending live updates to edits, deletions, and groups as each capability arrives). Every such handoff is listed explicitly inside the sprint where it closes.

---

## 3. Pre-Sprint 1 preparation and Spec Kit workflow

### Pre-Sprint 1 (project bootstrap — not counted as a story sprint)

Before starting Sprint 1, complete these one-time setup steps:

1. Run **`/speckit-constitution`** to record RealTimeChat's enduring principles (strict text-only scope, pure WhatsApp message anatomy, privacy defaults, quality expectations, and chosen architecture standards).
2. Prepare the project workspace and repository structure so `specs/` and verification tools are ready.

### Iterative Spec Kit cycle (per feature spec)

Inside each sprint, execute specs **in the listed order** (for sprints with 2 specs, finish and verify the first before starting the second):

1. `/speckit-specify` — paste the sprint's ready-to-use kickoff summary for that feature spec (`specs/NNN-short-name/spec.md`).
2. `/speckit-clarify` — resolve any remaining minor design choices before planning.
3. `/speckit-plan` — design the implementation approach aligned with `.specify/memory/constitution.md`.
4. `/speckit-tasks` — break the spec into small, verifiable, dependency-ordered tasks.
5. `/speckit-analyze` — verify consistency across `spec.md`, `plan.md`, and `tasks.md`.
6. `/speckit-implement` — deliver the tasks and verify every assigned `US-XX` scenario and cross-sprint checkpoint.

---

## 4. Master sprint overview and dependency flow

| Sprint | Spec Kit feature spec(s) | Stories (SP) | Count | Total SP | Prerequisite specs |
| --- | --- | --- | --- | --- | --- |
| **Sprint 1** | `001-accounts-and-sessions` (13 SP)<br>`002-responsive-app-shell` (3 SP) | `001`: `US-01` (3), `US-02` (2), `US-03` (1), `US-04` (2), `US-05` (5)<br>`002`: `US-23` (3) | 6 | **16 SP** | Pre-Sprint 1 (`002` follows `001`) |
| **Sprint 2** | `003-direct-messages-and-text-core` (16 SP) | `US-10` (2), `US-11` (3), `US-28` (5), `US-29` (3), `US-30` (3) | 5 | **16 SP** | `001`, `002` |
| **Sprint 3** | `004-realtime-sidebar-and-navigation` (16 SP) | `US-35` (5), `US-24` (3), `US-25` (2), `US-26` (3), `US-27` (3) | 5 | **16 SP** | `002`, `003` |
| **Sprint 4** | `005-dm-hide-and-clear` (7 SP)<br>`006-blocking-and-privacy` (10 SP) | `005`: `US-12` (2), `US-13` (5)<br>`006`: `US-06` (5), `US-08` (2), `US-09` (3) | 5 | **17 SP** | `001`, `003`, `004` |
| **Sprint 5** | `007-message-actions-and-search` (18 SP) | `US-31` (5), `US-32` (3), `US-33` (5), `US-34` (5) | 4 | **18 SP** | `003`, `004`, `005`, `006` |
| **Sprint 6** | `008-groups-creation-and-membership` (16 SP) | `US-15` (5), `US-16` (2), `US-17` (5), `US-22` (2), `US-07` (2) | 5 | **16 SP** | `003`, `004`, `006`, `007` |
| **Sprint 7** | `009-groups-governance-and-departures` (16 SP) | `US-18` (3), `US-19` (3), `US-20` (5), `US-21` (5) | 4 | **16 SP** | `008` |
| **Sprint 8** | `010-presence-typing-and-receipts` (14 SP) | `US-14` (3), `US-36` (3), `US-37` (3), `US-38` (5) | 4 | **14 SP** | `003`, `004`, `006`, `008`, `009` |
| **Sprint 9** | `011-persistence-and-multi-device-sync` (8 SP)<br>`012-offline-recovery` (8 SP) | `011`: `US-39` (8)<br>`012`: `US-40` (8) | 2 | **16 SP** | `001`–`010` (`012` follows `011`) |
| **Total** | **12 Spec Kit specs (`001`–`012`)** | **All stories `US-01`–`US-40`** | **40** | **145 SP** | **Zero blocking cycles** |

```mermaid
flowchart TD
    PRE["Pre-Sprint 1: Constitution & workspace setup"]
    S1["Sprint 1 (16 SP): 001 Accounts & 002 App Shell"]
    S2["Sprint 2 (16 SP): 003 DMs & Text Core"]
    S3["Sprint 3 (16 SP): 004 Realtime Sidebar & Nav"]
    S4["Sprint 4 (17 SP): 005 DM Hide/Clear & 006 Blocking"]
    S5["Sprint 5 (18 SP): 007 Message Actions & Search"]
    S6["Sprint 6 (16 SP): 008 Groups Creation & Membership"]
    S7["Sprint 7 (16 SP): 009 Groups Governance & Departures"]
    S8["Sprint 8 (14 SP): 010 Presence, Typing & Receipts"]
    S9["Sprint 9 (16 SP): 011 Multi-device Sync & 012 Offline"]

    PRE --> S1
    S1 --> S2
    S2 --> S3
    S3 --> S4
    S4 --> S5
    S5 --> S6
    S6 --> S7
    S7 --> S8
    S8 --> S9
```

---

## 5. Detailed sprint-by-sprint schedule

### Sprint 1 — Accounts, sessions, and responsive app shell (16 SP)

**Sprint goal:** Enable people to register, sign in, stay signed in, edit their display name, recover a forgotten password, sign out cleanly, and land inside a responsive desktop/mobile split layout ready for conversations.

**Prerequisites:** Pre-Sprint 1 complete. `002-responsive-app-shell` builds immediately after `001-accounts-and-sessions`.

| ID | Story title | Epic file | SP | Priority | Story deps |
| --- | --- | --- | --- | --- | --- |
| `US-01` | Register a new personal account | [01-accounts-and-identity.md](user-stories/01-accounts-and-identity.md) | 3 | High | None |
| `US-02` | Sign in to an existing account | [01-accounts-and-identity.md](user-stories/01-accounts-and-identity.md) | 2 | High | `US-01` |
| `US-03` | Sign out of an account | [01-accounts-and-identity.md](user-stories/01-accounts-and-identity.md) | 1 | High | `US-02` |
| `US-04` | Edit display name | [01-accounts-and-identity.md](user-stories/01-accounts-and-identity.md) | 2 | Medium | `US-02` |
| `US-05` | Recover a forgotten password via email | [01-accounts-and-identity.md](user-stories/01-accounts-and-identity.md) | 5 | Medium | `US-01`, `US-02` |
| `US-23` | Navigate the split layout on desktop and mobile screens | [05-interface-navigation-and-sidebar.md](user-stories/05-interface-navigation-and-sidebar.md) | 3 | High | `US-02` |
| | **Sprint 1 total** | | **16 SP** | | |

**Cross-sprint integration checkpoints:**
- Display-name updates (`US-04`) establish a single source of display identity reused automatically by sidebars, headers, groups, and messages in Sprints 2–8.
- The split desktop/mobile shell (`US-23`) provides the container that receives real conversation rows and message panels starting in Sprint 2.

**Sprint Definition of Done:**
- [ ] All acceptance criteria for `US-01` through `US-05` and `US-23` pass (validation limits, case-insensitive uniqueness, neutral recovery response, clean sign-out, desktop split view, mobile back navigation, empty states).
- [ ] Unauthenticated visitors cannot view protected application views.
- [ ] Both specs `001` and `002` are complete and verified.

#### Spec Kit kickoff — `001-accounts-and-sessions` (13 SP)
- **Covered stories:** `US-01`, `US-02`, `US-03`, `US-04`, `US-05`
- **Ready-to-paste scope for `/speckit-specify`:**
  > Build permanent personal accounts for RealTimeChat (`US-01` to `US-05`). Include registration (display name 1–50 chars trimmed, unique case-insensitive username 3–30 letters/numbers/underscores/hyphens with no spaces, unique valid email, password min 8 chars), sign in staying active across visits with neutral errors, clean sign out protecting private views while preserving saved data, editing display name (1–50 chars) reflected consistently everywhere without changing unique username, and email-based password recovery with neutral response for unregistered emails and rejection of expired or reused reset links.

#### Spec Kit kickoff — `002-responsive-app-shell` (3 SP)
- **Covered stories:** `US-23`
- **Ready-to-paste scope for `/speckit-specify`:**
  > Build the responsive main application shell for signed-in RealTimeChat users (`US-23`). Desktop displays a left conversation sidebar and right active conversation panel simultaneously; mobile switches cleanly between the full-screen conversation list and the open conversation with a clear Back control. Include calm, helpful empty states for brand-new accounts with zero conversations and unselected desktop views.

---

### Sprint 2 — Open directory, direct messages, and text-only core (16 SP)

**Sprint goal:** Allow signed-in users to find anyone in the open directory, open unique one-on-one direct messages (no self-chat, no duplicates), exchange plain-text messages with pure WhatsApp visual anatomy, and enforce strict text-only boundaries.

**Prerequisites:** `001-accounts-and-sessions`, `002-responsive-app-shell`.

| ID | Story title | Epic file | SP | Priority | Story deps |
| --- | --- | --- | --- | --- | --- |
| `US-10` | Search the open user directory | [03-discovery-and-direct-messages.md](user-stories/03-discovery-and-direct-messages.md) | 2 | High | `US-02` |
| `US-11` | Start or reopen a one-on-one direct message | [03-discovery-and-direct-messages.md](user-stories/03-discovery-and-direct-messages.md) | 3 | High | `US-10` |
| `US-28` | Compose and send plain-text messages | [06-messaging-editing-and-search.md](user-stories/06-messaging-editing-and-search.md) | 5 | High | `US-11`, `US-15`* |
| `US-29` | View messages in pure WhatsApp visual anatomy | [06-messaging-editing-and-search.md](user-stories/06-messaging-editing-and-search.md) | 3 | High | `US-28` |
| `US-30` | Enforce strict text-only boundaries on disallowed media | [06-messaging-editing-and-search.md](user-stories/06-messaging-editing-and-search.md) | 3 | High | `US-28` |
| | **Sprint 2 total** | | **16 SP** | | |

*\*Note: `US-28` serves direct messages immediately in Sprint 2; group-specific sending activates seamlessly in Sprint 6 when `US-15` arrives.*

**Cross-sprint integration checkpoints:**
- Verify `US-04` updated display names render properly in directory results and DM headers.
- Establish the reusable message bubble and composer components so Sprint 6 adds group sender labels without rewriting DM anatomy.

**Sprint Definition of Done:**
- [ ] Open directory finds registered users case-insensitively without friend requests and excludes self-chat.
- [ ] Strictly one unique DM exists per pair of users (no duplicates).
- [ ] Plain text, keyboard emojis, and clickable plain-text links without previews work cleanly; rich formatting stays literal; 2,000-character limit and whitespace rejection are enforced; Enter sends and Shift+Enter inserts a new line alongside a Send button.
- [ ] Pure WhatsApp visual anatomy is followed (top-to-bottom chronological order, own right, others left, day separators, exact bubble time with inspectable full date/time, no sender name inside DM bubbles).
- [ ] Pasting, dragging, or dropping images, files, audio, or videos is politely rejected, and no unsupported media/call/reaction controls appear.

#### Spec Kit kickoff — `003-direct-messages-and-text-core` (16 SP)
- **Covered stories:** `US-10`, `US-11`, `US-28`, `US-29`, `US-30`
- **Ready-to-paste scope for `/speckit-specify`:**
  > Build the open user directory, one-on-one direct messages, and strict text-only messaging core for RealTimeChat (`US-10`, `US-11`, `US-28`, `US-29`, `US-30`). Support case-insensitive partial directory search without friend requests, strictly one unique DM per user pair, no self-chat, plain-text sending with keyboard emojis and clickable plain-text links without previews, literal handling of formatting symbols, 2,000-char limit with visual feedback, Enter/Shift+Enter/Send controls, pure WhatsApp visual anatomy (chronological top-to-bottom, right/left alignment, day separators, time on every bubble with inspectable full date/time, sender name omitted in DMs and own bubbles), and polite rejection of all non-text media with zero unsupported controls.

---

### Sprint 3 — Real-time delivery, unified sidebar, and reading flow (16 SP)

**Sprint goal:** Make conversations feel genuinely live without reloading, deliver the unified activity-sorted sidebar with filters and combined search, and support unread dividers and stable upward reading.

**Prerequisites:** `002-responsive-app-shell`, `003-direct-messages-and-text-core`.

| ID | Story title | Epic file | SP | Priority | Story deps |
| --- | --- | --- | --- | --- | --- |
| `US-35` | Receive live updates without reloading | [07-realtime-signals-and-reliability.md](user-stories/07-realtime-signals-and-reliability.md) | 5 | High | `US-28` (`US-31`/`32`/`16` extend in S5–S6) |
| `US-24` | View and track conversations in the unified live-sorted sidebar | [05-interface-navigation-and-sidebar.md](user-stories/05-interface-navigation-and-sidebar.md) | 3 | High | `US-11`, `US-28` (`US-15` extends in S6) |
| `US-25` | Filter conversations in the sidebar | [05-interface-navigation-and-sidebar.md](user-stories/05-interface-navigation-and-sidebar.md) | 2 | Medium | `US-24` |
| `US-26` | Search existing conversations and registered users from the sidebar | [05-interface-navigation-and-sidebar.md](user-stories/05-interface-navigation-and-sidebar.md) | 3 | Medium | `US-10`, `US-24` |
| `US-27` | Navigate unread dividers and scroll history comfortably | [05-interface-navigation-and-sidebar.md](user-stories/05-interface-navigation-and-sidebar.md) | 3 | Medium | `US-24`, `US-28` |
| | **Sprint 3 total** | | **16 SP** | | |

**Cross-sprint integration checkpoints:**
- Live update delivery (`US-35`) is active immediately for new DM messages and sidebar reordering; Sprint 5 hooks message edits/deletions/quotes into it, and Sprints 6–7 hook group changes and system notices into it.
- Unified sidebar (`US-24`) and filters (`US-25`) support the `Groups` filter now (showing empty state) and automatically display group rows starting in Sprint 6.

**Sprint Definition of Done:**
- [ ] New DM messages appear immediately on both sides and reorder the unified sidebar live without manual reloading.
- [ ] Each sidebar row shows title, latest visible preview, activity timestamp, and unread count badge clearing once viewed.
- [ ] **All**, **Direct messages**, **Groups**, and **Unread** filters update live with friendly empty states.
- [ ] Sidebar search returns labeled matching conversations and directory users, never searching message bodies globally, and restores the active filter when cleared.
- [ ] Opening an unread chat displays the "Unread messages" divider; scrolling up preserves reading position and shows "Jump to latest" when new messages arrive.

#### Spec Kit kickoff — `004-realtime-sidebar-and-navigation` (16 SP)
- **Covered stories:** `US-35`, `US-24`, `US-25`, `US-26`, `US-27`
- **Ready-to-paste scope for `/speckit-specify`:**
  > Build RealTimeChat's live update delivery foundation, unified conversation sidebar, filtering, combined sidebar search, and comfortable reading/unread navigation (`US-35`, `US-24`, `US-25`, `US-26`, `US-27`). Incoming messages and sidebar reordering update instantaneously without reloading; one unified sidebar ranks conversations by latest activity with preview, timestamp, and unread badge; quick filters support All, Direct messages, Groups, and Unread live; sidebar search finds conversation titles and registered users (no global message body search); opening unread threads shows an "Unread messages" divider; and scrolling upward preserves position with a "Jump to latest" button on new incoming messages.

---

### Sprint 4 — Direct message controls and blocking privacy (17 SP)

**Sprint goal:** Give users full personal control over their DM list (hiding and per-user clearing) and deliver discreet WhatsApp-style blocking, blocked-user management, and unblocking across direct messages before edits, groups, and presence arrive.

**Prerequisites:** `001-accounts-and-sessions`, `003-direct-messages-and-text-core`, `004-realtime-sidebar-and-navigation`. `006-blocking-and-privacy` follows `005-dm-hide-and-clear`.

| ID | Story title | Epic file | SP | Priority | Story deps |
| --- | --- | --- | --- | --- | --- |
| `US-12` | Hide a direct message from the sidebar | [03-discovery-and-direct-messages.md](user-stories/03-discovery-and-direct-messages.md) | 2 | Medium | `US-11`, `US-24` |
| `US-13` | Clear a direct message on one's own side | [03-discovery-and-direct-messages.md](user-stories/03-discovery-and-direct-messages.md) | 5 | High | `US-11`, `US-28` (`US-34` closes in S5) |
| `US-06` | Block another user discreetly | [02-blocking-and-privacy.md](user-stories/02-blocking-and-privacy.md) | 5 | High | `US-02`, `US-11`, `US-28` |
| `US-08` | View and manage the blocked users list | [02-blocking-and-privacy.md](user-stories/02-blocking-and-privacy.md) | 2 | Medium | `US-06` |
| `US-09` | Unblock a previously blocked user | [02-blocking-and-privacy.md](user-stories/02-blocking-and-privacy.md) | 3 | High | `US-06`, `US-08` |
| | **Sprint 4 total** | | **17 SP** | | |

**Cross-sprint integration checkpoints:**
- **Handoff to Sprint 5:** Clearing a DM (`US-13`) hides all earlier messages and clears the sidebar preview immediately in Sprint 4; its search-exclusion scenario (`Scenario 2`) is verified end-to-end when in-conversation search (`US-34`) lands in Sprint 5.
- **Handoff to Sprint 5:** Blocking (`US-06`) establishes the blocked-DM lock so Sprint 5's edit/delete actions (`US-31`, `US-32`) immediately respect the rule that prior DM messages cannot be edited or deleted while blocked.
- **Handoff to Sprints 6 & 8:** Group-adding restrictions (`US-07`) land in Sprint 6, and hiding Online/Last seen/Typing (`US-14`, `US-36`) verifies against this block state in Sprint 8.

**Sprint Definition of Done:**
- [ ] Hiding a DM removes it solely for the acting user and restores it on reopen or incoming activity.
- [ ] Clearing a DM wipes history and preview strictly on the clearing user's side so the next message starts from scratch while the other user's history remains untouched; canceling leaves history intact.
- [ ] Blocking is discreet (no alert to blocked person), stops DMs both ways, shows unblock option to blocker, preserves pre-block history, and prevents retroactive delivery of blocked attempts after unblocking.
- [ ] Blocked users list reflects display-name updates (`US-04`), handles empty state, and allows clean unblocking.

#### Spec Kit kickoff — `005-dm-hide-and-clear` (7 SP)
- **Covered stories:** `US-12`, `US-13`
- **Ready-to-paste scope for `/speckit-specify`:**
  > Build per-user direct message hiding and clearing for RealTimeChat (`US-12`, `US-13`). Hiding removes a DM strictly from the acting user's sidebar without affecting the other participant, reappearing when reopened via search or upon new activity. Clearing requires confirmation and permanently hides all prior messages strictly on the clearing user's side (including clearing the sidebar preview) so chatting starts from scratch for them while leaving the other person's full history intact.

#### Spec Kit kickoff — `006-blocking-and-privacy` (10 SP)
- **Covered stories:** `US-06`, `US-08`, `US-09`
- **Ready-to-paste scope for `/speckit-specify`:**
  > Build discreet WhatsApp-style blocking, blocked-users management, and unblocking for RealTimeChat (`US-06`, `US-08`, `US-09`). Blocking never notifies the blocked user, prevents new DMs in both directions (showing the blocker a notice with an unblock option and refusing delivery from the blocked user), preserves pre-block DM history, blocks editing/deleting prior DM messages while blocked, maintains a settings list of blocked users reflecting updated display names, and restores normal interactions upon unblocking without retroactively delivering messages attempted during the block.

---

### Sprint 5 — Message actions, quoted replies, and in-conversation search (18 SP)

**Sprint goal:** Complete the full message-interaction experience inside conversations: 15-minute editing, 15-minute deleting, quoted replies with jump-and-highlight and live deletion updates, and visibility-safe in-conversation search.

**Prerequisites:** `003-direct-messages-and-text-core`, `004-realtime-sidebar-and-navigation`, `005-dm-hide-and-clear`, `006-blocking-and-privacy`.

| ID | Story title | Epic file | SP | Priority | Story deps |
| --- | --- | --- | --- | --- | --- |
| `US-31` | Edit own messages within 15 minutes | [06-messaging-editing-and-search.md](user-stories/06-messaging-editing-and-search.md) | 5 | High | `US-28` |
| `US-32` | Delete own messages within 15 minutes | [06-messaging-editing-and-search.md](user-stories/06-messaging-editing-and-search.md) | 3 | High | `US-28` |
| `US-33` | Reply by quoting a specific message | [06-messaging-editing-and-search.md](user-stories/06-messaging-editing-and-search.md) | 5 | Medium | `US-28`, `US-32` |
| `US-34` | Search messages within the currently open conversation | [06-messaging-editing-and-search.md](user-stories/06-messaging-editing-and-search.md) | 5 | Medium | `US-13`, `US-28` (`US-17` closes in S6) |
| | **Sprint 5 total** | | **18 SP** | | |

**Cross-sprint integration checkpoints:**
- Close `US-35` Scenario 2 for DMs: edits, "Edited" labels, "This message was deleted" placeholders, and deleted-original quoted previews update instantaneously without reloading.
- Close `US-06` Scenario 4: confirm edit and delete are disabled and rejected inside blocked DMs even within the 15-minute window.
- Close `US-13` Scenario 2: confirm in-conversation search (`US-34`) returns zero cleared messages after clearing a DM.
- Handoff to Sprint 6: group pre-join/absence exclusion inside `US-34` verifies once groups and member additions (`US-17`) land.

**Sprint Definition of Done:**
- [ ] Own messages can be edited ("Edited") or deleted ("This message was deleted") within exactly 15 minutes, with late attempts rejected clearly even from already-open views.
- [ ] Editing enforces plain-text, non-empty, and 2,000-character limits; blocked DMs disallow edits and deletes.
- [ ] Quoted replies display sender and excerpt, jump to and highlight visible originals, update cleanly when originals are deleted, and allow canceling before sending.
- [ ] In-conversation search shows match count, steps forward/backward highlighting matches, excludes cleared DM history, and never searches globally across other conversations.

#### Spec Kit kickoff — `007-message-actions-and-search` (18 SP)
- **Covered stories:** `US-31`, `US-32`, `US-33`, `US-34`
- **Ready-to-paste scope for `/speckit-specify`:**
  > Build message editing, message deletion, quoted replies, and in-conversation search for RealTimeChat (`US-31`, `US-32`, `US-33`, `US-34`). Authors may edit own messages (labeled "Edited", same plain-text/non-empty/2,000-char rules) or delete them ("This message was deleted") strictly within 15 minutes of sending and never in blocked DMs or read-only chats, syncing live. Active participants can reply quoting any visible message, click the quote to jump/highlight the original, and see quoted previews update if the original is deleted. In-conversation search finds words/phrases only inside the open conversation, shows match counts, navigates highlighted matches, and strictly excludes cleared DM history.

---

### Sprint 6 — Group creation, editing, membership, and blocking rules (16 SP)

**Sprint goal:** Introduce multi-person groups (2 to 100 active members), group renaming/description editing, adding new members with WhatsApp-style post-join history boundaries, group details inspection, system notices, and blocking enforcement inside groups.

**Prerequisites:** `003-direct-messages-and-text-core`, `004-realtime-sidebar-and-navigation`, `006-blocking-and-privacy`, `007-message-actions-and-search`.

| ID | Story title | Epic file | SP | Priority | Story deps |
| --- | --- | --- | --- | --- | --- |
| `US-15` | Create a new group conversation | [04-group-conversations.md](user-stories/04-group-conversations.md) | 5 | High | `US-10` |
| `US-16` | Edit group name and description | [04-group-conversations.md](user-stories/04-group-conversations.md) | 2 | Medium | `US-15` |
| `US-17` | Add members to a group | [04-group-conversations.md](user-stories/04-group-conversations.md) | 5 | High | `US-15`, `US-07` |
| `US-22` | Inspect group details and member list | [04-group-conversations.md](user-stories/04-group-conversations.md) | 2 | Medium | `US-15` |
| `US-07` | Enforce blocking rules in groups | [02-blocking-and-privacy.md](user-stories/02-blocking-and-privacy.md) | 2 | High | `US-06`, `US-15`, `US-17` |
| | **Sprint 6 total** | | **16 SP** | | |

**Cross-sprint integration checkpoints:**
- Close `US-24` and `US-25` for groups: group rows appear in the unified live-sorted sidebar alongside DMs and populate the **Groups** filter.
- Close `US-29` group anatomy: other participants' left-aligned messages in groups display the sender's display name above the text; own right-aligned messages omit it; centered system notices appear for creation, renaming, and member additions.
- Close `US-34` group boundary check: newly added members cannot search messages sent before they joined.
- Close `US-35` Scenario 3 for creation, renaming, and member additions updating live across active members.

**Sprint Definition of Done:**
- [ ] Groups require a name (1–100 chars), optional description (up to 500 chars), minimum 2 total participants, and maximum 100 active members.
- [ ] Only Admins can rename, edit descriptions, and add members; Regular Members cannot see or invoke those actions.
- [ ] Newly added members see only messages sent from their join time onward, both in the feed and in-conversation search.
- [ ] Blocked users cannot add their blocker to new or existing groups, while existing shared groups remain usable normally for both.
- [ ] Group details display name, description, active member count out of 100, and live member list with Admin / Regular Member badges.

#### Spec Kit kickoff — `008-groups-creation-and-membership` (16 SP)
- **Covered stories:** `US-15`, `US-16`, `US-17`, `US-22`, `US-07`
- **Ready-to-paste scope for `/speckit-specify`:**
  > Build group conversation creation, editing, member additions, details panel, and group blocking rules for RealTimeChat (`US-15`, `US-16`, `US-17`, `US-22`, `US-07`). Require name (1–100 chars), optional description (<=500 chars), 2 to 100 active members, creator starts as Admin. Only Admins can rename, update description, or add non-duplicate members. Newly added members only see and search messages from join time onward. Display sender display names on others' messages in groups, centered system notices for creation/renaming/additions, and live group details/member badges. Prevent blocked users from adding blockers to new or existing groups while keeping already shared groups normal for both.

---

### Sprint 7 — Group governance, departures, read-only history, and re-joining (16 SP)

**Sprint goal:** Complete the full group lifecycle: removing members (including other Admins), promoting and demoting Admins, voluntary departures with automatic leadership succession, read-only departed views, and exact re-join visibility rules.

**Prerequisites:** `008-groups-creation-and-membership`.

| ID | Story title | Epic file | SP | Priority | Story deps |
| --- | --- | --- | --- | --- | --- |
| `US-18` | Remove members from a group | [04-group-conversations.md](user-stories/04-group-conversations.md) | 3 | High | `US-15`, `US-17` |
| `US-19` | Promote and demote group Admins | [04-group-conversations.md](user-stories/04-group-conversations.md) | 3 | Medium | `US-15`, `US-17` |
| `US-20` | Leave a group voluntarily and transfer Admin automatically | [04-group-conversations.md](user-stories/04-group-conversations.md) | 5 | High | `US-15`, `US-19` |
| `US-21` | View a departed group in read-only mode and handle re-addition | [04-group-conversations.md](user-stories/04-group-conversations.md) | 5 | Medium | `US-18`, `US-20` |
| | **Sprint 7 total** | | **16 SP** | | |

**Cross-sprint integration checkpoints:**
- Close `US-22` Scenario 3: former members stop receiving live group detail or message updates after departure.
- Close `US-31` and `US-32` departed-group checks: former members cannot edit or delete their old messages inside a read-only departed group.
- Close `US-34` absence-gap check: re-added members cannot search messages sent during their absence (and if they removed the group from their sidebar first, discarded pre-departure messages stay hidden too).
- Close `US-35` Scenario 3 for removals, promotions, demotions, and voluntary departures.

**Sprint Definition of Done:**
- [ ] Admins can remove any other member (including another Admin), promote Regular Members, and demote other Admins; the last remaining Admin cannot demote themselves.
- [ ] Voluntary departure by the last Admin automatically promotes the longest-standing active member; dropping to 1 member keeps the group open with that sole Admin.
- [ ] Centered system notices appear for removals, voluntary departures, promotions, and demotions.
- [ ] Departed/removed members enter read-only mode with an option to remove the group from their sidebar; re-joining never exposes messages sent during the absence, and removing before re-joining starts fresh from re-join time.

#### Spec Kit kickoff — `009-groups-governance-and-departures` (16 SP)
- **Covered stories:** `US-18`, `US-19`, `US-20`, `US-21`
- **Ready-to-paste scope for `/speckit-specify`:**
  > Build full group governance and departure lifecycle rules for RealTimeChat (`US-18`, `US-19`, `US-20`, `US-21`). Allow Admins to remove any other member (including other Admins), promote Regular Members to Admin, and demote other Admins (last remaining Admin cannot demote themselves). Allow any member to leave voluntarily; if the last Admin leaves while others remain, auto-promote the longest-standing active member; a 1-member group stays open. Departed/removed members stop receiving new updates, lose send/edit/delete/reply actions, retain read-only prior history, and can remove the group from their sidebar. Re-added members never see gap messages—and if they had removed the group from their sidebar first, they start fresh from re-join time.

---

### Sprint 8 — Online presence, typing indicators, and delivery/read receipts (14 SP)

**Sprint goal:** Add the live awareness signals users expect from modern messaging apps: Online/Last seen presence in DMs, live typing indicators in DMs and groups, progressive Sent/Delivered/Read receipts in DMs, and group Read receipts with per-member reader details.

**Prerequisites:** `003-direct-messages-and-text-core`, `004-realtime-sidebar-and-navigation`, `006-blocking-and-privacy`, `008-groups-creation-and-membership`, `009-groups-governance-and-departures`.

| ID | Story title | Epic file | SP | Priority | Story deps |
| --- | --- | --- | --- | --- | --- |
| `US-14` | View direct message header and participant presence | [03-discovery-and-direct-messages.md](user-stories/03-discovery-and-direct-messages.md) | 3 | Medium | `US-11`, `US-06` |
| `US-36` | See live typing indicators in direct messages and groups | [07-realtime-signals-and-reliability.md](user-stories/07-realtime-signals-and-reliability.md) | 3 | Medium | `US-11`, `US-15`, `US-06` |
| `US-37` | Track delivery and read receipts in direct messages | [07-realtime-signals-and-reliability.md](user-stories/07-realtime-signals-and-reliability.md) | 3 | High | `US-28`, `US-35` |
| `US-38` | Track delivery and read receipts with reader details in groups | [07-realtime-signals-and-reliability.md](user-stories/07-realtime-signals-and-reliability.md) | 5 | High | `US-15`, `US-28`, `US-35` |
| | **Sprint 8 total** | | **14 SP** | | |

**Cross-sprint integration checkpoints:**
- Close `US-06` Scenario 3: confirm Online, Last seen, and typing indicators are all hidden between both users whenever a DM block exists.
- Verify `US-38` Scenario 2 with `Sprint 7` departures: when an unread member leaves or is removed, group message status recalculates and transitions to **Read** if all remaining active members have viewed it.

**Sprint Definition of Done:**
- [ ] DM headers display Online or Last seen date/time live and hide both when blocked.
- [ ] Typing indicators display accurately in DMs and groups (1, 2, or "Several people are typing..."), clear promptly, and stay hidden in blocked DMs.
- [ ] DM sender messages progress live from **Sent** to **Delivered** to **Read** (holding at **Sent** while recipient is offline).
- [ ] Group sender messages become **Read** only when all current active members have read them (excluding departed/removed members), with **message details** showing who read the message and when, and who has not.

#### Spec Kit kickoff — `010-presence-typing-and-receipts` (14 SP)
- **Covered stories:** `US-14`, `US-36`, `US-37`, `US-38`
- **Ready-to-paste scope for `/speckit-specify`:**
  > Build real-time presence, typing indicators, and delivery/read receipts for RealTimeChat (`US-14`, `US-36`, `US-37`, `US-38`). Show live Online or Last seen date/time in DM headers (hidden when blocked). Show live typing indicators in DMs ("[Name] is typing...") and groups ("[Name] is typing...", "[Name 1] and [Name 2] are typing...", "Several people are typing..."), clearing promptly and hidden in blocked DMs. Track Sent, Delivered, and Read live in DMs (holding Sent while offline). Track Sent, Delivered, and Read in groups (Read once all current active members have read it, recalculating when an unread member departs or is removed), with message details listing readers with exact date/time and remaining unread active members.

---

### Sprint 9 — Persistence, multi-device sync, and offline recovery (16 SP)

**Sprint goal:** Harden the completed application end to end so every user action persists across sessions and devices, stays synchronized across simultaneous open windows, and handles temporary internet loss honestly without losing or falsely confirming messages.

**Prerequisites:** All specs `001` through `010` complete. `012-offline-recovery` builds immediately after `011-persistence-and-multi-device-sync`.

| ID | Story title | Epic file | SP | Priority | Story deps |
| --- | --- | --- | --- | --- | --- |
| `US-39` | Preserve history across sessions and stay consistent across multiple devices | [07-realtime-signals-and-reliability.md](user-stories/07-realtime-signals-and-reliability.md) | 8 | High | `US-02`, `US-28` |
| `US-40` | Handle temporary loss of internet connection and automatic reconnection | [07-realtime-signals-and-reliability.md](user-stories/07-realtime-signals-and-reliability.md) | 8 | High | `US-28`, `US-35` |
| | **Sprint 9 total** | | **16 SP** | | |

**Cross-sprint integration checkpoints:**
- Final regression sweep of all 7 functional walkthrough scenarios and the acceptance criteria checklist in [project-statement.md](project-statement.md).
- Verify simultaneous multi-window consistency covers every feature delivered in Sprints 1–8: messages, unread counts, edits, deletions, quoted updates, DM hides/clears, blocks/unblocks, display-name updates, and group actions.

**Sprint Definition of Done:**
- [ ] Closing, signing out/in, or switching devices retains every account, setting, display name, blocked list, group membership, cleared boundary, and visible history.
- [ ] Two simultaneous windows or devices signed into the same account converge promptly on every action.
- [ ] Temporary connectivity loss displays a calm offline notice; messages attempted offline appear locally marked **"Not sent"** with a **Retry** option (never silently lost or falsely marked **Sent**); reconnection clears the notice, catches up missed incoming updates automatically, and retries pending messages cleanly.
- [ ] All 40 user stories (`US-01`–`US-40`) pass acceptance criteria with zero open critical discrepancies.

#### Spec Kit kickoff — `011-persistence-and-multi-device-sync` (8 SP)
- **Covered stories:** `US-39`
- **Ready-to-paste scope for `/speckit-specify`:**
  > Harden full cross-session persistence and multi-window/multi-device consistency across all RealTimeChat features (`US-39`). Verify that accounts, display names, blocked lists, group memberships, departure/re-join visibility boundaries, cleared DM boundaries, unread counts, messages, edits, deletions, quotes, and receipts remain permanently saved across reloads, sign-outs, and device switches, and that two simultaneous sessions signed into the same account reflect every change promptly without stale state.

#### Spec Kit kickoff — `012-offline-recovery` (8 SP)
- **Covered stories:** `US-40`
- **Ready-to-paste scope for `/speckit-specify`:**
  > Build graceful offline detection and automatic reconnection recovery for RealTimeChat (`US-40`). When connectivity drops temporarily, show a clear, calm offline notice. Messages attempted while offline appear locally marked "Not sent" with an explicit Retry option—never silently dropped or falsely marked Sent. When connectivity returns, automatically clear the offline notice, synchronize all missed incoming messages, edits, deletions, receipts, and group updates without manual reload, and send retried messages cleanly updating their state to Sent.

---

## 6. Complete story-to-sprint traceability table

Every user story from `US-01` through `US-40` appears exactly once below, summing to **145 SP** across **9 sprints** and **12 Spec Kit specs**.

| Story ID | Epic file | SP | Assigned sprint | Spec Kit spec |
| --- | --- | --- | --- | --- |
| `US-01` | [01-accounts-and-identity.md](user-stories/01-accounts-and-identity.md) | 3 | Sprint 1 | `001-accounts-and-sessions` |
| `US-02` | [01-accounts-and-identity.md](user-stories/01-accounts-and-identity.md) | 2 | Sprint 1 | `001-accounts-and-sessions` |
| `US-03` | [01-accounts-and-identity.md](user-stories/01-accounts-and-identity.md) | 1 | Sprint 1 | `001-accounts-and-sessions` |
| `US-04` | [01-accounts-and-identity.md](user-stories/01-accounts-and-identity.md) | 2 | Sprint 1 | `001-accounts-and-sessions` |
| `US-05` | [01-accounts-and-identity.md](user-stories/01-accounts-and-identity.md) | 5 | Sprint 1 | `001-accounts-and-sessions` |
| `US-06` | [02-blocking-and-privacy.md](user-stories/02-blocking-and-privacy.md) | 5 | Sprint 4 | `006-blocking-and-privacy` |
| `US-07` | [02-blocking-and-privacy.md](user-stories/02-blocking-and-privacy.md) | 2 | Sprint 6 | `008-groups-creation-and-membership` |
| `US-08` | [02-blocking-and-privacy.md](user-stories/02-blocking-and-privacy.md) | 2 | Sprint 4 | `006-blocking-and-privacy` |
| `US-09` | [02-blocking-and-privacy.md](user-stories/02-blocking-and-privacy.md) | 3 | Sprint 4 | `006-blocking-and-privacy` |
| `US-10` | [03-discovery-and-direct-messages.md](user-stories/03-discovery-and-direct-messages.md) | 2 | Sprint 2 | `003-direct-messages-and-text-core` |
| `US-11` | [03-discovery-and-direct-messages.md](user-stories/03-discovery-and-direct-messages.md) | 3 | Sprint 2 | `003-direct-messages-and-text-core` |
| `US-12` | [03-discovery-and-direct-messages.md](user-stories/03-discovery-and-direct-messages.md) | 2 | Sprint 4 | `005-dm-hide-and-clear` |
| `US-13` | [03-discovery-and-direct-messages.md](user-stories/03-discovery-and-direct-messages.md) | 5 | Sprint 4 | `005-dm-hide-and-clear` |
| `US-14` | [03-discovery-and-direct-messages.md](user-stories/03-discovery-and-direct-messages.md) | 3 | Sprint 8 | `010-presence-typing-and-receipts` |
| `US-15` | [04-group-conversations.md](user-stories/04-group-conversations.md) | 5 | Sprint 6 | `008-groups-creation-and-membership` |
| `US-16` | [04-group-conversations.md](user-stories/04-group-conversations.md) | 2 | Sprint 6 | `008-groups-creation-and-membership` |
| `US-17` | [04-group-conversations.md](user-stories/04-group-conversations.md) | 5 | Sprint 6 | `008-groups-creation-and-membership` |
| `US-18` | [04-group-conversations.md](user-stories/04-group-conversations.md) | 3 | Sprint 7 | `009-groups-governance-and-departures` |
| `US-19` | [04-group-conversations.md](user-stories/04-group-conversations.md) | 3 | Sprint 7 | `009-groups-governance-and-departures` |
| `US-20` | [04-group-conversations.md](user-stories/04-group-conversations.md) | 5 | Sprint 7 | `009-groups-governance-and-departures` |
| `US-21` | [04-group-conversations.md](user-stories/04-group-conversations.md) | 5 | Sprint 7 | `009-groups-governance-and-departures` |
| `US-22` | [04-group-conversations.md](user-stories/04-group-conversations.md) | 2 | Sprint 6 | `008-groups-creation-and-membership` |
| `US-23` | [05-interface-navigation-and-sidebar.md](user-stories/05-interface-navigation-and-sidebar.md) | 3 | Sprint 1 | `002-responsive-app-shell` |
| `US-24` | [05-interface-navigation-and-sidebar.md](user-stories/05-interface-navigation-and-sidebar.md) | 3 | Sprint 3 | `004-realtime-sidebar-and-navigation` |
| `US-25` | [05-interface-navigation-and-sidebar.md](user-stories/05-interface-navigation-and-sidebar.md) | 2 | Sprint 3 | `004-realtime-sidebar-and-navigation` |
| `US-26` | [05-interface-navigation-and-sidebar.md](user-stories/05-interface-navigation-and-sidebar.md) | 3 | Sprint 3 | `004-realtime-sidebar-and-navigation` |
| `US-27` | [05-interface-navigation-and-sidebar.md](user-stories/05-interface-navigation-and-sidebar.md) | 3 | Sprint 3 | `004-realtime-sidebar-and-navigation` |
| `US-28` | [06-messaging-editing-and-search.md](user-stories/06-messaging-editing-and-search.md) | 5 | Sprint 2 | `003-direct-messages-and-text-core` |
| `US-29` | [06-messaging-editing-and-search.md](user-stories/06-messaging-editing-and-search.md) | 3 | Sprint 2 | `003-direct-messages-and-text-core` |
| `US-30` | [06-messaging-editing-and-search.md](user-stories/06-messaging-editing-and-search.md) | 3 | Sprint 2 | `003-direct-messages-and-text-core` |
| `US-31` | [06-messaging-editing-and-search.md](user-stories/06-messaging-editing-and-search.md) | 5 | Sprint 5 | `007-message-actions-and-search` |
| `US-32` | [06-messaging-editing-and-search.md](user-stories/06-messaging-editing-and-search.md) | 3 | Sprint 5 | `007-message-actions-and-search` |
| `US-33` | [06-messaging-editing-and-search.md](user-stories/06-messaging-editing-and-search.md) | 5 | Sprint 5 | `007-message-actions-and-search` |
| `US-34` | [06-messaging-editing-and-search.md](user-stories/06-messaging-editing-and-search.md) | 5 | Sprint 5 | `007-message-actions-and-search` |
| `US-35` | [07-realtime-signals-and-reliability.md](user-stories/07-realtime-signals-and-reliability.md) | 5 | Sprint 3 | `004-realtime-sidebar-and-navigation` |
| `US-36` | [07-realtime-signals-and-reliability.md](user-stories/07-realtime-signals-and-reliability.md) | 3 | Sprint 8 | `010-presence-typing-and-receipts` |
| `US-37` | [07-realtime-signals-and-reliability.md](user-stories/07-realtime-signals-and-reliability.md) | 3 | Sprint 8 | `010-presence-typing-and-receipts` |
| `US-38` | [07-realtime-signals-and-reliability.md](user-stories/07-realtime-signals-and-reliability.md) | 5 | Sprint 8 | `010-presence-typing-and-receipts` |
| `US-39` | [07-realtime-signals-and-reliability.md](user-stories/07-realtime-signals-and-reliability.md) | 8 | Sprint 9 | `011-persistence-and-multi-device-sync` |
| `US-40` | [07-realtime-signals-and-reliability.md](user-stories/07-realtime-signals-and-reliability.md) | 8 | Sprint 9 | `012-offline-recovery` |
