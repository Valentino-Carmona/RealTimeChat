# RealTimeChat — Project statement

**Date:** 21 December 2026  
**Project type:** Real-time text messaging application  
**Reference experience:** WhatsApp, Slack, and Discord (text-only scope)

---

## 1. Project overview and premise

In this project, you will design and build **RealTimeChat**, a real-time text messaging application modeled after the core everyday experience of platforms such as WhatsApp, Slack, and Discord.

The premise is straightforward: registered people must be able to hold instant, dependable text conversations with one another, either privately in one-on-one direct messages or together inside multi-person groups. Even though the concept feels familiar, building a messaging product that behaves reliably is an exercise in precision. Every small expectation a person brings from apps they already use—who can see which messages, what happens when someone leaves a group, how blocking behaves, what occurs when the connection drops for a moment, and when an edit is no longer allowed—must be handled cleanly and consistently.

This statement describes **what** the application must do and **how** it must behave from the perspective of the people using it. It intentionally avoids prescribing implementation choices so that you can focus first on understanding the product requirements completely.

---

## 2. Scope boundaries and explicit exclusions

Keeping the project focused is essential. RealTimeChat is **strictly a text-only messaging application**.

### Prohibited media and communication features

The following features are strictly outside the scope of this project and must not be supported:

- Sending or receiving images, photos, or graphics.
- Sending or receiving files, documents, or attachments of any kind.
- Recording, sending, or playing voice notes or audio clips.
- Making or receiving voice calls or video calls.
- Sending stickers or animated GIFs.
- Generating rich link previews (no thumbnails, summary cards, titles, or embedded media when a web address is pasted into a message).

If a user attempts to paste, drag, drop, or otherwise attach a photo, audio clip, or file into the message box, the application must refuse the action cleanly and display a brief, polite notice explaining that only text messages are supported.

### Other out-of-scope features

To keep the assignment well bounded, do not include any of the following:

- Emoji reactions placed on individual messages.
- Pinned messages.
- Global message search spanning across all conversations at once.
- Rich text formatting (no bold, italic, strikethrough, headings, lists, or formatted text blocks).
- Messaging oneself ("self-chat" or personal note threads).
- Disappearing or self-destructing messages.
- Reply threads, sub-channels, or multi-channel communities.
- Automated bots, polls, or temporary status stories.
- Platform-wide administrative moderation, reporting, or analytics dashboards.

---

## 3. User accounts, identity, and privacy

Because conversations and history must belong reliably to real individuals, every user accesses RealTimeChat through a permanent personal account.

### Account registration

To create an account, a person must provide four required pieces of information:

- **Display name:** The human-readable name shown to other people (for example, "Alex Rivera"), from 1 to 50 characters and non-empty after removing leading or trailing spaces.
- **Unique username:** A permanent, unique handle from 3 to 30 characters using only letters, numbers, underscores, or hyphens, with no spaces. Uniqueness applies regardless of letter casing, and the username distinguishes the account even if two people share the same display name.
- **Email address:** A properly formatted email address linked to the account for identification and password recovery, unique regardless of letter casing.
- **Password:** A private secret of at least 8 characters used to sign in.

If any required field is missing, malformed, or already claimed (such as a duplicate username or email address), registration must be declined with a clear, friendly explanation of what needs to be corrected.

### Signing in and signing out

Registered users sign in with their credentials and remain signed in across visits until they explicitly choose to sign out. Signing out ends access to their account cleanly on that device or window and returns them to the sign-in screen. Attempting to sign in with incorrect credentials displays a clear error without revealing unnecessary details about other accounts.

### Editing the profile

Users can update their **display name** at any time from their account settings, following the same 1-to-50 character non-empty rule. Once saved, the updated display name must appear consistently throughout the application—in conversation headers, sidebars, group member lists, and message history—while the user's unique username continues to identify the account unambiguously.

### Password recovery

If a user forgets their password, they must be able to request a password reset through their registered email address, choose a new password, and regain access to their existing account, conversations, and history without losing anything.

### Blocking and unblocking (WhatsApp-style)

Any user can block another user at any time, unblock them later, and review or manage their list of blocked users in settings. Blocking must remain discreet: the application never sends a notification announcing to someone that they have been blocked.

Blocking affects direct messages and groups as follows:

- **Direct messages:** While a block is active, neither user can send new direct messages to the other. The person who initiated the block sees a clear reminder that the contact is blocked along with an option to unblock them to resume chatting. Any message attempt by the blocked person is not delivered to the blocker. Past direct message history created before the block remains visible to both people (unless one of them chooses to clear it on their own side), but editing or deleting previous messages in that blocked direct message is disabled while the block remains active—even within the 15-minute window. Both users' online status, "last seen" time, and typing indicators are hidden from one another. Messages that could not be sent while blocked are never delivered retroactively if the block is later lifted.
- **Groups:** A blocked person cannot add the user who blocked them to any new or existing group. Inside shared groups where both people were already members before the block, both continue to see and send group messages normally, just like in WhatsApp.

---

## 4. Finding people and managing conversations

### Open directory

RealTimeChat uses an open directory: there are no friend requests or contact approval steps required before starting a conversation. Any signed-in user can search all registered users by display name or unique username to start a direct message or add them to a group.

### Direct messages (one-on-one)

Direct messages connect exactly two distinct registered users:

- **One unique conversation per pair:** Starting a direct message with someone you already have a conversation with always opens that existing conversation rather than creating a duplicate thread.
- **No self-chat:** A user cannot start a direct message with themselves.
- **Hiding a conversation:** A user may hide a direct message from their conversation sidebar. Hiding affects only that user's list and never affects the other participant. The conversation reappears if the user opens it again through search or when a new message is exchanged.
- **Clearing a conversation:** A user may clear a direct message strictly on their own side. Clearing permanently removes all earlier messages from that user's view—including from their in-conversation search—so that from their perspective, chatting with that person starts completely from scratch. The other person's copy of the conversation history remains completely untouched.

### Group conversations

Groups allow multiple people to participate in a single shared text conversation.

#### Creation and capacity

To create a group, a user provides a **mandatory group name** (1 to 100 characters, non-empty after removing leading or trailing spaces), an **optional group description** (up to 500 characters), and selects participants. A group requires at least **2 total participants** to be created (the creator plus at least 1 other registered user) and supports up to **100 active members**.

#### Roles and permissions

Every active member holds one of two roles: **Admin** or **Regular Member**. Multiple Admins may coexist in the same group.

| Action | Admin | Regular Member |
| --- | --- | --- |
| Send, reply to, and read messages | Yes | Yes |
| Edit or delete own messages within 15 minutes | Yes | Yes |
| Leave the group | Yes | Yes |
| Rename the group or update its description | Yes | No |
| Add new members (up to 100, respecting blocks) | Yes | No |
| Remove any other member (including another Admin) | Yes | No |
| Promote a Regular Member to Admin | Yes | No |
| Demote another Admin to Regular Member | Yes | No |

When the creator forms the group, they start as an Admin. Any member may leave a group voluntarily at any time. Any Admin can promote a Regular Member, demote another Admin to Regular Member, or remove any other member (including another Admin). However, the **last remaining Admin cannot demote themselves**; if they leave while other members remain inside, the Admin role transfers automatically to the longest-standing active member so the group is never left without leadership. If everyone else leaves or is removed and only **1 member** remains, the group stays open: that sole member remains Admin and may continue holding the group, add new members, or leave.

#### History visibility (WhatsApp-style)

Group history follows strict membership boundaries:

- **Joining a group:** A newly added member only sees messages sent from the moment they joined onward. Earlier messages sent before their arrival remain hidden from them.
- **Leaving or being removed:** A person who leaves or is removed stops receiving new messages and can no longer send, edit, or delete messages in that group. However, they retain **read-only** access to the messages they were able to see up to the moment of their departure, and they may choose to remove or hide the group from their conversation list whenever they wish.
- **Re-joining a group:** If a former member is added back later, they still never see messages that were sent during the period they were absent. If they had kept the departed read-only group in their sidebar, they continue seeing their pre-departure visible history alongside messages sent from their re-joining onward (with the absence gap hidden). If they had already removed or deleted the departed group from their sidebar before being re-added, they start fresh seeing only messages from their re-joining onward—neither the discarded pre-departure history nor the absence gap is revived.

#### System notices

Whenever key group events occur, the conversation displays a centered, visually distinct system notice in chronological order:

- Group creation (who created the group).
- Member added (who added whom).
- Member left (who left the group).
- Member removed (who removed whom).
- Group renamed (who changed the name and what it became).
- Role promotion (who promoted whom to Admin).
- Role demotion (who removed whom as Admin).

---

## 5. Interface layout and messaging experience

### Split layout and screen adaptability

The main application view uses a clean split layout:

- **Left panel:** Conversation sidebar with search, filters, and the user's conversation list.
- **Right panel:** The currently open conversation, showing its header, scrollable message history, and message input bar.

The layout must adapt comfortably to both desktop and mobile screens. On smaller screens, users move naturally between the full-screen conversation list and the open conversation panel, with a clear control to return to the list.

### Unified conversation sidebar

Direct messages and groups appear together in **one unified list**, ordered strictly from most recent activity at the top to oldest activity at the bottom. As new messages arrive or group activity happens, the list reorders live so the most recently active conversation moves to the top.

Above the list, users have:

- **Quick filters:** **All**, **Direct messages**, **Groups**, and **Unread**.
- **Sidebar search:** A single search control to find existing conversations by name or locate any registered user by display name or unique username.

Each entry in the conversation list shows the conversation name, a short preview of the most recent visible message (or system notice), the date or time of that latest activity, and an **unread count badge** whenever unread messages are waiting. If a user cleared a direct message and no new messages have arrived since, no old message preview should appear.

### Message feed and visual anatomy (pure WhatsApp style)

Every message inherently belongs to a **sender**, carries **text content**, and records the exact **date and time** it was sent. Within any open conversation, messages flow strictly in chronological order from **top to bottom** (oldest at the top, newest at the bottom):

- Messages sent by **you** are aligned to the **right**.
- Messages sent by **other people** are aligned to the **left**.
- Group **system notices** are **centered**.

Visually, the conversation follows pure WhatsApp conventions so the feed stays readable and familiar:

- **Day separators:** Horizontal date dividers separate messages from different calendar days (for example, "Today", "Yesterday", or "21 December 2026").
- **Time on every message:** Each message bubble shows the message text and the exact send time. The full date and time can be inspected easily (for instance, by hovering or opening message details).
- **Sender display name:** Inside **group** conversations, other participants' left-aligned messages explicitly display the sender's display name above the text. In one-on-one direct messages and on your own right-aligned messages, the sender name is omitted from the bubble because the identity is already unambiguous.

### Unread divider and scrolling behavior

When opening a conversation that has unread messages, a clear **"Unread messages"** divider appears directly above the first unread message, and the unread badge clears once the user has viewed them.

While viewing a conversation, if you are already near the bottom of the feed, new incoming messages appear and scroll gently into view. If you have scrolled upward to read older messages, incoming messages must **not** yank you away from what you are reading; instead, your position stays stable and a clear **"Jump to latest"** button (indicating new messages when applicable) appears so you can return to the bottom with a single click or tap.

### Composing and text rules

- Messages contain **plain text** only, supporting standard keyboard emojis.
- Web addresses included in a message appear as **clickable plain-text links** that open cleanly, strictly **without** thumbnails, cards, or media previews.
- No rich formatting (bold, italic, underline, strikethrough, or headings) is interpreted or rendered.
- Each message has a maximum length of **2,000 characters**. The composer provides clear visual feedback when the user approaches or reaches that limit and prevents sending beyond it.
- Empty or whitespace-only messages cannot be sent.
- Pressing **Enter** sends the message, pressing **Shift+Enter** inserts a new line, and a clearly visible **Send** button supports mouse and touch input.

### Editing and deleting messages

Authors may edit or delete their own messages, subject to a strict time limit:

- **15-minute window:** A message can only be edited or deleted by its author within **15 minutes** of when it was originally sent. After 15 minutes have elapsed, those actions are no longer available (and must not succeed if attempted from an already-open view).
- **Editing:** An edited message remains in its original chronological position, follows the exact same text rules (non-empty, plain text, maximum 2,000 characters), and displays a subtle **"Edited"** label visible to everyone who can see the message.
- **Deleting:** A deleted message is removed for all participants who could see it and replaced in place by a neutral placeholder reading **"This message was deleted"**, preserving the flow of the surrounding conversation.

### Replying to a message (quoting)

Active participants can reply directly to any visible message inside the conversation. The reply displays a compact preview of the quoted message (the original sender's name and a snippet of its text) directly above the new response.

Clicking or tapping the quoted preview jumps the conversation view to the original message and highlights it briefly, provided the original message is still within the user's visible history. If the original message is later deleted by its author, the quoted preview inside any reply updates cleanly to indicate that the original message was deleted.

### In-conversation search

Users can search for words or phrases inside the **currently open conversation**. The search displays the total number of matching messages, lets the user step forward and backward through matches, and scrolls to each match with the matching text highlighted in context.

In-conversation search must always obey visibility boundaries: it must never return messages a user cleared from a direct message or group messages sent before they joined or while they were absent.

---

## 6. Real-time indicators and delivery states

### Instant updates

New messages, edits, deletions, quoted-preview updates, group membership changes, group renames, system notices, and sidebar reordering must appear instantaneously for all affected participants without requiring anyone to reload the page or reopen the app.

### Online presence (direct messages)

Inside one-on-one direct messages, users can see whether the other person is currently **Online**. When the other person is offline, the header shows their **"Last seen"** date and time. Whenever a block exists between the two users, neither can see the other's online status or last seen time.

### Typing indicators

When someone is actively composing a message, other active participants in that conversation see a live typing indicator:

- **In direct messages:** For example, "Alex is typing...".
- **In groups:** For example, "Alex is typing...", "Alex and Sam are typing...", or "Several people are typing..." when three or more people type simultaneously.

Typing indicators disappear promptly when the person stops typing, clears their draft, or sends their message, and are hidden when blocked in a direct message.

### Delivery and read receipts

Messages sent by the current user progress through three clear states:

| State | Meaning in direct messages | Meaning in groups |
| --- | --- | --- |
| **Sent** | The message has been accepted and saved safely. | The message has been accepted and saved safely. |
| **Delivered** | The message has reached the other participant. | The message has reached the other active participants. |
| **Read** | The other participant has viewed the message in the open conversation. | **All current active members** (excluding anyone who left or was removed) have viewed the message. |

Inside groups, the message sender can also open **message details** to inspect exactly which active members have read the message and at what date and time.

---

## 7. Quality and reliability expectations

Even without discussing underlying engineering choices, a dependable messaging app must meet clear everyday quality standards:

- **Feels immediate:** Typing, switching conversations, sending messages, and seeing updates from others happen smoothly and instantaneously without manual refreshes.
- **Nothing disappears unexpectedly:** Accounts, settings, blocked lists, group memberships, and visible conversation history remain permanently saved when a user closes the app, signs out and back in later, or opens their account on a different device.
- **Consistent across multiple open places:** If the same person is signed into their account on two devices or in two separate windows at once, actions taken in one (sending a message, reading unread messages, editing, clearing a chat, or blocking someone) reflect promptly in the other.
- **Handles temporary connection loss honestly:** If internet connectivity drops temporarily, the application displays a clear, calm notice that the user is currently offline. It must **never** silently lose a message or pretend a message was sent when it was not. Attempting to send a message while offline places it locally inside the conversation clearly marked as **"Not sent"** with an explicit **Retry** option once connectivity returns. When connectivity returns, the offline notice clears and missed incoming messages and updates synchronize automatically.
- **Clear states and forgiving design:** Empty states (such as a brand-new account with no conversations yet, a filter with no matches, or a cleared chat) guide the user kindly. Error messages explain what went wrong in plain language without cryptic wording. Text contrast, button sizes, and keyboard or touch interactions remain comfortable on both desktop and mobile screens.

---

## 8. Functional walkthrough scenarios

The following everyday scenarios illustrate how the rules above fit together in practice. Your completed application should satisfy every one of them smoothly.

1. **First direct message and live conversation:** Sofia registers an account and signs in. She searches for Marco by his unique username, opens a direct message, and confirms Marco appears as Online. As Sofia begins typing, Marco sees "Sofia is typing...". She sends a plain-text message containing a keyboard emoji and a web address; it appears on the right for Sofia and on the left for Marco, with no preview card generated for the link. Sofia watches the status move from Sent to Delivered and then Read when Marco opens the thread. Both see the exact time inside the bubble and a day separator above the message, without repeating sender names in the bubbles.
2. **Clearing a direct message on one side only:** After exchanging several messages, Sofia clears her direct message with Marco. Sofia's conversation view immediately becomes empty—as if they had never chatted—and searching inside the conversation yields zero results for earlier messages. When Marco checks the same direct message on his account, his entire conversation history remains completely intact. When Sofia sends a new message afterward, it appears as the very first message on her side and continues the full thread on Marco's side.
3. **Group lifecycle, history boundaries, and Admin succession:** Elena creates a group called "Study Group" with Diego (2 total members). They exchange five messages, and then Elena adds Lucia. Lucia sees the system notice about joining and only messages sent from that moment onward—not the five earlier messages. Elena, as the only Admin, leaves the group. A system notice announces her departure, Elena's view switches to read-only (keeping the messages she already saw, with an option to remove the group from her sidebar), and the Admin role transfers automatically to Diego, the longest-standing active member. Later, Lucia leaves too, leaving only Diego in the group; the group remains open with Diego as Admin so he can add new people or leave later.
4. **Editing, deleting, and quoted replies across the 15-minute boundary:** Diego sends a message with a typo and Lucia replies to it using the quote feature. Five minutes later, Diego edits his message; it stays in place and shows an "Edited" label. Ten minutes after sending (still within the window), Diego deletes his message; his bubble becomes "This message was deleted" for everyone, and Lucia's quoted preview updates to show that the original message was deleted. When Diego tries to edit or delete a message he sent 16 minutes earlier, those options are no longer available.
5. **Blocking across direct messages and groups:** Marco blocks Sofia from her profile. Sofia receives no notification. Marco's direct message now shows a reminder that Sofia is blocked and offers an unblock button; both still see the history from before the block, but online status, last seen, and typing indicators are hidden. Sofia tries to send a new direct message, and it is not delivered to Marco. Sofia then attempts to add Marco to a new group and is prevented from doing so. Meanwhile, inside an existing group that both already share, both continue reading and sending group messages normally. When Marco later unblocks Sofia, any message Sofia attempted while blocked never arrives retroactively.
6. **In-conversation search and sidebar filters:** With several direct messages and groups active, a user switches between the **All**, **Direct messages**, **Groups**, and **Unread** filters to isolate unread group chats. Opening one group, they use the in-conversation search to look up a phrase, step through highlighted matches, and jump directly to an older message—confirming that messages from before they joined the group never appear in the results.
7. **Strict text-only enforcement and temporary offline recovery:** While chatting, a user attempts to paste an image and drag a document into the composer. Both attempts are politely rejected with a notice stating that only text messages are supported. Moments later, the user loses internet access: an offline notice appears clearly. A message they attempt to send while offline appears locally marked **"Not sent"** with a **Retry** option—never silently dropped or falsely marked as Sent. When connectivity returns, the offline notice clears, missed messages from the other participant arrive automatically, and tapping **Retry** sends the pending message cleanly.

---

## 9. Acceptance criteria checklist

Use the checklist below to verify that every requirement of RealTimeChat is fulfilled before considering the project complete.

### Accounts and privacy

- [ ] New users can register with a display name (1–50 characters), unique case-insensitive username (3–30 letters, numbers, underscores, or hyphens, no spaces), unique valid email address, and password (at least 8 characters), with clear validation errors for missing data, invalid formats, or duplicates.
- [ ] Users can sign in, remain signed in across visits until logging out, and sign out cleanly.
- [ ] Users can edit their display name (1–50 characters), and the updated name reflects consistently across the application while the username remains unique.
- [ ] Users can recover a forgotten password via their registered email address.
- [ ] Users can block and unblock others discreetly without notifying the blocked person.
- [ ] While blocked, DMs cannot be sent in either direction, editing or deleting prior DM messages is disabled (even within 15 minutes), past DM history stays visible, online/last seen/typing indicators are hidden, and undelivered messages are never delivered retroactively after unblocking.
- [ ] A blocked person cannot add the blocker to new or existing groups, while existing shared groups remain visible and usable for both.

### Direct messages

- [ ] Any registered user can be found through the open directory by display name or unique username.
- [ ] Exactly one direct message exists per pair of users (no duplicates), and self-chat is prevented.
- [ ] Users can hide a DM from their own sidebar without affecting the other participant, and it reappears when reopened or upon new activity.
- [ ] Users can clear a DM strictly on their own side (including from in-conversation search), starting fresh for them while leaving the other participant's history intact.

### Groups

- [ ] Creating a group requires a name (1–100 characters), allows an optional description (up to 500 characters), requires at least 2 total participants, and enforces a maximum of 100 active members.
- [ ] Only Admins can rename the group, update its description, add members, remove any other member (including another Admin), promote Regular Members to Admin, and demote other Admins to Regular Member.
- [ ] Multiple Admins can coexist; the last remaining Admin cannot demote themselves, and if they leave while others remain, the Admin role transfers automatically to the longest-standing active member.
- [ ] If a group drops to 1 remaining member, the group remains open with that member as Admin.
- [ ] Newly added members see only messages sent from their join time onward; re-added former members never see messages sent during their absence, and if they removed the group from their sidebar before re-joining, they start fresh from the re-join time.
- [ ] Members who leave or are removed stop receiving new messages, lose the ability to send/edit/delete, retain read-only access to their prior history, and can hide/remove the group from their list.
- [ ] Centered chronological system notices appear for group creation, member additions, voluntary departures, removals, renames, Admin promotions, and Admin demotions.

### Messaging and interface layout

- [ ] Split layout with left sidebar and right active chat adapts smoothly to desktop and mobile screens.
- [ ] Unified sidebar orders DMs and groups together by most recent activity, reorders live, provides **All / Direct messages / Groups / Unread** filters, sidebar search, message previews, timestamps, and unread badges.
- [ ] Message feed runs chronologically from top to bottom, with own messages on the right, others' messages on the left, and system notices centered.
- [ ] Pure WhatsApp visual style is followed: day separators, exact send time on every bubble (full date/time inspectable), sender display name shown on others' messages in groups and omitted on own messages and in 1-on-1 DMs.
- [ ] Opening an unread conversation displays an "Unread messages" divider and clears the unread counter when viewed; scrolling up keeps reading position stable and reveals a jump-to-latest button when new messages arrive.
- [ ] Plain text only, supporting keyboard emojis and clickable plain-text links without previews; maximum 2,000 characters with visual feedback; empty/whitespace-only messages blocked; Enter sends and Shift+Enter inserts a new line alongside a Send button.
- [ ] Own messages can be edited (labeled "Edited") or deleted (replaced with "This message was deleted") only within 15 minutes of sending.
- [ ] Users can reply quoting a visible message; clicking the quote jumps to and highlights the original; deleting the original updates the quoted preview.
- [ ] In-conversation search finds words/phrases inside the open conversation only, shows match count, navigates highlighted matches, and respects cleared/membership visibility boundaries.

### Real-time signals and delivery states

- [ ] Messages, edits, deletions, group changes, system notices, and sidebar updates appear instantaneously without reloading.
- [ ] Online status and "last seen" date/time display in DMs (hidden when blocked).
- [ ] Live typing indicators display in both DMs and groups (hidden when blocked in DMs).
- [ ] DMs progress through **Sent**, **Delivered**, and **Read**.
- [ ] Groups progress through **Sent**, **Delivered**, and **Read**, marking a message **Read** once all current active members have read it, with message details showing who has read it and when.

### Strict exclusions

- [ ] Zero support for images, files, attachments, voice/audio messages, voice/video calls, stickers, GIFs, or rich link previews; non-text media attempts are cleanly rejected with an explanation.
- [ ] No emoji reactions, pinned messages, global search across conversations, rich text formatting, self-chat, disappearing messages, threads, sub-channels, bots, polls, stories, or moderation panels.

### Quality and reliability

- [ ] Accounts, settings, memberships, and visible history persist reliably across reloads, sign-outs, and different devices.
- [ ] Multiple simultaneous windows or devices signed into the same account remain consistent.
- [ ] Temporary loss of connectivity shows a clear offline notice; messages attempted offline appear locally marked "Not sent" with a Retry option (never silently lost or falsely marked as Sent), and missed incoming messages and updates synchronize automatically upon reconnection.
- [ ] Empty states, error notices, readability, and navigation feel clear and polished on both desktop and mobile screens.
