# UI & Accessibility Contract: Presence, Typing Indicators, and Delivery/Read Receipts

**Feature**: `010-presence-typing-and-receipts`  
**Date**: 2026-12-30  
**Spec**: [../spec.md](../spec.md) · **Research**: [../research.md](../research.md)

All UI copy is 100% English preserving exact upstream literals: `"Online"`, `"Last seen"`, `"[Name] is typing..."`, `"[Name 1] and [Name 2] are typing..."`, `"Several people are typing..."`, `"Sent"`, `"Delivered"`, `"Read"`, and `"Message details"`. All surfaces comply with WCAG 2.2 AA (`>= 4.5:1` contrast, `>= 44x44px` primary touch targets, focus trapping & restoration, `Escape` overlay isolation, `0` horizontal overflow down to `320px`, `prefers-reduced-motion`). Zero new npm dependencies; `.agents/skills/shadcn/SKILL.md` explicitly excluded.

---

## 1. Direct Message Header 3-Line Stack (`ConversationPanel.tsx`, `US-14`, `FR-014`–`FR-017`)

For direct messages (`conversation.type === "dm"`), the header identity column renders up to 3 stacked lines:

1. **Line 1 (`<h1>`)**: Clickable partner `display_name` trigger opening `PartnerProfilePopover` (unchanged `006` trigger, `min-h-11`, `aria-label="View profile for <display_name>"`).
2. **Line 2 (live status — collapses cleanly when absent)**:
   - **Priority 1 (typing active & unblocked)**: `"[Name] is typing..."` (with `aria-live="polite"`, accent/primary muted text with `>= 4.5:1` contrast).
   - **Priority 2 (presence visible & `is_online === true`)**: `"Online"`.
   - **Priority 3 (presence visible & `is_online === false && last_seen_at !== null`)**: `"Last seen <date/time>"` using 24-hour local formatting (`date-format.ts`):
     - Same local calendar day: `"Last seen Today, HH:MM"`
     - Yesterday: `"Last seen Yesterday, HH:MM"`
     - Earlier: `"Last seen 21 December 2026, HH:MM"`
   - **Collapsed (not rendered)**: Whenever `partnerPresence === null` (blocked in either direction, `INV-3`) OR `is_online === false && last_seen_at === null` (offline user with no prior disconnect timestamp, never fabricating a date/time).
3. **Line 3**: Immutable `@{conversation.partnerUsername}` (visibly rendered in the DM header per `spec.md` §`Clarifications`, while also kept inside `PartnerProfilePopover`).

- **Strict scope (`FR-017`)**: `"Online"` and `"Last seen"` MUST NEVER appear in group headers, group member lists, directory search results, or conversation sidebar rows.

---

## 2. Dual-Placement Live Typing Indicator (`US-36`, `FR-018`–`FR-022`)

Formatting helper `formatTypingLabel(typers)`:
- `typers.length === 0`: `null`
- `typers.length === 1`: `"${typers[0].displayName} is typing..."`
- `typers.length === 2`: `"${typers[0].displayName} and ${typers[1].displayName} are typing..."`
- `typers.length >= 3`: `"Several people are typing..."`

Displayed simultaneously in two places strictly inside the open conversation (never in sidebar rows, disabled in blocked DMs and departed groups):

1. **Header subtitle replacement (`ConversationPanel.tsx`)**:
   - In DMs: temporarily replaces Line 2 (`"Online"` / `"Last seen ..."`) with `formatTypingLabel(typers)`.
   - In active groups: temporarily replaces `"{N} member(s)"` with `formatTypingLabel(typers)`.
   - Stopping or sending immediately restores the normal header subtitle.
2. **Ephemeral bottom-of-feed bubble (`TypingIndicatorBubble.tsx` inside `MessageFeed.tsx`)**:
   - Rendered as a compact left-aligned bubble at the bottom of the scrollable feed (`role="status" aria-live="polite"`), styled like `bg-bubble-other border border-border/70`.
   - **DM variant**: 3 animated typing dots (`•••`, `motion-reduce:animate-none`) with accessible text (`sr-only` or compact caption `"[Name] is typing..."`).
   - **Group variant**: compact formatted typing text (`"[Name] is typing..."`, `"[Name 1] and [Name 2] are typing..."`, or `"Several people are typing..."`) alongside/above the 3 animated typing dots.
   - **Scroll stability (`FR-022`, `004` `INV-6`)**: Visible only when the viewer is at/near the bottom (`isNearBottom`). When scrolled upward reading older history, appearing/clearing typing bubbles MUST NOT yank the viewport.
   - When the typer sends their message, `message_created` clears the typer in the same tick, replacing the ephemeral bubble in place with the arriving message.

---

## 3. Own Message Bubble Receipt Indicators (`MessageReceiptIndicator.tsx`, `US-37`, `US-38`, `FR-002`, `FR-013`)

- **Scope**: Rendered strictly on **own**, **non-deleted** `user_message` bubbles (`isOwn && !isDeleted && item.receiptStatus != null`), placed right next to the bubble timestamp `<time>` inside the bubble footer. Never rendered on other participants' bubbles, deleted messages (`"This message was deleted"`), or group system notices (`FR-013`).
- **Visual & Accessible Presentation (`spec.md` §`Clarifications`, `A-005`)**:
  - `Sent`: single `Check` icon (`lucide-react`), muted meta color (`text-bubble-own-meta`), `title="Sent"`, `aria-label="Sent"`.
  - `Delivered`: double `CheckCheck` icon (`lucide-react`), muted meta color (`text-bubble-own-meta`), `title="Delivered"`, `aria-label="Delivered"`.
  - `Read`: double `CheckCheck` icon (`lucide-react`), accent-highlighted token (`text-receipt-read`, WCAG AA `>= 4.5:1` contrast against `bg-bubble-own` in both light and dark themes, paired with `strokeWidth={2.25}` for non-color-only visual distinction), `title="Read"`, `aria-label="Read"`.
  - Wrapped in a `<span>` with `role="img"` (or `aria-label` + `title`) and `data-receipt-status="sent" | "delivered" | "read"` for reliable screen-reader and E2E inspection.

---

## 4. Group Message Details Menu Item & Drawer (`MessageDetailsDrawer.tsx`, `US-38` S3, `FR-011`–`FR-013`)

### 4.1. Permanent `"Message details"` Action Menu Item (`MessageActionMenu.tsx`)

- Shown **permanently** (independent of the 15-minute `isWithinEditDeleteWindow` check) on own, non-deleted `user_message` bubbles inside **active** group conversations (`conversation.type === "group" && !isDepartedGroup && isOwn && !isDeleted`).
- Label: `"Message details"` (`Info` icon, `role="menuitem"`, `min-h-11`).
- Accessible on desktop via the bubble's three-dots `"Message actions"` button and on touch viewports via long-press (`007` continuity).
- Never shown on DMs, other members' messages, deleted messages, system notices, or departed read-only groups.

### 4.2. Slide-Over `MessageDetailsDrawer.tsx`

- **Presentation**: Right-anchored slide-over drawer/sheet on desktop (`md:w-96`, `border-l`) and full-width drawer on mobile (`w-full`, `0` horizontal overflow down to `320px`), matching `GroupDetailsDrawer` (`role="dialog"`, `aria-modal="true"`, `aria-labelledby`, focus trap, focus restoration to trigger on close).
- **Header**: Heading `"Message details"` and `44x44px` Close button (`aria-label="Close message details"`).
- **Body**:
  - Compact quoted preview of the inspected message (plain text + send timestamp + current aggregate status label `"Sent"`, `"Delivered"`, or `"Read"`).
  - **When `read_by.length === 0 && unread_by.length === 0`** (solo-member group / 0 other eligible active members, `FR-010`): calm honest empty state `"No other active members are eligible to read this message."`.
  - **Otherwise**:
    - Section 1 — `"Read by"` (`read_by.length` count): each row shows live `display_name`, immutable `@username`, and exact local 24-hour date and time via the shared `formatRelativeDateTime(entry.read_at)` helper (`"Today, HH:MM"` / `"Yesterday, HH:MM"` / `"21 December 2026, HH:MM"`). When `read_by.length === 0`: `"No one has read this message yet."`.
    - Section 2 — `"Not yet read"` (`unread_by.length` count): each row shows live `display_name` and immutable `@username`. When `unread_by.length === 0`: `"Everyone has read this message."`.
- **Live Updates & Deletion Handling (`FR-012`, `FR-013`)**:
  - Updates live without reload as `message_receipt_updated` or `group_updated` (`member_left` / `member_removed`) events arrive.
  - If the inspected message is deleted while the drawer is open (via `message_deleted` WS event or `409 message_already_deleted` refetch), displays `"This message was deleted."` or closes cleanly without crashing.
- **Error & Rate Limit Handling (`FR-024`)**: Failed fetch or `429 rate_limited` renders a neutral English `Alert` (`role="alert"`) inside the drawer.
- **`Escape` Precedence (`002` `INV-6`)**: Pressing `Escape` while `MessageDetailsDrawer` is open closes the drawer via `preventDefault()` / `stopPropagation()` and restores focus without deselecting the active conversation.
