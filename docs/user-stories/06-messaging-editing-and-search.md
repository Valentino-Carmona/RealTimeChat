# Epic 6 — Text messaging, editing, replies, and in-conversation search

**Date:** 21 December 2026  
**Stories:** `US-28` to `US-34`

---

## US-28: Compose and send plain-text messages

- **Epic:** Text messaging, editing, replies, and in-conversation search
- **Priority:** High
- **Story points:** 5
- **Target sprint:** Sprint 2 (`003-direct-messages-and-text-core`)
- **Dependencies:** US-11, US-15

**Story:** As an active participant in a direct message or group, I want to compose and send plain-text messages with emojis and clickable web addresses up to 2,000 characters, so that I can communicate clearly within the text-only scope.

### Acceptance criteria

#### Scenario 1: Sending plain text with emojis and clickable links
- **Given** a user is inside an open, active conversation (not blocked and not read-only)
- **When** they type a message containing text, standard keyboard emojis, and a web address (for example, "https://example.com") and send it
- **Then** the message appears in the conversation immediately
- **And** the web address renders as a clickable plain-text link with no thumbnail, card, or media preview

#### Scenario 2: Rich formatting stays strictly plain text
- **Given** a user types text wrapped in symbols typically used for bold, italic, or headings (such as `*hello*` or `# title`)
- **When** the message is sent
- **Then** those characters are displayed literally as plain text without bold, italic, or heading styling

#### Scenario 3: Enforcing the 2,000-character limit with feedback
- **Given** a user is typing in the message composer
- **When** they approach or reach 2,000 characters
- **Then** clear visual feedback displays the character count or limit warning
- **And** the composer prevents entering or sending more than 2,000 characters

#### Scenario 4: Empty or whitespace-only messages blocked
- **Given** the message composer is empty or contains only spaces or blank lines
- **When** the user presses Enter or clicks the Send button
- **Then** no message is sent

#### Scenario 5: Keyboard shortcuts and Send button
- **Given** a user has typed valid text in the composer
- **When** they press **Shift+Enter**
- **Then** a new line is inserted inside the draft without sending
- **And** when they press **Enter** or tap the visible **Send** button, the message is sent and the composer clears

---

## US-29: View messages in pure WhatsApp visual anatomy

- **Epic:** Text messaging, editing, replies, and in-conversation search
- **Priority:** High
- **Story points:** 3
- **Target sprint:** Sprint 2 (`003-direct-messages-and-text-core`)
- **Dependencies:** US-28

**Story:** As a user reading any conversation, I want messages laid out chronologically in the familiar pure WhatsApp style, so that I can scan who said what and when without visual clutter.

### Acceptance criteria

#### Scenario 1: Chronological alignment for own messages, others, and notices
- **Given** a conversation contains messages from the current user, messages from other people, and group system notices
- **When** the user views the conversation feed
- **Then** messages flow strictly from oldest at the top to newest at the bottom
- **And** the user's own messages are aligned to the right
- **And** other people's messages are aligned to the left
- **And** group system notices are centered and visually distinct

#### Scenario 2: Day separators and exact message time
- **Given** a conversation spans multiple calendar days
- **When** the user scrolls through the message feed
- **Then** horizontal day separators divide messages by date (such as "Today", "Yesterday", or "21 December 2026")
- **And** every message bubble displays the message text and the exact send time
- **And** hovering or opening message details lets the user inspect the full date and time

#### Scenario 3: Sender display name shown only where needed
- **Given** a user reads both a group conversation and a one-on-one direct message
- **When** they look at the message bubbles
- **Then** other participants' left-aligned messages inside groups explicitly show the sender's display name above the text
- **And** the user's own right-aligned messages and messages inside one-on-one direct messages omit the sender name inside the bubble

---

## US-30: Enforce strict text-only boundaries on disallowed media

- **Epic:** Text messaging, editing, replies, and in-conversation search
- **Priority:** High
- **Story points:** 3
- **Target sprint:** Sprint 2 (`003-direct-messages-and-text-core`)
- **Dependencies:** US-28

**Story:** As a user of RealTimeChat, I want clear, polite feedback when I try to share anything other than text—and no distracting unsupported controls—so that the app stays focused strictly on text messaging.

### Acceptance criteria

#### Scenario 1: Rejecting pasted, dragged, or dropped media files
- **Given** a user is inside any open conversation
- **When** they attempt to paste an image, drag a document onto the composer, or drop an audio clip or video file into the window
- **Then** the item is rejected cleanly without being uploaded or added to the chat
- **And** a brief, polite notice explains that only text messages are supported

#### Scenario 2: Unsupported communication controls are absent
- **Given** a user explores any conversation header, composer, or menu
- **When** they inspect available actions
- **Then** there are no file attachment buttons, voice recording buttons, sticker or GIF pickers, voice call buttons, or video call buttons
- **And** there are no emoji reaction buttons, pinned message tools, disappearing message toggles, or thread buttons

#### Scenario 3: Web addresses never generate rich link previews
- **Given** a message contains a link to a webpage, photo, or video
- **When** participants view that message
- **Then** only the clickable plain-text address appears, with no thumbnail, preview card, title summary, or embedded player

---

## US-31: Edit own messages within 15 minutes

- **Epic:** Text messaging, editing, replies, and in-conversation search
- **Priority:** High
- **Story points:** 5
- **Target sprint:** Sprint 5 (`007-message-actions-and-search`)
- **Dependencies:** US-28

**Story:** As a message author, I want to fix typos or rephrase my own messages within 15 minutes of sending them, so that I can keep my messages accurate without rewriting the entire conversation.

### Acceptance criteria

#### Scenario 1: Editing a message within the 15-minute window
- **Given** a user sent a message 5 minutes ago in an active, unblocked conversation
- **When** they choose Edit, change the text to valid non-empty plain text within 2,000 characters, and save
- **Then** the message stays in its original chronological position
- **And** displays a subtle **"Edited"** label visible to everyone who can see the message
- **And** the update appears live without reloading

#### Scenario 2: Editing disallowed after 15 minutes
- **Given** a user sent a message 16 minutes ago
- **When** they open the message's action menu (or submit an edit from an already-open edit box)
- **Then** the Edit option is unavailable and any late edit attempt is rejected with a clear message stating the 15-minute window has passed

#### Scenario 3: Validation applies identically to edited messages
- **Given** a user is editing a message within the 15-minute window
- **When** they attempt to save empty/whitespace-only text or text exceeding 2,000 characters
- **Then** saving is rejected and the previous message text remains intact

#### Scenario 4: Cannot edit others' messages, departed group messages, or blocked DM messages
- **Given** a message was sent by someone else, belongs to a group the user left or was removed from, or sits inside a currently blocked direct message
- **When** the user views options on that message
- **Then** editing is unavailable and refused

---

## US-32: Delete own messages within 15 minutes

- **Epic:** Text messaging, editing, replies, and in-conversation search
- **Priority:** High
- **Story points:** 3
- **Target sprint:** Sprint 5 (`007-message-actions-and-search`)
- **Dependencies:** US-28

**Story:** As a message author, I want to delete a message I sent by mistake within 15 minutes, so that it is removed for everyone without breaking the flow of the thread.

### Acceptance criteria

#### Scenario 1: Deleting a message within the 15-minute window
- **Given** a user sent a message 10 minutes ago in an active, unblocked conversation
- **When** they choose Delete and confirm
- **Then** the message text is removed immediately for all participants who could see it
- **And** a neutral placeholder reading **"This message was deleted"** replaces it in the same chronological position

#### Scenario 2: Deleting disallowed after 15 minutes
- **Given** a user sent a message 16 minutes ago
- **When** they open the message's action menu (or submit a late deletion from an already-open view)
- **Then** the Delete option is unavailable and any late deletion attempt is rejected with a clear message stating the 15-minute window has passed

#### Scenario 3: Cannot delete others' messages, departed group messages, or blocked DM messages
- **Given** a message belongs to another author, resides in a read-only departed group, or sits inside a currently blocked direct message
- **When** the user views options on that message
- **Then** deleting is unavailable and refused

---

## US-33: Reply by quoting a specific message

- **Epic:** Text messaging, editing, replies, and in-conversation search
- **Priority:** Medium
- **Story points:** 5
- **Target sprint:** Sprint 5 (`007-message-actions-and-search`)
- **Dependencies:** US-28, US-32

**Story:** As an active participant in a conversation, I want to reply directly to a specific earlier message with a compact quote, so that everyone immediately understands which message I am answering.

### Acceptance criteria

#### Scenario 1: Sending a quoted reply
- **Given** a user is active in an unblocked conversation with visible messages
- **When** they select a message, choose Reply, type a valid response, and send it
- **Then** the sent message displays a compact preview of the quoted message (original sender name and text snippet) directly above the new reply

#### Scenario 2: Jumping to and highlighting the quoted original
- **Given** a user views a reply quoting an earlier message still within their visible history
- **When** they click or tap the quoted preview
- **Then** the conversation scrolls smoothly to the original message and highlights it briefly

#### Scenario 3: Quoted preview updates when the original message is deleted
- **Given** user B replied quoting user A's message
- **When** user A deletes the original message within the 15-minute window
- **Then** user B's quoted preview updates cleanly for everyone to indicate that the original message was deleted

#### Scenario 4: Canceling a reply draft before sending
- **Given** a user selected a message to reply to and sees the quote preview above the composer
- **When** they dismiss the reply preview before sending
- **Then** the draft reverts to a normal standalone message

---

## US-34: Search messages within the currently open conversation

- **Epic:** Text messaging, editing, replies, and in-conversation search
- **Priority:** Medium
- **Story points:** 5
- **Target sprint:** Sprint 5 (`007-message-actions-and-search`)
- **Dependencies:** US-13, US-17, US-28

**Story:** As a user reviewing a conversation, I want to search words or phrases inside the currently open conversation only, so that I can find an older message quickly without seeing anything outside my allowed history.

### Acceptance criteria

#### Scenario 1: Searching and navigating highlighted matches
- **Given** a user opens a conversation containing multiple messages matching the word "deadline"
- **When** they open in-conversation search and type "deadline"
- **Then** the total match count is shown (for example, "1 of 3")
- **And** clicking next or previous steps through each match, scrolling it into view and highlighting the matching text in context

#### Scenario 2: Strictly respects cleared DM and group membership boundaries
- **Given** a user cleared a direct message or joined a group after earlier messages were sent (or missed messages during an absence)
- **When** they search inside that conversation for words from those hidden or cleared messages
- **Then** zero results from cleared or out-of-range periods are returned

#### Scenario 3: Zero matches handled clearly
- **Given** a user searches inside an open conversation for a phrase that appears nowhere in their visible history
- **When** the search completes
- **Then** a clear notice displays zero matches found

#### Scenario 4: No global message search across all conversations
- **Given** a user wants to search message content
- **When** they use the sidebar search
- **Then** only conversation names and registered users are searched—not message contents from other conversations
