# RealTimeChat — User stories index

**Date:** 21 December 2026  
**Source document:** [project-statement.md](../project-statement.md)  
**Sprint roadmap:** [sprint-roadmap.md](../sprint-roadmap.md)  
**Total epics:** 7  
**Total user stories:** 40 (`US-01` through `US-40`)  
**Total sprints:** 9 (12 Spec Kit specs)  
**Total story points:** 145 SP

---

## 1. Purpose and conventions

This directory translates the RealTimeChat project statement into a complete, testable backlog of user stories and acceptance criteria written strictly from the perspective of the people using the application.

### Story and scenario format

Every story follows the same structure:

- **Identifier:** Sequential ID (`US-01` to `US-40`).
- **Epic:** Functional area grouping related stories.
- **Priority:** **High** (core essential behavior), **Medium** (important completeness and everyday usability), or **Low** (secondary polish).
- **Story points:** Relative complexity on the modified Fibonacci scale (`1, 2, 3, 5, 8`).
- **Target sprint:** Assigned sprint (`Sprint 1` to `Sprint 9`) and Spec Kit feature spec (`001` to `012`) from [sprint-roadmap.md](../sprint-roadmap.md).
- **Dependencies:** Earlier stories whose behavior is assumed before this story applies.
- **User story statement:** Written as `As a <role>, I want to <goal>, so that <benefit>.`
- **Acceptance criteria:** Written as concrete scenarios using `Given`, `When`, `Then`, and `And` covering the main path, validation or refusal rules, and edge cases.

### Scope reminders

RealTimeChat is strictly a **text-only** real-time messaging application. No images, files, attachments, voice or audio messages, voice or video calls, stickers, GIFs, or rich link previews are permitted. Emoji reactions, pinned messages, global message search, rich text formatting, self-chat, disappearing messages, threads, sub-channels, bots, polls, status stories, and platform moderation panels are all outside scope.

---

## 2. Epic catalog

| File | Epic | Story range | Count | Total SP |
| --- | --- | --- | --- | --- |
| [01-accounts-and-identity.md](01-accounts-and-identity.md) | Accounts, identity, and session management | `US-01` to `US-05` | 5 | 13 SP |
| [02-blocking-and-privacy.md](02-blocking-and-privacy.md) | Blocking and privacy | `US-06` to `US-09` | 4 | 12 SP |
| [03-discovery-and-direct-messages.md](03-discovery-and-direct-messages.md) | Directory discovery and direct messages | `US-10` to `US-14` | 5 | 15 SP |
| [04-group-conversations.md](04-group-conversations.md) | Group conversations and governance | `US-15` to `US-22` | 8 | 30 SP |
| [05-interface-navigation-and-sidebar.md](05-interface-navigation-and-sidebar.md) | Interface layout, navigation, and unified sidebar | `US-23` to `US-27` | 5 | 14 SP |
| [06-messaging-editing-and-search.md](06-messaging-editing-and-search.md) | Text messaging, editing, replies, and in-conversation search | `US-28` to `US-34` | 7 | 29 SP |
| [07-realtime-signals-and-reliability.md](07-realtime-signals-and-reliability.md) | Real-time indicators, receipts, and everyday reliability | `US-35` to `US-40` | 6 | 32 SP |
| **Total** | **All 7 epics** | **`US-01` to `US-40`** | **40** | **145 SP** |

---

## 3. Traceability to the project statement

| Project statement section | Covering user stories |
| --- | --- |
| Section 2 — Scope boundaries and explicit exclusions | `US-28`, `US-30`, `US-34` |
| Section 3 — Account registration, sign in/out, profile, password recovery | `US-01`, `US-02`, `US-03`, `US-04`, `US-05` |
| Section 3 — Blocking and unblocking (WhatsApp-style) | `US-06`, `US-07`, `US-08`, `US-09`, `US-14`, `US-31`, `US-32`, `US-36` |
| Section 4 — Open directory and direct messages | `US-10`, `US-11`, `US-12`, `US-13`, `US-14` |
| Section 4 — Group conversations, roles, history visibility, system notices | `US-15`, `US-16`, `US-17`, `US-18`, `US-19`, `US-20`, `US-21`, `US-22` |
| Section 5 — Split layout, unified sidebar, filters, sidebar search, unread divider, scroll behavior | `US-23`, `US-24`, `US-25`, `US-26`, `US-27` |
| Section 5 — Composing, WhatsApp anatomy, editing/deleting, quoting, in-conversation search | `US-28`, `US-29`, `US-30`, `US-31`, `US-32`, `US-33`, `US-34` |
| Section 6 — Instant updates, online presence, typing indicators, delivery and read receipts | `US-14`, `US-35`, `US-36`, `US-37`, `US-38` |
| Section 7 — Quality, persistence, multi-device consistency, offline handling | `US-23`, `US-39`, `US-40` |
