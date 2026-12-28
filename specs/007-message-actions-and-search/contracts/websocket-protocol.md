# WebSocket Protocol Contract: Message Actions and Search

**Feature**: `007-message-actions-and-search` | **Date**: 2026-12-28 | **Spec**: [spec.md](spec.md)

Extends `004`–`006` `v: 1` JSON WebSocket events (`WS /api/v1/ws?ticket=...`) by activating the `message_edited` and `message_deleted` events (previously registered as seams in `004`) and adding optional `quoted_message` and `last_message_is_deleted` fields to existing payloads. Zero protocol version bump (`v: 1` remains backward-compatible).

---

## 1. Activated Events

### 1.1. `message_edited`

Published post-commit strictly to each authorized participant who can currently see the edited message (`visible_only_to_user_id` and `cleared_at` respected), including all active tabs/devices of the author (`INV-8`, `FR-003`, `FR-013`, `FR-017`, `FR-024`). Never emitted for identical-text no-op edits.

```json
{
  "v": 1,
  "type": "message_edited",
  "event_id": "uuid",
  "occurred_at": "2026-12-28T14:05:12Z",
  "payload": {
    "conversation_id": "uuid",
    "message": {
      "id": "uuid",
      "seq": 42,
      "body": "Updated plain text message",
      "edited_at": "2026-12-28T14:05:12Z"
    },
    "affected_reply_ids": ["uuid-reply-1", "uuid-reply-2"],
    "updated_preview": "Updated plain text message"
  }
}
```

- `updated_preview`: Formatted preview string (`format_message_preview(body)`) **only** when the edited message is the recipient viewer's latest visible message in `conversation_id`; `null` otherwise (so editing an older message never overwrites the sidebar preview).
- **Client cache reconciliation (`applyRealtimeServerEvent`)**:
  1. In `["messages", conversation_id]`: update the matching message's `body` and `edited_at`; for every loaded message where `quoted_message?.id === message.id` (or `id` in `affected_reply_ids`), update `quoted_message.body_snippet` (preserving `is_visible_to_viewer === false` as `null`).
  2. In `useDraftStore`: if `replyTargets[conversation_id]?.messageId === message.id`, update `replyTargets[conversation_id].bodySnippet`.
  3. In `CONVERSATIONS_QUERY_KEY` (all filter lists + detail): if `updated_preview !== null`, update `last_message_preview = updated_preview` and `last_message_is_deleted = false` without changing `effective_activity_at` or sidebar sort order.
  4. If in-conversation search is open for `conversation_id`, invalidate `["message-search", conversation_id]`.

---

### 1.2. `message_deleted`

Published post-commit strictly to each authorized participant who can currently see the deleted message, including all active tabs/devices of the author (`INV-2`, `INV-8`, `FR-009`, `FR-013`, `FR-017`, `FR-024`).

```json
{
  "v": 1,
  "type": "message_deleted",
  "event_id": "uuid",
  "occurred_at": "2026-12-28T14:10:00Z",
  "payload": {
    "conversation_id": "uuid",
    "message_id": "uuid",
    "seq": 42,
    "deleted_placeholder": "This message was deleted",
    "affected_reply_ids": ["uuid-reply-1", "uuid-reply-2"],
    "updated_preview": "This message was deleted"
  }
}
```

- `updated_preview`: `"This message was deleted"` **only** when the deleted message is the recipient viewer's latest visible message in `conversation_id`; `null` otherwise.
- **Client cache reconciliation (`applyRealtimeServerEvent`)**:
  1. In `["messages", conversation_id]`: update the matching message to `body = deleted_placeholder`, `is_deleted = true`, `deleted_at = event.occurred_at`, `edited_at = null`. For every loaded message where `quoted_message?.id === message_id` (or `id` in `affected_reply_ids`), update `quoted_message.is_deleted = true` and `quoted_message.body_snippet = null`.
  2. In `useDraftStore`: if `replyTargets[conversation_id]?.messageId === message_id`, clear the reply target (`clearReplyTarget(conversation_id)`) so the user cannot submit a reply quoting a just-deleted message.
  3. In `CONVERSATIONS_QUERY_KEY` (all filter lists + detail): if `updated_preview !== null`, update `last_message_preview = updated_preview` and `last_message_is_deleted = true` (suppressing `"You: "` prefix in `ShellSidebar`) without changing `effective_activity_at` or sidebar sort order.
  4. If in-conversation search is open for `conversation_id`, invalidate `["message-search", conversation_id]` so the deleted message is immediately removed from search results.

---

## 2. Additive Updates to Existing Events

### 2.1. `message_created`

- `payload.message` (`MessageItemPayload`) adds optional `quoted_message: QuotedMessagePayload | null` (projected per viewer so `is_visible_to_viewer` and `body_snippet` respect each viewer's clear cutoff).
- `payload.conversation` (`ConversationSnapshotPayload`) adds `last_message_is_deleted: bool = False` and `can_modify_messages: bool = True`.
- Delivery isolation (`006` `INV-3`): When a blocked user sends a quoted reply in a blocked DM, `message_created` is published **strictly** to the blocked sender (`viewer_id == sender_id`), never to the blocker.

### 2.2. `dm_unhidden`

- `payload.conversation` (`ConversationSnapshotPayload`) includes additive `last_message_is_deleted` and `can_modify_messages`.

### 2.3. `user_blocked` / `user_unblocked`

- On `user_blocked` (acting user only): client cache helper sets `can_modify_messages = false` on the DM summary with `blocked_user.id` and clears both text draft and reply target for that conversation (`FR-018`).
- On `user_unblocked` (acting user only): client refetches/updates conversation summary so `can_modify_messages` reflects authoritative bidirectional state (in case mutual block is still active).
- Zero events are ever sent to the blocked user (`006` `INV-2`, `007` `INV-4`).
