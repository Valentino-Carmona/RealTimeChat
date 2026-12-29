import { type InfiniteData, QueryClient } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";
import type { ConversationListResponse } from "@/features/conversations/types";
import type { MessagePageResponse } from "@/features/messaging/types";
import {
  applyGroupUpdatedSeam,
  applyMessageDeletedSeam,
  applyMessageEditedSeam,
  applyRealtimeServerEvent,
  parseRealtimeServerEvent,
} from "@/features/realtime/event-handlers";
import type {
  GroupUpdatedEvent,
  MessageCreatedEvent,
  MessageDeletedEvent,
  MessageEditedEvent,
  ReadStateUpdatedEvent,
} from "@/features/realtime/types";

function makeMessageCreatedEvent(overrides?: Partial<MessageCreatedEvent["payload"]>): MessageCreatedEvent {
  return {
    v: 1,
    type: "message_created",
    event_id: "evt-1",
    occurred_at: "2026-12-26T12:15:00Z",
    payload: {
      conversation: {
        id: "conv-b",
        type: "dm",
        title: "Bob Martin",
        partner: { id: "user-b", display_name: "Bob Martin", username: "bob_m" },
        created_at: "2026-12-26T10:00:00Z",
        last_message_at: "2026-12-26T12:15:00Z",
        effective_activity_at: "2026-12-26T12:15:00Z",
        last_message_preview: "Hey there!",
        last_message_sender_id: "user-b",
        unread_count: 1,
        first_unread_seq: 2,
        last_read_seq: 1,
      },
      message: {
        id: "msg-2",
        seq: 2,
        conversation_id: "conv-b",
        sender_id: "user-b",
        sender_display_name: "Bob Martin",
        body: "Hey there!",
        created_at: "2026-12-26T12:15:00Z",
      },
      ...overrides,
    },
  };
}

describe("realtime event handlers", () => {
  it("ignores unknown event types and unsupported protocol versions safely", () => {
    expect(parseRealtimeServerEvent(JSON.stringify({ v: 2, type: "message_created", payload: {} }))).toBeNull();
    expect(parseRealtimeServerEvent(JSON.stringify({ v: 1, type: "unknown_future_event", payload: {} }))).toBeNull();
    expect(parseRealtimeServerEvent("not-json")).toBeNull();
    expect(parseRealtimeServerEvent(JSON.stringify({ v: 1, type: "pong", event_id: "e", occurred_at: "t", payload: {} }))).toEqual({
      v: 1,
      type: "pong",
      event_id: "e",
      occurred_at: "t",
      payload: {},
    });
    expect(parseRealtimeServerEvent(JSON.stringify({ v: 1, type: "message_created" }))).toBeNull();
    expect(parseRealtimeServerEvent(JSON.stringify({ v: 1, type: "message_created", payload: null }))).toBeNull();
    expect(parseRealtimeServerEvent(JSON.stringify({ v: 1, type: "message_created", payload: { conversation: {} } }))).toBeNull();
    expect(parseRealtimeServerEvent(JSON.stringify({ v: 1, type: "read_state_updated", payload: { conversation_id: "c1" } }))).toBeNull();
    expect(parseRealtimeServerEvent(JSON.stringify({ v: 1, type: "message_edited", payload: {} }))).toBeNull();
    expect(parseRealtimeServerEvent(JSON.stringify({ v: 1, type: "message_deleted", payload: { conversation_id: "c1" } }))).toBeNull();
    expect(parseRealtimeServerEvent(JSON.stringify({ v: 1, type: "group_updated", payload: { conversation_id: "c1" } }))).toBeNull();
  });

  it("handles message_created with deduplication, top reorder, and live Unread insert", () => {
    const queryClient = new QueryClient();
    const convA = {
      id: "conv-a",
      type: "dm" as const,
      title: "Alice",
      partner: { id: "user-a", display_name: "Alice", username: "alice" },
      created_at: "2026-12-26T09:00:00Z",
      last_message_at: "2026-12-26T11:00:00Z",
      effective_activity_at: "2026-12-26T11:00:00Z",
      last_message_preview: "Older",
      last_message_sender_id: "user-a",
      unread_count: 0,
      first_unread_seq: null,
      last_read_seq: 1,
    };
    const convB = {
      id: "conv-b",
      type: "dm" as const,
      title: "Bob Martin",
      partner: { id: "user-b", display_name: "Bob Martin", username: "bob_m" },
      created_at: "2026-12-26T10:00:00Z",
      last_message_at: "2026-12-26T10:30:00Z",
      effective_activity_at: "2026-12-26T10:30:00Z",
      last_message_preview: "First",
      last_message_sender_id: "user-b",
      unread_count: 0,
      first_unread_seq: null,
      last_read_seq: 1,
    };

    queryClient.setQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      ["conversations", "all"],
      { pages: [{ items: [convA, convB] }], pageParams: [undefined] },
    );
    queryClient.setQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      ["conversations", "dm"],
      { pages: [{ items: [convA, convB] }], pageParams: [undefined] },
    );
    queryClient.setQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      ["conversations", "unread"],
      { pages: [{ items: [] }], pageParams: [undefined] },
    );
    queryClient.setQueryData<ConversationListResponse>(["conversations"], {
      items: [convA, convB],
    });
    queryClient.setQueryData(["conversations", "detail", "conv-b"], convB);
    queryClient.setQueryData<InfiniteData<MessagePageResponse, string | undefined>>(
      ["messages", "conv-b"],
      {
        pages: [{ items: [], has_more: false, next_cursor: null }],
        pageParams: [undefined],
      },
    );

    const event = makeMessageCreatedEvent();
    applyRealtimeServerEvent(queryClient, event);
    // Applying the same message again must deduplicate cleanly.
    applyRealtimeServerEvent(queryClient, event);

    const allData = queryClient.getQueryData<InfiniteData<ConversationListResponse, string | undefined>>([
      "conversations",
      "all",
    ]);
    expect(allData?.pages[0]?.items.map((c) => c.id)).toEqual(["conv-b", "conv-a"]);

    const unreadData = queryClient.getQueryData<InfiniteData<ConversationListResponse, string | undefined>>([
      "conversations",
      "unread",
    ]);
    expect(unreadData?.pages[0]?.items.map((c) => c.id)).toEqual(["conv-b"]);

    const flatData = queryClient.getQueryData<ConversationListResponse>(["conversations"]);
    expect(flatData?.items.map((c) => c.id)).toEqual(["conv-b", "conv-a"]);

    expect(queryClient.getQueryData(["conversations", "detail", "conv-b"])).toMatchObject({
      id: "conv-b",
      last_message_preview: "Hey there!",
      unread_count: 1,
      first_unread_seq: 2,
    });

    const msgs = queryClient.getQueryData<InfiniteData<MessagePageResponse, string | undefined>>([
      "messages",
      "conv-b",
    ]);
    expect(msgs?.pages[0]?.items).toHaveLength(1);
    expect(msgs?.pages[0]?.items[0]?.id).toBe("msg-2");
  });

  it("handles read_state_updated by clearing unread across cached filters and Unread tab", () => {
    const queryClient = new QueryClient();
    const conv = {
      id: "conv-b",
      type: "dm" as const,
      title: "Bob Martin",
      partner: { id: "user-b", display_name: "Bob Martin", username: "bob_m" },
      created_at: "2026-12-26T10:00:00Z",
      last_message_at: "2026-12-26T12:15:00Z",
      effective_activity_at: "2026-12-26T12:15:00Z",
      last_message_preview: "Hey!",
      last_message_sender_id: "user-b",
      unread_count: 3,
      first_unread_seq: 1,
      last_read_seq: 0,
    };

    queryClient.setQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      ["conversations", "all"],
      { pages: [{ items: [conv] }], pageParams: [undefined] },
    );
    queryClient.setQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      ["conversations", "unread"],
      { pages: [{ items: [conv] }], pageParams: [undefined] },
    );
    queryClient.setQueryData(["conversations", "detail", "conv-b"], conv);

    const readEvent: ReadStateUpdatedEvent = {
      v: 1,
      type: "read_state_updated",
      event_id: "evt-read",
      occurred_at: "2026-12-26T12:16:00Z",
      payload: {
        conversation_id: "conv-b",
        last_read_seq: 3,
        unread_count: 0,
        first_unread_seq: null,
        last_read_at: "2026-12-26T12:16:00Z",
      },
    };
    applyRealtimeServerEvent(queryClient, readEvent);

    const allItem = queryClient.getQueryData<InfiniteData<ConversationListResponse, string | undefined>>([
      "conversations",
      "all",
    ])?.pages[0]?.items[0];
    expect(allItem).toMatchObject({ unread_count: 0, first_unread_seq: null, last_read_seq: 3 });

    const unreadItems = queryClient.getQueryData<InfiniteData<ConversationListResponse, string | undefined>>([
      "conversations",
      "unread",
    ])?.pages[0]?.items;
    expect(unreadItems).toEqual([]);

    expect(queryClient.getQueryData(["conversations", "detail", "conv-b"])).toMatchObject({
      unread_count: 0,
      first_unread_seq: null,
      last_read_seq: 3,
    });
  });

  it("supports message_edited, message_deleted (with quoted preview seam), and group_updated seam reducers", () => {
    const editedEvent: MessageEditedEvent = {
      v: 1,
      type: "message_edited",
      event_id: "evt-edit",
      occurred_at: "2026-12-26T12:16:00Z",
      payload: {
        conversation_id: "conv-g",
        message: {
          id: "msg-10",
          seq: 10,
          body: "Edited text",
          edited_at: "2026-12-26T12:16:00Z",
        },
        affected_reply_ids: ["msg-11"],
        updated_preview: "Edited text",
      },
    };
    const editedState = applyMessageEditedSeam(
      {
        messages: [
          { id: "msg-10", seq: 10, body: "Original", editedAt: null, isDeleted: false, quotedPreview: null },
          { id: "msg-11", seq: 11, body: "Reply", editedAt: null, isDeleted: false, quotedMessageId: "msg-10", quotedPreview: "Original" },
        ],
        sidebarPreview: "Original",
      },
      editedEvent,
    );
    expect(editedState.messages[0]).toMatchObject({ body: "Edited text", editedAt: "2026-12-26T12:16:00Z" });
    expect(editedState.messages[1]?.quotedPreview).toBe("Edited text");
    expect(editedState.sidebarPreview).toBe("Edited text");

    const deletedEvent: MessageDeletedEvent = {
      v: 1,
      type: "message_deleted",
      event_id: "evt-del",
      occurred_at: "2026-12-26T12:17:00Z",
      payload: {
        conversation_id: "conv-g",
        message_id: "msg-10",
        seq: 10,
        deleted_placeholder: "This message was deleted",
        affected_reply_ids: ["msg-11"],
        updated_preview: "This message was deleted",
      },
    };
    const deletedState = applyMessageDeletedSeam(editedState, deletedEvent);
    expect(deletedState.messages[0]).toMatchObject({
      body: "This message was deleted",
      isDeleted: true,
    });
    expect(deletedState.messages[1]?.quotedPreview).toBe("This message was deleted");
    expect(deletedState.sidebarPreview).toBe("This message was deleted");

    const groupEvent: GroupUpdatedEvent = {
      v: 1,
      type: "group_updated",
      event_id: "evt-grp",
      occurred_at: "2026-12-26T12:18:00Z",
      payload: {
        conversation_id: "conv-g",
        action: "renamed",
        group_name: "Design Team",
        read_only_for_viewer: true,
        system_notice: {
          id: "sys-1",
          seq: 12,
          text: "Alice renamed the group to Design Team",
          created_at: "2026-12-26T12:18:00Z",
        },
        effective_activity_at: "2026-12-26T12:18:00Z",
        affected_user_ids: ["user-a"],
      },
    };
    const groupState = applyGroupUpdatedSeam(
      {
        title: "Old Group",
        readOnly: false,
        systemNotices: [],
        effectiveActivityAt: "2026-12-26T12:00:00Z",
      },
      groupEvent,
    );
    expect(groupState.title).toBe("Design Team");
    expect(groupState.readOnly).toBe(true);
    expect(groupState.effectiveActivityAt).toBe("2026-12-26T12:18:00Z");
    expect(groupState.systemNotices).toHaveLength(1);
    expect(groupState.systemNotices[0]?.text).toBe("Alice renamed the group to Design Team");

    // Duplicate system notice and null updated_preview preserve existing state cleanly.
    const dupGroupState = applyGroupUpdatedSeam(groupState, groupEvent);
    expect(dupGroupState.systemNotices).toHaveLength(1);

    const noPreviewEdit = applyMessageEditedSeam(editedState, {
      ...editedEvent,
      payload: { ...editedEvent.payload, updated_preview: null },
    });
    expect(noPreviewEdit.sidebarPreview).toBe("Edited text");

    const noPreviewDelete = applyMessageDeletedSeam(deletedState, {
      ...deletedEvent,
      payload: { ...deletedEvent.payload, updated_preview: null },
    });
    expect(noPreviewDelete.sidebarPreview).toBe("This message was deleted");
  });

  it("ignores non-dm or missing-partner message_created payloads safely and handles flat read_state_updated", () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData<ConversationListResponse>(["conversations"], {
      items: [
        {
          id: "conv-flat",
          type: "dm",
          title: "Flat",
          partner: { id: "u-flat", display_name: "Flat", username: "flat" },
          created_at: "2026-12-26T10:00:00Z",
          last_message_at: "2026-12-26T10:00:00Z",
          effective_activity_at: "2026-12-26T10:00:00Z",
          last_message_preview: "Hi",
          last_message_sender_id: "u-flat",
          unread_count: 2,
          first_unread_seq: 1,
          last_read_seq: 0,
        },
      ],
    });

    // Group message_created without partner is safely ignored by DM cache reducer.
    applyRealtimeServerEvent(queryClient, {
      v: 1,
      type: "message_created",
      event_id: "evt-grp-msg",
      occurred_at: "2026-12-26T12:20:00Z",
      payload: {
        conversation: {
          id: "grp-1",
          type: "group",
          title: "Team",
          partner: null,
          created_at: "2026-12-26T10:00:00Z",
          last_message_at: "2026-12-26T12:20:00Z",
          effective_activity_at: "2026-12-26T12:20:00Z",
          last_message_preview: "Yo",
          last_message_sender_id: "u1",
          unread_count: 1,
          first_unread_seq: 1,
          last_read_seq: 0,
        },
        message: {
          id: "m-g1",
          seq: 1,
          conversation_id: "grp-1",
          sender_id: "u1",
          sender_display_name: "One",
          body: "Yo",
          created_at: "2026-12-26T12:20:00Z",
        },
      },
    });

    applyRealtimeServerEvent(queryClient, {
      v: 1,
      type: "read_state_updated",
      event_id: "evt-flat-read",
      occurred_at: "2026-12-26T12:21:00Z",
      payload: {
        conversation_id: "conv-flat",
        last_read_seq: 2,
        unread_count: 0,
        first_unread_seq: null,
        last_read_at: "2026-12-26T12:21:00Z",
      },
    });

    expect(
      queryClient.getQueryData<ConversationListResponse>(["conversations"])?.items.find(
        (item) => item.id === "conv-flat",
      )?.unread_count,
    ).toBe(0);
    expect(
      queryClient.getQueryData<ConversationListResponse>(["conversations"])?.items.find(
        (item) => item.id === "grp-1",
      )?.type,
    ).toBe("group");
  });
});
