# Contract: Reusable Message Feed Integration Seam (`003-direct-messages-and-text-core`)

**Date**: 2026-12-26  
**Module**: `frontend/src/features/messaging/components/MessageFeed.tsx`  
**Scope**: Pure props-driven React component seam enabling verification of group sender-label and centered system-notice visual anatomy (`FR-022`, `FR-025`, `FR-026`, `INV-5`, `INV-6`) during Sprint 2 without exposing synthetic groups to real production users.

---

## 1. Public TypeScript Interface

```ts
export type ConversationKind = "dm" | "group";

export interface UserMessageFeedItem {
  readonly kind: "user_message";
  readonly id: string;
  readonly seq: number;
  readonly senderId: string;
  readonly senderDisplayName: string;
  readonly body: string;
  readonly createdAt: string; // ISO-8601 UTC timestamp
}

export interface SystemNoticeFeedItem {
  readonly kind: "system_notice";
  readonly id: string;
  readonly seq: number;
  readonly text: string;
  readonly createdAt: string; // ISO-8601 UTC timestamp
}

export type FeedItem = UserMessageFeedItem | SystemNoticeFeedItem;

export interface MessageFeedProps {
  readonly conversationType: ConversationKind;
  readonly currentUserId: string;
  readonly items: readonly FeedItem[];
  readonly hasMore?: boolean;
  readonly isLoadingOlder?: boolean;
  readonly onLoadOlder?: () => void;
  readonly emptyPrompt?: string;
  readonly now?: Date; // Optional deterministic clock for unit tests
}
```

---

## 2. Rendering Invariants (`INV-5`, `FR-022`–`FR-026`)

| Item Type | `conversationType` | Author vs `currentUserId` | Alignment | Sender `display_name` Shown? | Time Displayed? |
| --- | --- | --- | --- | --- | --- |
| `user_message` | `"dm"` | `senderId === currentUserId` | Right | **No** | Yes (24-hour `HH:MM` + inspectable full date/time) |
| `user_message` | `"dm"` | `senderId !== currentUserId` | Left | **No** | Yes (24-hour `HH:MM` + inspectable full date/time) |
| `user_message` | `"group"` | `senderId === currentUserId` | Right | **No** | Yes (24-hour `HH:MM` + inspectable full date/time) |
| `user_message` | `"group"` | `senderId !== currentUserId` | Left | **Yes** (`truncate whitespace-pre`, above body) | Yes (24-hour `HH:MM` + inspectable full date/time) |
| `system_notice` | `"group"` | N/A | Center (distinct pill/banner) | **No** | No bubble timestamp (participates in chronological order & day separators) |

- **Chronological ordering**: Caller passes `items` sorted ascending `(createdAt ASC, seq ASC)`. Component groups consecutive items by viewer local calendar day and inserts a centered `DaySeparator` (`"Today"`, `"Yesterday"`, or `"21 December 2026"`) before the first item and whenever the local calendar day changes.
- **Zero prohibited UI**: No reaction buttons, no edit/delete menus (`007`), no reply buttons (`007`), no read receipts (`010`), no link previews, no media containers.
- **No synthetic production routes**: In `003`, production code passes only `conversationType="dm"` and `UserMessageFeedItem[]` derived from real PostgreSQL API responses (`GET /api/v1/conversations/{id}/messages`). Group sender-label and `system_notice` variants are verified strictly via Vitest component tests importing `<MessageFeed>` directly.
- **Forward compatibility (`008-groups-creation-and-membership`)**: Group conversations pass `conversationType="group"` with real persisted `user_message` and `system_notice` rows without changing `<MessageFeed>`'s core layout or accessibility contract.
