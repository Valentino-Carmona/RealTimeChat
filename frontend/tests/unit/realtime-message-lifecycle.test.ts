import { QueryClient, type InfiniteData } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  BLOCKS_QUERY_KEY,
  applyUserBlockedToCache,
  applyUserUnblockedToCache,
} from "@/features/blocking/api";
import { CONVERSATIONS_QUERY_KEY } from "@/features/conversations/api";
import type {
  ConversationListResponse,
  ConversationSummaryResponse,
} from "@/features/conversations/types";
import { getMessagesQueryKey } from "@/features/messaging/api";
import { useDraftStore } from "@/features/messaging/draft-store";
import type { MessagePageResponse } from "@/features/messaging/types";
import { applyRealtimeServerEvent } from "@/features/realtime/event-handlers";
import type {
  MessageDeletedEvent,
  MessageEditedEvent,
} from "@/features/realtime/types";

function makeConversation(
  overrides: Partial<ConversationSummaryResponse> = {},
): ConversationSummaryResponse {
  return {
    id: "conv-1",
    type: "dm",
    partner: {
      id: "user-bob",
      display_name: "Bob Martin",
      username: "bob",
    },
    created_at: "2026-12-28T13:00:00Z",
    last_message_at: "2026-12-28T14:00:00Z",
    effective_activity_at: "2026-12-28T14:00:00Z",
    last_message_preview: "Original text",
    last_message_sender_id: "user-alice",
    unread_count: 0,
    first_unread_seq: null,
    last_read_seq: 1,
    is_hidden: false,
    is_blocked_by_me: false,
    last_message_is_deleted: false,
    can_modify_messages: true,
    ...overrides,
  };
}

function makeMessageEditedEvent(
  overrides: Partial<MessageEditedEvent["payload"]> = {},
): MessageEditedEvent {
  return {
    v: 1,
    type: "message_edited",
    event_id: "evt-1",
    occurred_at: "2026-12-28T14:05:00Z",
    payload: {
      conversation_id: "conv-1",
      message: {
        id: "msg-1",
        seq: 1,
        body: "Updated message text",
        edited_at: "2026-12-28T14:05:00Z",
      },
      affected_reply_ids: ["msg-2"],
      updated_preview: "Updated message text",
      ...overrides,
    },
  };
}

describe("realtime message lifecycle (US-31 message_edited & blocking cache)", () => {
  beforeEach(() => {
    useDraftStore.getState().clearAllDrafts();
  });

  it("updates message cache, referencing quote snippets, draft reply target, and sidebar preview on message_edited", () => {
    const queryClient = new QueryClient();
    const conv = makeConversation();

    queryClient.setQueryData<ConversationListResponse>(
      [...CONVERSATIONS_QUERY_KEY, "all"],
      {
        items: [conv],
        has_more: false,
        next_cursor: null,
      },
    );
    queryClient.setQueryData<ConversationSummaryResponse>(
      [...CONVERSATIONS_QUERY_KEY, "detail", "conv-1"],
      conv,
    );

    const messagesData: InfiniteData<MessagePageResponse, string | undefined> = {
      pages: [
        {
          items: [
            {
              id: "msg-1",
              seq: 1,
              conversation_id: "conv-1",
              sender_id: "user-alice",
              sender_display_name: "Alice",
              body: "Original text",
              created_at: "2026-12-28T14:00:00Z",
              edited_at: null,
              is_deleted: false,
              deleted_at: null,
              quoted_message: null,
            },
            {
              id: "msg-2",
              seq: 2,
              conversation_id: "conv-1",
              sender_id: "user-bob",
              sender_display_name: "Bob",
              body: "Reply to Alice",
              created_at: "2026-12-28T14:01:00Z",
              edited_at: null,
              is_deleted: false,
              deleted_at: null,
              quoted_message: {
                id: "msg-1",
                seq: 1,
                sender_id: "user-alice",
                sender_display_name: "Alice",
                body_snippet: "Original text",
                is_deleted: false,
                is_visible_to_viewer: true,
              },
            },
            {
              id: "msg-3",
              seq: 3,
              conversation_id: "conv-1",
              sender_id: "user-bob",
              sender_display_name: "Bob",
              body: "Cleared quote ref",
              created_at: "2026-12-28T14:02:00Z",
              edited_at: null,
              is_deleted: false,
              deleted_at: null,
              quoted_message: {
                id: "msg-1",
                seq: 1,
                sender_id: "user-alice",
                sender_display_name: "Alice",
                body_snippet: null,
                is_deleted: false,
                is_visible_to_viewer: false,
              },
            },
          ],
          has_more: false,
          next_cursor: null,
        },
      ],
      pageParams: [undefined],
    };
    queryClient.setQueryData(getMessagesQueryKey("conv-1"), messagesData);

    useDraftStore.getState().setReplyTarget("conv-1", {
      messageId: "msg-1",
      seq: 1,
      senderId: "user-alice",
      senderDisplayName: "Alice",
      bodySnippet: "Original text",
    });

    applyRealtimeServerEvent(queryClient, makeMessageEditedEvent());

    const updatedMessages = queryClient.getQueryData<
      InfiniteData<MessagePageResponse, string | undefined>
    >(getMessagesQueryKey("conv-1"));
    const items = updatedMessages!.pages[0]!.items;

    expect(items[0]?.body).toBe("Updated message text");
    expect(items[0]?.edited_at).toBe("2026-12-28T14:05:00Z");
    expect(items[1]?.quoted_message?.body_snippet).toBe("Updated message text");
    // Hidden/cleared quote must never leak text on live edit.
    expect(items[2]?.quoted_message?.body_snippet).toBeNull();

    // Active reply target snippet in draft store is updated live.
    expect(useDraftStore.getState().replyTargets["conv-1"]?.bodySnippet).toBe(
      "Updated message text",
    );

    // Sidebar list and detail previews update without altering effective_activity_at.
    const listCache = queryClient.getQueryData<ConversationListResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "all",
    ]);
    expect(listCache?.items[0]?.last_message_preview).toBe("Updated message text");
    expect(listCache?.items[0]?.last_message_is_deleted).toBe(false);
    expect(listCache?.items[0]?.effective_activity_at).toBe("2026-12-28T14:00:00Z");

    const detailCache = queryClient.getQueryData<ConversationSummaryResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "detail",
      "conv-1",
    ]);
    expect(detailCache?.last_message_preview).toBe("Updated message text");
    expect(detailCache?.last_message_is_deleted).toBe(false);
  });

  it("keeps sidebar preview unchanged when updated_preview is null", () => {
    const queryClient = new QueryClient();
    const conv = makeConversation({ last_message_preview: "Latest reply" });

    queryClient.setQueryData<ConversationListResponse>(
      [...CONVERSATIONS_QUERY_KEY, "all"],
      {
        items: [conv],
        has_more: false,
        next_cursor: null,
      },
    );
    queryClient.setQueryData<ConversationSummaryResponse>(
      [...CONVERSATIONS_QUERY_KEY, "detail", "conv-1"],
      conv,
    );

    applyRealtimeServerEvent(
      queryClient,
      makeMessageEditedEvent({ updated_preview: null }),
    );

    const listCache = queryClient.getQueryData<ConversationListResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "all",
    ]);
    expect(listCache?.items[0]?.last_message_preview).toBe("Latest reply");

    const detailCache = queryClient.getQueryData<ConversationSummaryResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "detail",
      "conv-1",
    ]);
    expect(detailCache?.last_message_preview).toBe("Latest reply");
  });

  it("sets can_modify_messages=false on block and invalidates conversations on unblock", () => {
    const queryClient = new QueryClient();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
    const conv = makeConversation({ can_modify_messages: true });

    queryClient.setQueryData(BLOCKS_QUERY_KEY, { items: [] });
    queryClient.setQueryData<ConversationListResponse>(
      [...CONVERSATIONS_QUERY_KEY, "all"],
      { items: [conv], has_more: false, next_cursor: null },
    );
    queryClient.setQueryData<ConversationSummaryResponse>(
      [...CONVERSATIONS_QUERY_KEY, "detail", "conv-1"],
      conv,
    );
    useDraftStore.getState().setDraft("conv-1", "unsent draft");
    useDraftStore.getState().setReplyTarget("conv-1", {
      messageId: "msg-1",
      seq: 1,
      senderId: "user-bob",
      senderDisplayName: "Bob",
      bodySnippet: "hi",
    });

    applyUserBlockedToCache(queryClient, {
      id: "user-bob",
      display_name: "Bob Martin",
      username: "bob",
      blocked_at: "2026-12-28T14:10:00Z",
    });

    const blockedDetail = queryClient.getQueryData<ConversationSummaryResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "detail",
      "conv-1",
    ]);
    expect(blockedDetail?.is_blocked_by_me).toBe(true);
    expect(blockedDetail?.can_modify_messages).toBe(false);
    expect(useDraftStore.getState().drafts["conv-1"]).toBeUndefined();
    expect(useDraftStore.getState().replyTargets["conv-1"]).toBeUndefined();

    applyUserUnblockedToCache(queryClient, "user-bob");

    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: CONVERSATIONS_QUERY_KEY,
    });
  });

  it("reconciles message_deleted in place, clears editedAt, updates referencing quotes, clears reply target, and marks sidebar preview deleted", () => {
    const queryClient = new QueryClient();
    const conv = makeConversation({ last_message_preview: "Edited text" });

    queryClient.setQueryData<ConversationListResponse>(
      [...CONVERSATIONS_QUERY_KEY, "all"],
      { items: [conv], has_more: false, next_cursor: null },
    );
    queryClient.setQueryData<ConversationSummaryResponse>(
      [...CONVERSATIONS_QUERY_KEY, "detail", "conv-1"],
      conv,
    );

    const messagesData: InfiniteData<MessagePageResponse, string | undefined> = {
      pages: [
        {
          items: [
            {
              id: "msg-1",
              seq: 1,
              conversation_id: "conv-1",
              sender_id: "user-alice",
              sender_display_name: "Alice",
              body: "Edited text",
              created_at: "2026-12-28T14:00:00Z",
              edited_at: "2026-12-28T14:05:00Z",
              is_deleted: false,
              deleted_at: null,
              quoted_message: null,
            },
            {
              id: "msg-2",
              seq: 2,
              conversation_id: "conv-1",
              sender_id: "user-bob",
              sender_display_name: "Bob",
              body: "Reply to Alice",
              created_at: "2026-12-28T14:01:00Z",
              edited_at: null,
              is_deleted: false,
              deleted_at: null,
              quoted_message: {
                id: "msg-1",
                seq: 1,
                sender_id: "user-alice",
                sender_display_name: "Alice",
                body_snippet: "Edited text",
                is_deleted: false,
                is_visible_to_viewer: true,
              },
            },
          ],
          has_more: false,
          next_cursor: null,
        },
      ],
      pageParams: [undefined],
    };
    queryClient.setQueryData(getMessagesQueryKey("conv-1"), messagesData);

    useDraftStore.getState().setReplyTarget("conv-1", {
      messageId: "msg-1",
      seq: 1,
      senderId: "user-alice",
      senderDisplayName: "Alice",
      bodySnippet: "Edited text",
    });

    const event: MessageDeletedEvent = {
      v: 1,
      type: "message_deleted",
      event_id: "evt-del-1",
      occurred_at: "2026-12-28T14:10:00Z",
      payload: {
        conversation_id: "conv-1",
        message_id: "msg-1",
        seq: 1,
        deleted_placeholder: "This message was deleted",
        affected_reply_ids: ["msg-2"],
        updated_preview: "This message was deleted",
      },
    };

    applyRealtimeServerEvent(queryClient, event);

    const updatedMessages = queryClient.getQueryData<
      InfiniteData<MessagePageResponse, string | undefined>
    >(getMessagesQueryKey("conv-1"));
    const items = updatedMessages!.pages[0]!.items;

    expect(items[0]?.body).toBe("This message was deleted");
    expect(items[0]?.is_deleted).toBe(true);
    expect(items[0]?.edited_at).toBeNull();
    expect(items[0]?.deleted_at).toBe("2026-12-28T14:10:00Z");

    expect(items[1]?.quoted_message?.is_deleted).toBe(true);
    expect(items[1]?.quoted_message?.body_snippet).toBeNull();

    // Active reply target pointing to deleted message is cleared.
    expect(useDraftStore.getState().replyTargets["conv-1"]).toBeUndefined();

    // Sidebar list and detail previews update to deleted placeholder without changing activity time.
    const listCache = queryClient.getQueryData<ConversationListResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "all",
    ]);
    expect(listCache?.items[0]?.last_message_preview).toBe("This message was deleted");
    expect(listCache?.items[0]?.last_message_is_deleted).toBe(true);
    expect(listCache?.items[0]?.effective_activity_at).toBe("2026-12-28T14:00:00Z");

    const detailCache = queryClient.getQueryData<ConversationSummaryResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "detail",
      "conv-1",
    ]);
    expect(detailCache?.last_message_preview).toBe("This message was deleted");
    expect(detailCache?.last_message_is_deleted).toBe(true);
  });

  it("keeps sidebar preview unchanged on message_deleted when updated_preview is null", () => {
    const queryClient = new QueryClient();
    const conv = makeConversation({
      last_message_preview: "Newer message",
      last_message_is_deleted: false,
    });

    queryClient.setQueryData<ConversationListResponse>(
      [...CONVERSATIONS_QUERY_KEY, "all"],
      { items: [conv], has_more: false, next_cursor: null },
    );
    queryClient.setQueryData<ConversationSummaryResponse>(
      [...CONVERSATIONS_QUERY_KEY, "detail", "conv-1"],
      conv,
    );

    const event: MessageDeletedEvent = {
      v: 1,
      type: "message_deleted",
      event_id: "evt-del-2",
      occurred_at: "2026-12-28T14:10:00Z",
      payload: {
        conversation_id: "conv-1",
        message_id: "msg-older",
        seq: 1,
        deleted_placeholder: "This message was deleted",
        affected_reply_ids: [],
        updated_preview: null,
      },
    };

    applyRealtimeServerEvent(queryClient, event);

    const listCache = queryClient.getQueryData<ConversationListResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "all",
    ]);
    expect(listCache?.items[0]?.last_message_preview).toBe("Newer message");
    expect(listCache?.items[0]?.last_message_is_deleted).toBe(false);
  });
});
