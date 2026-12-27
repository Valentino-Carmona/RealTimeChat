import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CONVERSATIONS_QUERY_KEY, getConversationsFilterKey } from "@/features/conversations/api";
import type { ConversationListResponse, ConversationSummaryResponse } from "@/features/conversations/types";
import { getMessagesQueryKey } from "@/features/messaging/api";
import { useDraftStore } from "@/features/messaging/draft-store";
import type { MessagePageResponse } from "@/features/messaging/types";
import { useRealtimeControlStore } from "@/features/realtime/control-store";
import {
  applyRealtimeServerEvent,
  parseRealtimeServerEvent,
} from "@/features/realtime/event-handlers";
import type { DmClearedEvent, DmHiddenEvent, DmUnhiddenEvent } from "@/features/realtime/types";
import type { InfiniteData } from "@tanstack/react-query";

function makeConversation(overrides: Partial<ConversationSummaryResponse> = {}): ConversationSummaryResponse {
  return {
    id: "conv-1",
    type: "dm",
    title: "Jordan Lee",
    partner: {
      id: "user-b",
      display_name: "Jordan Lee",
      username: "jordan_l",
    },
    created_at: "2026-12-27T11:00:00Z",
    last_message_at: "2026-12-27T11:50:00Z",
    effective_activity_at: "2026-12-27T11:50:00Z",
    last_message_preview: "See you soon",
    last_message_sender_id: "user-b",
    unread_count: 3,
    first_unread_seq: 8,
    last_read_seq: 7,
    is_hidden: false,
    ...overrides,
  };
}

describe("dm_cleared realtime event handler", () => {
  beforeEach(() => {
    useDraftStore.getState().clearAllDrafts();
    useRealtimeControlStore.getState().reset();
  });

  it("parses valid v1 dm_cleared envelopes and rejects malformed ones", () => {
    const valid = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "dm_cleared",
        event_id: "evt-1",
        occurred_at: "2026-12-27T12:05:10Z",
        payload: {
          conversation_id: "conv-1",
          cleared_at: "2026-12-27T12:05:10.123456Z",
          cleared_before_seq: 10,
          last_read_seq: 10,
          unread_count: 0,
        },
      }),
    );
    expect(valid).not.toBeNull();
    expect(valid?.type).toBe("dm_cleared");

    const invalid = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "dm_cleared",
        event_id: "evt-2",
        occurred_at: "2026-12-27T12:05:10Z",
        payload: {
          conversation_id: "",
        },
      }),
    );
    expect(invalid).toBeNull();
  });

  it("clears preview and unread while preserving sort order, prunes messages safely, discards draft, and bumps clearGeneration", () => {
    const queryClient = new QueryClient();
    const convNewer = makeConversation({
      id: "conv-newer",
      effective_activity_at: "2026-12-27T12:00:00Z",
      last_message_at: "2026-12-27T12:00:00Z",
    });
    const convTarget = makeConversation({
      id: "conv-1",
      effective_activity_at: "2026-12-27T11:50:00Z",
      last_message_at: "2026-12-27T11:50:00Z",
      unread_count: 3,
      first_unread_seq: 8,
      last_read_seq: 7,
      last_message_preview: "See you soon",
      last_message_sender_id: "user-b",
    });

    const listData: InfiniteData<ConversationListResponse, string | undefined> = {
      pages: [{ items: [convNewer, convTarget], has_more: false, next_cursor: null }],
      pageParams: [undefined],
    };
    queryClient.setQueryData(getConversationsFilterKey("all"), listData);
    queryClient.setQueryData(getConversationsFilterKey("unread"), {
      pages: [{ items: [convTarget], has_more: false, next_cursor: null }],
      pageParams: [undefined],
    });
    queryClient.setQueryData([...CONVERSATIONS_QUERY_KEY, "detail", "conv-1"], convTarget);

    // Seed message cache with pre-clear messages (seq 9, 10) and one newer concurrent message (seq 11)
    // sharing the same millisecond prefix as cleared_at to test microsecond-safe seq cutoff.
    const msgData: InfiniteData<MessagePageResponse, string | undefined> = {
      pages: [
        {
          items: [
            {
              id: "m-9",
              seq: 9,
              conversation_id: "conv-1",
              sender_id: "user-b",
              sender_display_name: "Jordan Lee",
              body: "Old 9",
              created_at: "2026-12-27T12:05:10.123455Z",
            },
            {
              id: "m-10",
              seq: 10,
              conversation_id: "conv-1",
              sender_id: "user-b",
              sender_display_name: "Jordan Lee",
              body: "Old 10",
              created_at: "2026-12-27T12:05:10.123456Z",
            },
            {
              id: "m-11",
              seq: 11,
              conversation_id: "conv-1",
              sender_id: "user-b",
              sender_display_name: "Jordan Lee",
              body: "Fresh 11",
              created_at: "2026-12-27T12:05:10.123457Z",
            },
          ],
          has_more: true,
          next_cursor: "old-cursor",
        },
      ],
      pageParams: [undefined],
    };
    queryClient.setQueryData(getMessagesQueryKey("conv-1"), msgData);

    useDraftStore.getState().setDraft("conv-1", "unsent draft");
    useDraftStore.getState().setDraft("conv-newer", "keep this draft");

    const event: DmClearedEvent = {
      v: 1,
      type: "dm_cleared",
      event_id: "evt-clear-1",
      occurred_at: "2026-12-27T12:05:10.123456Z",
      payload: {
        conversation_id: "conv-1",
        cleared_at: "2026-12-27T12:05:10.123456Z",
        cleared_before_seq: 10,
        last_read_seq: 10,
        unread_count: 0,
      },
    };

    applyRealtimeServerEvent(queryClient, event);

    // Sidebar all list preserves order & timestamps, clears preview & unread.
    const allAfter = queryClient.getQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      getConversationsFilterKey("all"),
    );
    expect(allAfter?.pages[0]?.items.map((i) => i.id)).toEqual(["conv-newer", "conv-1"]);
    const clearedItem = allAfter?.pages[0]?.items[1];
    expect(clearedItem?.last_message_preview).toBeNull();
    expect(clearedItem?.last_message_sender_id).toBeNull();
    expect(clearedItem?.unread_count).toBe(0);
    expect(clearedItem?.first_unread_seq).toBeNull();
    expect(clearedItem?.last_read_seq).toBe(10);
    expect(clearedItem?.effective_activity_at).toBe("2026-12-27T11:50:00Z");
    expect(clearedItem?.last_message_at).toBe("2026-12-27T11:50:00Z");

    // Unread filter removes conv-1.
    const unreadAfter = queryClient.getQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      getConversationsFilterKey("unread"),
    );
    expect(unreadAfter?.pages[0]?.items).toEqual([]);

    // Detail cache updated too.
    const detailAfter = queryClient.getQueryData<ConversationSummaryResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "detail",
      "conv-1",
    ]);
    expect(detailAfter?.last_message_preview).toBeNull();
    expect(detailAfter?.unread_count).toBe(0);

    // Messages cache keeps only seq 11 and disables older pagination.
    const msgsAfter = queryClient.getQueryData<InfiniteData<MessagePageResponse, string | undefined>>(
      getMessagesQueryKey("conv-1"),
    );
    expect(msgsAfter?.pages).toHaveLength(1);
    expect(msgsAfter?.pages[0]?.items.map((m) => m.id)).toEqual(["m-11"]);
    expect(msgsAfter?.pages[0]?.has_more).toBe(false);
    expect(msgsAfter?.pages[0]?.next_cursor).toBeNull();

    // Draft discarded for conv-1 only.
    expect(useDraftStore.getState().getDraft("conv-1")).toBe("");
    expect(useDraftStore.getState().getDraft("conv-newer")).toBe("keep this draft");

    // Control store clear generation bumped for conv-1.
    expect(useRealtimeControlStore.getState().clearGenerationById["conv-1"]).toBe(1);
  });

  it("resets messages cache to empty page when all cached messages are at or before cutoff", () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData<InfiniteData<MessagePageResponse, string | undefined>>(
      getMessagesQueryKey("conv-1"),
      {
        pages: [
          {
            items: [
              {
                id: "m-1",
                seq: 1,
                conversation_id: "conv-1",
                sender_id: "user-b",
                sender_display_name: "Jordan Lee",
                body: "Hello",
                created_at: "2026-12-27T11:00:00Z",
              },
            ],
            has_more: true,
            next_cursor: "cursor-1",
          },
        ],
        pageParams: [undefined],
      },
    );

    applyRealtimeServerEvent(queryClient, {
      v: 1,
      type: "dm_cleared",
      event_id: "evt-clear-2",
      occurred_at: "2026-12-27T12:00:00Z",
      payload: {
        conversation_id: "conv-1",
        cleared_at: "2026-12-27T12:00:00Z",
        cleared_before_seq: 1,
        last_read_seq: 1,
        unread_count: 0,
      },
    });

    const msgsAfter = queryClient.getQueryData<InfiniteData<MessagePageResponse, string | undefined>>(
      getMessagesQueryKey("conv-1"),
    );
    expect(msgsAfter?.pages).toEqual([{ items: [], has_more: false, next_cursor: null }]);
  });
});

describe("dm_hidden and dm_unhidden realtime event handlers", () => {
  beforeEach(() => {
    useDraftStore.getState().clearAllDrafts();
    useRealtimeControlStore.getState().reset();
  });

  it("parses valid v1 dm_hidden and dm_unhidden envelopes and rejects malformed ones", () => {
    const validHidden = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "dm_hidden",
        event_id: "evt-h-1",
        occurred_at: "2026-12-27T12:05:00Z",
        payload: { conversation_id: "conv-1" },
      }),
    );
    expect(validHidden?.type).toBe("dm_hidden");

    const invalidHidden = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "dm_hidden",
        event_id: "evt-h-2",
        occurred_at: "2026-12-27T12:05:00Z",
        payload: { conversation_id: "" },
      }),
    );
    expect(invalidHidden).toBeNull();

    const validUnhidden = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "dm_unhidden",
        event_id: "evt-u-1",
        occurred_at: "2026-12-27T12:05:05Z",
        payload: { conversation: makeConversation({ id: "conv-1" }) },
      }),
    );
    expect(validUnhidden?.type).toBe("dm_unhidden");

    const invalidUnhidden = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "dm_unhidden",
        event_id: "evt-u-2",
        occurred_at: "2026-12-27T12:05:05Z",
        payload: { conversation: { id: "" } },
      }),
    );
    expect(invalidUnhidden).toBeNull();
  });

  it("dm_hidden removes DM from all filter caches and detail cache, discards draft, and notifies control store", () => {
    const queryClient = new QueryClient();
    const convTarget = makeConversation({ id: "conv-1", unread_count: 3 });
    const convOther = makeConversation({ id: "conv-2", unread_count: 1 });

    for (const filter of ["all", "dm", "unread"] as const) {
      queryClient.setQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
        getConversationsFilterKey(filter),
        {
          pages: [{ items: [convTarget, convOther], has_more: false, next_cursor: null }],
          pageParams: [undefined],
        },
      );
    }
    queryClient.setQueryData([...CONVERSATIONS_QUERY_KEY, "detail", "conv-1"], convTarget);

    useDraftStore.getState().setDraft("conv-1", "discard hidden draft");
    useDraftStore.getState().setDraft("conv-2", "keep other draft");

    const hiddenHandler = vi.fn();
    useRealtimeControlStore.getState().registerHiddenHandler(hiddenHandler);

    const event: DmHiddenEvent = {
      v: 1,
      type: "dm_hidden",
      event_id: "evt-hide-1",
      occurred_at: "2026-12-27T12:05:00Z",
      payload: { conversation_id: "conv-1" },
    };

    applyRealtimeServerEvent(queryClient, event);

    for (const filter of ["all", "dm", "unread"] as const) {
      const after = queryClient.getQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
        getConversationsFilterKey(filter),
      );
      expect(after?.pages[0]?.items.map((i) => i.id)).toEqual(["conv-2"]);
    }
    expect(
      queryClient.getQueryData([...CONVERSATIONS_QUERY_KEY, "detail", "conv-1"]),
    ).toBeUndefined();
    expect(useDraftStore.getState().getDraft("conv-1")).toBe("");
    expect(useDraftStore.getState().getDraft("conv-2")).toBe("keep other draft");
    expect(hiddenHandler).toHaveBeenCalledTimes(1);
    expect(hiddenHandler).toHaveBeenCalledWith("conv-1");
  });

  it("dm_unhidden upserts DM with is_hidden=false sorted into matching caches without notifying hidden handler", () => {
    const queryClient = new QueryClient();
    const convOlder = makeConversation({
      id: "conv-older",
      effective_activity_at: "2026-12-27T11:00:00Z",
      last_message_at: "2026-12-27T11:00:00Z",
      unread_count: 0,
    });
    const convReopened = makeConversation({
      id: "conv-1",
      effective_activity_at: "2026-12-27T12:00:00Z",
      last_message_at: "2026-12-27T12:00:00Z",
      unread_count: 3,
      first_unread_seq: 8,
      last_read_seq: 7,
      is_hidden: true,
    });

    queryClient.setQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      getConversationsFilterKey("all"),
      {
        pages: [{ items: [convOlder], has_more: false, next_cursor: null }],
        pageParams: [undefined],
      },
    );
    queryClient.setQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      getConversationsFilterKey("dm"),
      {
        pages: [{ items: [convOlder], has_more: false, next_cursor: null }],
        pageParams: [undefined],
      },
    );
    queryClient.setQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      getConversationsFilterKey("unread"),
      {
        pages: [{ items: [], has_more: false, next_cursor: null }],
        pageParams: [undefined],
      },
    );
    queryClient.setQueryData([...CONVERSATIONS_QUERY_KEY, "detail", "conv-1"], convReopened);

    const hiddenHandler = vi.fn();
    useRealtimeControlStore.getState().registerHiddenHandler(hiddenHandler);

    const event: DmUnhiddenEvent = {
      v: 1,
      type: "dm_unhidden",
      event_id: "evt-unhide-1",
      occurred_at: "2026-12-27T12:05:05Z",
      payload: {
        conversation: {
          id: convReopened.id,
          type: "dm",
          title: convReopened.title ?? "Jordan Lee",
          partner: convReopened.partner,
          created_at: convReopened.created_at,
          last_message_at: convReopened.last_message_at,
          effective_activity_at: convReopened.effective_activity_at ?? convReopened.created_at,
          last_message_preview: convReopened.last_message_preview ?? null,
          last_message_sender_id: convReopened.last_message_sender_id ?? null,
          unread_count: 3,
          first_unread_seq: 8,
          last_read_seq: 7,
        },
      },
    };

    applyRealtimeServerEvent(queryClient, event);

    for (const filter of ["all", "dm"] as const) {
      const after = queryClient.getQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
        getConversationsFilterKey(filter),
      );
      expect(after?.pages[0]?.items.map((i) => i.id)).toEqual(["conv-1", "conv-older"]);
      expect(after?.pages[0]?.items[0]?.is_hidden).toBe(false);
    }

    const unreadAfter = queryClient.getQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      getConversationsFilterKey("unread"),
    );
    expect(unreadAfter?.pages[0]?.items.map((i) => i.id)).toEqual(["conv-1"]);
    expect(unreadAfter?.pages[0]?.items[0]?.is_hidden).toBe(false);

    const detailAfter = queryClient.getQueryData<ConversationSummaryResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "detail",
      "conv-1",
    ]);
    expect(detailAfter?.is_hidden).toBe(false);
    expect(hiddenHandler).not.toHaveBeenCalled();
  });
});
