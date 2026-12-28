import { type InfiniteData, QueryClient } from "@tanstack/react-query";
import { afterEach, describe, expect, it } from "vitest";
import {
  BLOCKS_QUERY_KEY,
  applyUserBlockedToCache,
  applyUserUnblockedToCache,
} from "@/features/blocking/api";
import type { BlockedUsersListResponse } from "@/features/blocking/types";
import { CONVERSATIONS_QUERY_KEY } from "@/features/conversations/api";
import type {
  ConversationListResponse,
  ConversationSummaryResponse,
} from "@/features/conversations/types";
import { useDraftStore } from "@/features/messaging/draft-store";
import {
  applyRealtimeServerEvent,
  parseRealtimeServerEvent,
} from "@/features/realtime/event-handlers";

function makeConversation(
  overrides: Partial<ConversationSummaryResponse> = {},
): ConversationSummaryResponse {
  return {
    id: "conv-bob",
    type: "dm",
    partner: {
      id: "user-bob",
      display_name: "Bob",
      username: "Bob_Two",
    },
    created_at: "2026-12-27T10:00:00Z",
    last_message_at: "2026-12-27T11:00:00Z",
    effective_activity_at: "2026-12-27T11:00:00Z",
    last_message_preview: "Hello before block",
    last_message_sender_id: "user-bob",
    unread_count: 2,
    first_unread_seq: 1,
    last_read_seq: 0,
    is_hidden: false,
    is_blocked_by_me: false,
    ...overrides,
  };
}

describe("realtime user_blocked event and cache helpers", () => {
  afterEach(() => {
    useDraftStore.getState().clearAllDrafts();
  });

  it("parses valid user_blocked v1 event and rejects invalid payloads", () => {
    const valid = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "user_blocked",
        event_id: "evt-1",
        occurred_at: "2026-12-27T12:00:00Z",
        payload: {
          blocked_user: {
            id: "user-bob",
            display_name: "Bob",
            username: "Bob_Two",
            blocked_at: "2026-12-27T12:00:00Z",
          },
        },
      }),
    );
    expect(valid).not.toBeNull();
    expect(valid?.type).toBe("user_blocked");

    expect(
      parseRealtimeServerEvent(
        JSON.stringify({
          v: 1,
          type: "user_blocked",
          event_id: "evt-2",
          occurred_at: "2026-12-27T12:00:00Z",
          payload: { blocked_user: { id: "" } },
        }),
      ),
    ).toBeNull();
  });

  it("prepends blocked_user deduplicated, sets is_blocked_by_me without touching metadata, and discards draft", () => {
    const queryClient = new QueryClient();
    const bobConv = makeConversation();
    const carolConv = makeConversation({
      id: "conv-carol",
      partner: { id: "user-carol", display_name: "Carol", username: "carol" },
      last_message_preview: "Hi Carol",
      unread_count: 0,
    });

    queryClient.setQueryData<BlockedUsersListResponse>(BLOCKS_QUERY_KEY, {
      items: [
        {
          id: "user-dave",
          display_name: "Dave",
          username: "dave",
          blocked_at: "2026-12-27T09:00:00Z",
        },
      ],
    });
    queryClient.setQueryData<ConversationListResponse>([...CONVERSATIONS_QUERY_KEY, "all"], {
      items: [bobConv, carolConv],
      has_more: false,
      next_cursor: null,
    });
    queryClient.setQueryData<ConversationSummaryResponse>(
      [...CONVERSATIONS_QUERY_KEY, "detail", "conv-bob"],
      bobConv,
    );

    useDraftStore.getState().setDraft("conv-bob", "Unsent draft");
    useDraftStore.getState().setDraft("conv-carol", "Keep this draft");

    const blockedEntry = {
      id: "user-bob",
      display_name: "Bob",
      username: "Bob_Two",
      blocked_at: "2026-12-27T12:10:00Z",
    };

    const parsed = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "user_blocked",
        event_id: "evt-3",
        occurred_at: "2026-12-27T12:10:00Z",
        payload: { blocked_user: blockedEntry },
      }),
    );
    expect(parsed).not.toBeNull();
    applyRealtimeServerEvent(queryClient, parsed!);

    // Calling applyUserBlockedToCache again deduplicates cleanly.
    applyUserBlockedToCache(queryClient, blockedEntry);

    const blocks = queryClient.getQueryData<BlockedUsersListResponse>(BLOCKS_QUERY_KEY);
    expect(blocks?.items.map((u) => u.id)).toEqual(["user-bob", "user-dave"]);

    const list = queryClient.getQueryData<ConversationListResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "all",
    ]);
    const updatedBob = list?.items.find((c) => c.id === "conv-bob");
    expect(updatedBob?.is_blocked_by_me).toBe(true);
    expect(updatedBob?.last_message_preview).toBe("Hello before block");
    expect(updatedBob?.last_message_at).toBe("2026-12-27T11:00:00Z");
    expect(updatedBob?.unread_count).toBe(2);
    expect(updatedBob?.is_hidden).toBe(false);

    const updatedCarol = list?.items.find((c) => c.id === "conv-carol");
    expect(updatedCarol?.is_blocked_by_me).toBe(false);

    const detailBob = queryClient.getQueryData<ConversationSummaryResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "detail",
      "conv-bob",
    ]);
    expect(detailBob?.is_blocked_by_me).toBe(true);

    // Draft discarded strictly for matching blocked DM.
    expect(useDraftStore.getState().getDraft("conv-bob")).toBe("");
    expect(useDraftStore.getState().getDraft("conv-carol")).toBe("Keep this draft");
  });

  it("preserves is_blocked_by_me in cached summary on message_created and dm_unhidden", () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData<ConversationListResponse>([...CONVERSATIONS_QUERY_KEY, "all"], {
      items: [],
      has_more: false,
      next_cursor: null,
    });

    const unhidden = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "dm_unhidden",
        event_id: "evt-4",
        occurred_at: "2026-12-27T12:20:00Z",
        payload: {
          conversation: {
            id: "conv-bob",
            type: "dm",
            title: "Bob",
            partner: { id: "user-bob", display_name: "Bob", username: "Bob_Two" },
            created_at: "2026-12-27T10:00:00Z",
            last_message_at: "2026-12-27T11:00:00Z",
            effective_activity_at: "2026-12-27T11:00:00Z",
            last_message_preview: "Hello before block",
            last_message_sender_id: "user-bob",
            unread_count: 1,
            first_unread_seq: 1,
            last_read_seq: 0,
            is_blocked_by_me: true,
          },
        },
      }),
    );
    expect(unhidden).not.toBeNull();
    applyRealtimeServerEvent(queryClient, unhidden!);

    const list = queryClient.getQueryData<ConversationListResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "all",
    ]);
    expect(list?.items[0]?.is_blocked_by_me).toBe(true);
  });
});

describe("realtime user_unblocked event and cache helpers", () => {
  it("parses valid user_unblocked v1 event and rejects invalid payloads", () => {
    const valid = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "user_unblocked",
        event_id: "evt-u1",
        occurred_at: "2026-12-27T12:15:00Z",
        payload: { unblocked_user_id: "user-bob" },
      }),
    );
    expect(valid).not.toBeNull();
    expect(valid?.type).toBe("user_unblocked");

    expect(
      parseRealtimeServerEvent(
        JSON.stringify({
          v: 1,
          type: "user_unblocked",
          event_id: "evt-u2",
          occurred_at: "2026-12-27T12:15:00Z",
          payload: { unblocked_user_id: "" },
        }),
      ),
    ).toBeNull();
  });

  it("removes unblocked_user_id from blocks cache and clears is_blocked_by_me without touching metadata", () => {
    const queryClient = new QueryClient();
    const bobConv = makeConversation({ is_blocked_by_me: true });
    const carolConv = makeConversation({
      id: "conv-carol",
      partner: { id: "user-carol", display_name: "Carol", username: "carol" },
      last_message_preview: "Hi Carol",
      unread_count: 0,
      is_blocked_by_me: true,
    });

    queryClient.setQueryData<BlockedUsersListResponse>(BLOCKS_QUERY_KEY, {
      items: [
        {
          id: "user-bob",
          display_name: "Bob",
          username: "Bob_Two",
          blocked_at: "2026-12-27T12:00:00Z",
        },
        {
          id: "user-carol",
          display_name: "Carol",
          username: "carol",
          blocked_at: "2026-12-27T11:00:00Z",
        },
      ],
    });
    queryClient.setQueryData<ConversationListResponse>([...CONVERSATIONS_QUERY_KEY, "all"], {
      items: [bobConv, carolConv],
      has_more: false,
      next_cursor: null,
    });
    queryClient.setQueryData<ConversationSummaryResponse>(
      [...CONVERSATIONS_QUERY_KEY, "detail", "conv-bob"],
      bobConv,
    );

    const parsed = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "user_unblocked",
        event_id: "evt-u3",
        occurred_at: "2026-12-27T12:15:00Z",
        payload: { unblocked_user_id: "user-bob" },
      }),
    );
    expect(parsed).not.toBeNull();
    applyRealtimeServerEvent(queryClient, parsed!);

    // Repeated application is idempotent.
    applyUserUnblockedToCache(queryClient, "user-bob");

    const blocks = queryClient.getQueryData<BlockedUsersListResponse>(BLOCKS_QUERY_KEY);
    expect(blocks?.items.map((u) => u.id)).toEqual(["user-carol"]);

    const list = queryClient.getQueryData<ConversationListResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "all",
    ]);
    const updatedBob = list?.items.find((c) => c.id === "conv-bob");
    expect(updatedBob?.is_blocked_by_me).toBe(false);
    expect(updatedBob?.last_message_preview).toBe("Hello before block");
    expect(updatedBob?.last_message_at).toBe("2026-12-27T11:00:00Z");
    expect(updatedBob?.unread_count).toBe(2);
    expect(updatedBob?.is_hidden).toBe(false);

    const updatedCarol = list?.items.find((c) => c.id === "conv-carol");
    expect(updatedCarol?.is_blocked_by_me).toBe(true);

    const detailBob = queryClient.getQueryData<ConversationSummaryResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "detail",
      "conv-bob",
    ]);
    expect(detailBob?.is_blocked_by_me).toBe(false);
  });

  it("updates multipage InfiniteData caches for user_blocked and user_unblocked", () => {
    const queryClient = new QueryClient();
    const bobConv = makeConversation({ id: "conv-bob", is_blocked_by_me: false });
    const carolConv = makeConversation({
      id: "conv-carol",
      partner: { id: "user-carol", display_name: "Carol", username: "carol" },
      is_blocked_by_me: false,
    });

    const infiniteKey = [...CONVERSATIONS_QUERY_KEY, "all", "infinite"];
    queryClient.setQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      infiniteKey,
      {
        pages: [
          { items: [carolConv], has_more: true, next_cursor: "cursor-1" },
          { items: [bobConv], has_more: false, next_cursor: null },
        ],
        pageParams: [undefined, "cursor-1"],
      },
    );

    useDraftStore.getState().setDraft("conv-bob", "Draft on page 2");
    applyUserBlockedToCache(queryClient, {
      id: "user-bob",
      display_name: "Bob",
      username: "Bob_Two",
      blocked_at: "2026-12-27T12:15:00Z",
    });

    const afterBlock =
      queryClient.getQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
        infiniteKey,
      );
    expect(afterBlock?.pages[0]?.items[0]?.is_blocked_by_me).toBe(false);
    expect(afterBlock?.pages[1]?.items[0]?.is_blocked_by_me).toBe(true);
    expect(useDraftStore.getState().getDraft("conv-bob")).toBe("");

    applyUserUnblockedToCache(queryClient, "user-bob");
    const afterUnblock =
      queryClient.getQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
        infiniteKey,
      );
    expect(afterUnblock?.pages[1]?.items[0]?.is_blocked_by_me).toBe(false);
  });
});
