import { QueryClient, type InfiniteData } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CONVERSATIONS_QUERY_KEY } from "@/features/conversations/api";
import type { ConversationListResponse } from "@/features/conversations/types";
import { getMessagesQueryKey } from "@/features/messaging/api";
import type { MessagePageResponse } from "@/features/messaging/types";
import { useRealtimeControlStore } from "@/features/realtime/control-store";
import { usePresenceTypingStore } from "@/features/realtime/presence-typing-store";
import {
  applyRealtimeServerEvent,
  parseRealtimeServerEvent,
} from "@/features/realtime/event-handlers";
import { useAuthStore } from "@/lib/auth-store";

describe("realtime presence, typing, and receipt events", () => {
  beforeEach(() => {
    useRealtimeControlStore.getState().reset();
    useAuthStore.setState({
      status: "authenticated",
      user: {
        id: "user-self",
        display_name: "Self User",
        username: "self_user",
        email: "self@example.com",
        created_at: "2026-12-30T10:00:00Z",
        updated_at: "2026-12-30T10:00:00Z",
      },
      accessToken: "token",
    });
  });

  it("parses valid v1 presence_updated, typing_updated, and message_receipt_updated events", () => {
    const presenceEvent = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "presence_updated",
        event_id: "e-1",
        occurred_at: "2026-12-30T14:05:00Z",
        payload: {
          user_id: "user-b",
          presence: { is_online: false, last_seen_at: "2026-12-30T14:05:00Z" },
        },
      }),
    );
    expect(presenceEvent?.type).toBe("presence_updated");

    const suppressedPresence = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "presence_updated",
        event_id: "e-2",
        occurred_at: "2026-12-30T14:05:01Z",
        payload: {
          user_id: "user-b",
          presence: null,
        },
      }),
    );
    expect(suppressedPresence?.type).toBe("presence_updated");

    const typingEvent = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "typing_updated",
        event_id: "e-3",
        occurred_at: "2026-12-30T14:05:02Z",
        payload: {
          conversation_id: "conv-1",
          typers: [{ user_id: "user-b", display_name: "Alex" }],
        },
      }),
    );
    expect(typingEvent?.type).toBe("typing_updated");

    const receiptEvent = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "message_receipt_updated",
        event_id: "e-4",
        occurred_at: "2026-12-30T14:05:03Z",
        payload: {
          conversation_id: "conv-1",
          updates: [{ message_id: "msg-1", seq: 10, receipt_status: "read" }],
        },
      }),
    );
    expect(receiptEvent?.type).toBe("message_receipt_updated");
  });

  it("rejects malformed presence, typing, and receipt payloads", () => {
    expect(
      parseRealtimeServerEvent(
        JSON.stringify({
          v: 1,
          type: "presence_updated",
          event_id: "e-bad-1",
          occurred_at: "2026-12-30T14:05:00Z",
          payload: { user_id: "" },
        }),
      ),
    ).toBeNull();

    expect(
      parseRealtimeServerEvent(
        JSON.stringify({
          v: 1,
          type: "typing_updated",
          event_id: "e-bad-2",
          occurred_at: "2026-12-30T14:05:00Z",
          payload: { conversation_id: "conv-1", typers: "not-an-array" },
        }),
      ),
    ).toBeNull();

    expect(
      parseRealtimeServerEvent(
        JSON.stringify({
          v: 1,
          type: "message_receipt_updated",
          event_id: "e-bad-3",
          occurred_at: "2026-12-30T14:05:00Z",
          payload: { conversation_id: "conv-1", updates: "not-an-array" },
        }),
      ),
    ).toBeNull();
  });

  it("reconciles presence_updated in store and DM conversation caches", async () => {
    const storeModule = await import("@/features/realtime/presence-typing-store");
    const store = storeModule.usePresenceTypingStore;
    store.getState().reset();

    const queryClient = new QueryClient();
    const listData: ConversationListResponse = {
      items: [
        {
          id: "dm-1",
          type: "dm",
          title: "Alex",
          partner: { id: "user-b", display_name: "Alex", username: "alex" },
          created_at: "2026-12-30T10:00:00Z",
          last_message_at: null,
        },
      ],
    };
    queryClient.setQueryData([...CONVERSATIONS_QUERY_KEY, "all"], listData);

    const onlineEvent = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "presence_updated",
        event_id: "p-1",
        occurred_at: "2026-12-30T14:05:00Z",
        payload: {
          user_id: "user-b",
          presence: { is_online: true, last_seen_at: null },
        },
      }),
    )!;
    applyRealtimeServerEvent(queryClient, onlineEvent);

    expect(store.getState().presenceByUserId["user-b"]).toEqual({
      isOnline: true,
      lastSeenAt: null,
    });
    const updatedList = queryClient.getQueryData<ConversationListResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "all",
    ]);
    expect(updatedList?.items[0]).toMatchObject({
      partner_presence: { is_online: true, last_seen_at: null },
    });

    // Block suppression sets presence to null.
    const suppressedEvent = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "presence_updated",
        event_id: "p-2",
        occurred_at: "2026-12-30T14:06:00Z",
        payload: { user_id: "user-b", presence: null },
      }),
    )!;
    applyRealtimeServerEvent(queryClient, suppressedEvent);
    expect(store.getState().presenceByUserId["user-b"]).toBeNull();
  });

  it("filters out currentUserId in typing_updated, clears typer on message_created, and resets on clear", async () => {
    const storeModule = await import("@/features/realtime/presence-typing-store");
    const store = storeModule.usePresenceTypingStore;
    store.getState().reset();

    const queryClient = new QueryClient();
    const typingEvent = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "typing_updated",
        event_id: "t-1",
        occurred_at: "2026-12-30T14:05:00Z",
        payload: {
          conversation_id: "conv-1",
          typers: [
            { user_id: "user-self", display_name: "Self User" },
            { user_id: "user-b", display_name: "Alex" },
          ],
        },
      }),
    )!;
    applyRealtimeServerEvent(queryClient, typingEvent);

    expect(store.getState().typingByConversationId["conv-1"]).toEqual([
      { userId: "user-b", displayName: "Alex" },
    ]);

    const messageCreated = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "message_created",
        event_id: "m-1",
        occurred_at: "2026-12-30T14:05:05Z",
        payload: {
          conversation: {
            id: "conv-1",
            type: "dm",
            title: "Alex",
            partner: { id: "user-b", display_name: "Alex", username: "alex" },
            created_at: "2026-12-30T10:00:00Z",
            last_message_at: "2026-12-30T14:05:05Z",
            effective_activity_at: "2026-12-30T14:05:05Z",
            last_message_preview: "Hi",
            last_message_sender_id: "user-b",
            unread_count: 1,
            first_unread_seq: 1,
            last_read_seq: 0,
          },
          message: {
            id: "msg-1",
            seq: 1,
            conversation_id: "conv-1",
            sender_id: "user-b",
            sender_display_name: "Alex",
            body: "Hi",
            created_at: "2026-12-30T14:05:05Z",
          },
        },
      }),
    )!;
    applyRealtimeServerEvent(queryClient, messageCreated);

    expect(store.getState().typingByConversationId["conv-1"]).toEqual([]);

    store.getState().reset();
    expect(store.getState().presenceByUserId).toEqual({});
    expect(store.getState().typingByConversationId).toEqual({});
  });

  it("enforces monotonic receipt_status cache updates and clears on message_deleted", () => {
    const queryClient = new QueryClient();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
    const messagesKey = getMessagesQueryKey("conv-1");
    const initial: InfiniteData<MessagePageResponse, string | undefined> = {
      pageParams: [undefined],
      pages: [
        {
          items: [
            {
              id: "msg-1",
              seq: 1,
              conversation_id: "conv-1",
              sender_id: "user-self",
              sender_display_name: "Self User",
              body: "Hello",
              created_at: "2026-12-30T14:00:00Z",
              receipt_status: "delivered",
            } as MessagePageResponse["items"][number],
          ],
          has_more: false,
          next_cursor: null,
        },
      ],
    };
    queryClient.setQueryData(messagesKey, initial);

    // Attempt backward regression delivered -> sent must be ignored.
    const regress = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "message_receipt_updated",
        event_id: "r-1",
        occurred_at: "2026-12-30T14:01:00Z",
        payload: {
          conversation_id: "conv-1",
          updates: [{ message_id: "msg-1", seq: 1, receipt_status: "sent" }],
        },
      }),
    )!;
    applyRealtimeServerEvent(queryClient, regress);

    const afterRegress =
      queryClient.getQueryData<InfiniteData<MessagePageResponse, string | undefined>>(messagesKey);
    expect(
      (afterRegress?.pages[0]?.items[0] as unknown as Record<string, unknown>)?.receipt_status,
    ).toBe("delivered");

    // Forward transition delivered -> read succeeds and invalidates message-details.
    const advance = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "message_receipt_updated",
        event_id: "r-2",
        occurred_at: "2026-12-30T14:02:00Z",
        payload: {
          conversation_id: "conv-1",
          updates: [{ message_id: "msg-1", seq: 1, receipt_status: "read" }],
        },
      }),
    )!;
    applyRealtimeServerEvent(queryClient, advance);

    const afterAdvance =
      queryClient.getQueryData<InfiniteData<MessagePageResponse, string | undefined>>(messagesKey);
    expect(
      (afterAdvance?.pages[0]?.items[0] as unknown as Record<string, unknown>)?.receipt_status,
    ).toBe("read");
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: ["message-details", "conv-1", "msg-1"],
    });

    // Deleting the message clears receipt_status to null and notifies drawer handler.
    const deletedSpy = vi.fn();
    (
      useRealtimeControlStore.getState() as unknown as {
        registerMessageDetailsDeletedHandler?: (
          handler: ((conversationId: string, messageId: string) => void) | null,
        ) => void;
      }
    ).registerMessageDetailsDeletedHandler?.(deletedSpy);

    const deletedEvent = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "message_deleted",
        event_id: "d-1",
        occurred_at: "2026-12-30T14:03:00Z",
        payload: {
          conversation_id: "conv-1",
          message_id: "msg-1",
          seq: 1,
          deleted_placeholder: "This message was deleted",
          affected_reply_ids: [],
          updated_preview: "This message was deleted",
        },
      }),
    )!;
    applyRealtimeServerEvent(queryClient, deletedEvent);

    const afterDelete =
      queryClient.getQueryData<InfiniteData<MessagePageResponse, string | undefined>>(messagesKey);
    expect(
      (afterDelete?.pages[0]?.items[0] as unknown as Record<string, unknown>)?.receipt_status,
    ).toBeNull();
    expect(deletedSpy).toHaveBeenCalledWith("conv-1", "msg-1");
  });

  it("clears typing per conversation, clears all typing, and dispatches WS frames when sender is set", async () => {
    const { usePresenceTypingStore } = await import("@/features/realtime/presence-typing-store");
    const store = usePresenceTypingStore;
    store.getState().reset();

    expect(
      store.getState().sendWsFrame({
        v: 1,
        type: "typing_stop",
        payload: { conversation_id: "conv-1" },
      }),
    ).toBe(false);

    const sender = vi.fn().mockReturnValue(true);
    store.getState().setWsFrameSender(sender);
    const startFrame = {
      v: 1 as const,
      type: "typing_start" as const,
      payload: { conversation_id: "conv-1" },
    };
    expect(store.getState().sendWsFrame(startFrame)).toBe(true);
    expect(sender).toHaveBeenCalledWith(startFrame);

    store.getState().setTypers("conv-1", [{ userId: "u-1", displayName: "One" }]);
    store.getState().setTypers("conv-2", [{ userId: "u-2", displayName: "Two" }]);
    store.getState().clearTypingForConversation("missing");
    store.getState().clearTypingForConversation("conv-1");
    expect(store.getState().typingByConversationId["conv-1"]).toBeUndefined();
    expect(store.getState().typingByConversationId["conv-2"]).toEqual([
      { userId: "u-2", displayName: "Two" },
    ]);

    store.getState().removeTyper("conv-2", "nonexistent");
    store.getState().removeTyper("conv-2", "u-2");
    expect(store.getState().typingByConversationId["conv-2"]).toEqual([]);

    store.getState().setTypers("conv-3", [{ userId: "u-3", displayName: "Three" }]);
    store.getState().clearAllTyping();
    expect(store.getState().typingByConversationId).toEqual({});
  });

  it("preserves cached partner_presence when message_created omits it and clears when explicitly null", () => {
    const queryClient = new QueryClient();
    const initialPresence = { is_online: true, last_seen_at: null };
    const dmSummary = {
      id: "dm-1",
      type: "dm" as const,
      title: "Alex",
      partner: { id: "user-b", display_name: "Alex", username: "alex" },
      created_at: "2026-12-30T10:00:00Z",
      last_message_at: "2026-12-30T14:00:00Z",
      partner_presence: initialPresence,
    };
    queryClient.setQueryData<ConversationListResponse>([...CONVERSATIONS_QUERY_KEY, "all"], {
      items: [dmSummary],
    });
    queryClient.setQueryData([...CONVERSATIONS_QUERY_KEY, "detail", "dm-1"], dmSummary);

    const omittedPresenceEvent = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "message_created",
        event_id: "m-omit",
        occurred_at: "2026-12-30T14:05:05Z",
        payload: {
          conversation: {
            id: "dm-1",
            type: "dm",
            title: "Alex",
            partner: { id: "user-b", display_name: "Alex", username: "alex" },
            created_at: "2026-12-30T10:00:00Z",
            last_message_at: "2026-12-30T14:05:05Z",
            effective_activity_at: "2026-12-30T14:05:05Z",
            last_message_preview: "Ping",
            last_message_sender_id: "user-b",
            unread_count: 1,
            first_unread_seq: 1,
            last_read_seq: 0,
          },
          message: {
            id: "msg-omit",
            seq: 1,
            conversation_id: "dm-1",
            sender_id: "user-b",
            sender_display_name: "Alex",
            body: "Ping",
            created_at: "2026-12-30T14:05:05Z",
          },
        },
      }),
    )!;
    applyRealtimeServerEvent(queryClient, omittedPresenceEvent);

    const listAfterOmit = queryClient.getQueryData<ConversationListResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "all",
    ]);
    expect(listAfterOmit?.items[0]?.partner_presence).toEqual(initialPresence);
    expect(
      queryClient.getQueryData<{ partner_presence?: unknown }>([
        ...CONVERSATIONS_QUERY_KEY,
        "detail",
        "dm-1",
      ])?.partner_presence,
    ).toEqual(initialPresence);

    const nullPresenceEvent = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "message_created",
        event_id: "m-null",
        occurred_at: "2026-12-30T14:06:05Z",
        payload: {
          conversation: {
            id: "dm-1",
            type: "dm",
            title: "Alex",
            partner: { id: "user-b", display_name: "Alex", username: "alex" },
            created_at: "2026-12-30T10:00:00Z",
            last_message_at: "2026-12-30T14:06:05Z",
            effective_activity_at: "2026-12-30T14:06:05Z",
            last_message_preview: "Blocked",
            last_message_sender_id: "user-self",
            unread_count: 0,
            first_unread_seq: null,
            last_read_seq: 1,
            partner_presence: null,
          },
          message: {
            id: "msg-null",
            seq: 2,
            conversation_id: "dm-1",
            sender_id: "user-self",
            sender_display_name: "Self User",
            body: "Blocked",
            created_at: "2026-12-30T14:06:05Z",
          },
        },
      }),
    )!;
    applyRealtimeServerEvent(queryClient, nullPresenceEvent);

    const listAfterNull = queryClient.getQueryData<ConversationListResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "all",
    ]);
    expect(listAfterNull?.items[0]?.partner_presence).toBeNull();
    expect(
      queryClient.getQueryData<{ partner_presence?: unknown }>([
        ...CONVERSATIONS_QUERY_KEY,
        "detail",
        "dm-1",
      ])?.partner_presence,
    ).toBeNull();
  });

  it("clears stale Zustand presence on clearAllPresence after reconnect", () => {
    const store = usePresenceTypingStore.getState();
    store.reset();
    store.setPresence("user-b", { is_online: true, last_seen_at: null });
    expect(usePresenceTypingStore.getState().presenceByUserId["user-b"]).toEqual({
      is_online: true,
      last_seen_at: null,
    });

    usePresenceTypingStore.getState().clearAllPresence();
    expect(usePresenceTypingStore.getState().presenceByUserId).toEqual({});
    expect("user-b" in usePresenceTypingStore.getState().presenceByUserId).toBe(false);
  });
});
