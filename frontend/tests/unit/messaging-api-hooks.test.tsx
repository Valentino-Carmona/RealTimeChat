import { QueryClient, QueryClientProvider, type InfiniteData } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  flattenMessagePages,
  getMessageSearchQueryKey,
  getMessagesQueryKey,
  useDeleteMessage,
  useEditMessage,
  useMessageSearchQuery,
  useSendMessage,
} from "@/features/messaging/api";
import { useDraftStore } from "@/features/messaging/draft-store";
import type {
  DeleteMessageResponse,
  MessageItemResponse,
  MessagePageResponse,
  MessageSearchResponse,
} from "@/features/messaging/types";

function createWrapper(queryClient: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
  };
}

function makeMessage(overrides: Partial<MessageItemResponse> = {}): MessageItemResponse {
  return {
    id: "m1",
    conversation_id: "c1",
    seq: 1,
    sender_id: "u1",
    sender_display_name: "Alice",
    body: "Original text",
    created_at: "2026-12-28T12:00:00.000Z",
    edited_at: null,
    deleted_at: null,
    is_deleted: false,
    quoted_message: null,
    ...overrides,
  };
}

describe("messaging api hooks", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    useDraftStore.getState().clearAllDrafts();
  });

  it("flattenMessagePages handles undefined, deduplicates, and sorts by created_at then seq", () => {
    expect(flattenMessagePages(undefined)).toEqual([]);

    const data: InfiniteData<MessagePageResponse, string | undefined> = {
      pageParams: [undefined, "cursor-1"],
      pages: [
        {
          items: [
            makeMessage({ id: "m3", seq: 3, created_at: "2026-12-28T12:01:00.000Z" }),
            makeMessage({ id: "m2", seq: 2, created_at: "2026-12-28T12:00:00.000Z" }),
          ],
          next_cursor: "cursor-1",
          has_more: true,
        },
        {
          items: [
            makeMessage({ id: "m1", seq: 1, created_at: "2026-12-28T12:00:00.000Z" }),
            makeMessage({ id: "m2", seq: 2, created_at: "2026-12-28T12:00:00.000Z" }),
          ],
          next_cursor: null,
          has_more: false,
        },
      ],
    };

    expect(flattenMessagePages(data).map((m) => m.id)).toEqual(["m1", "m2", "m3"]);
  });

  it("useMessageSearchQuery fetches when enabled with non-empty query and stays idle otherwise", async () => {
    const mockResponse: MessageSearchResponse = {
      query: "deadline",
      total_matches: 1,
      truncated: false,
      matches: [
        {
          id: "m1",
          seq: 1,
          created_at: "2026-12-28T12:00:00.000Z",
        },
      ],
    };
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify(mockResponse), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const wrapper = createWrapper(queryClient);

    const idleHook = renderHook(() => useMessageSearchQuery(null, "deadline"), { wrapper });
    expect(idleHook.result.current.fetchStatus).toBe("idle");
    expect(fetchSpy).not.toHaveBeenCalled();

    const emptyHook = renderHook(() => useMessageSearchQuery("c1", ""), { wrapper });
    expect(emptyHook.result.current.fetchStatus).toBe("idle");
    expect(fetchSpy).not.toHaveBeenCalled();

    const activeHook = renderHook(() => useMessageSearchQuery("c1", "deadline"), { wrapper });
    await waitFor(() => expect(activeHook.result.current.isSuccess).toBe(true));
    expect(activeHook.result.current.data).toEqual(mockResponse);
    expect(queryClient.getQueryData(getMessageSearchQueryKey("c1", "deadline"))).toEqual(
      mockResponse,
    );
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    expect(String(fetchSpy.mock.calls[0]?.[0])).toContain(
      "/api/v1/conversations/c1/messages/search?q=deadline",
    );
  });

  it("useEditMessage patches message and updates referencing quote snippets", async () => {
    const longUpdatedBody = `${"a".repeat(205)}\nline2`;
    const editedResponse = makeMessage({
      id: "m1",
      body: longUpdatedBody,
      edited_at: "2026-12-28T12:02:00.000Z",
    });
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify(editedResponse), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    const queryClient = new QueryClient();
    queryClient.setQueryData<InfiniteData<MessagePageResponse, string | undefined>>(
      getMessagesQueryKey("c1"),
      {
        pageParams: [undefined],
        pages: [
          {
            items: [
              makeMessage({ id: "m1", seq: 1, body: "Original text" }),
              makeMessage({
                id: "m2",
                seq: 2,
                body: "Reply",
                quoted_message: {
                  id: "m1",
                  seq: 1,
                  sender_id: "u1",
                  sender_display_name: "Alice",
                  body_snippet: "Original text",
                  is_deleted: false,
                  is_visible_to_viewer: true,
                },
              }),
              makeMessage({ id: "m3", seq: 3, body: "Unrelated" }),
            ],
            next_cursor: null,
            has_more: false,
          },
        ],
      },
    );

    const { result } = renderHook(() => useEditMessage("c1"), {
      wrapper: createWrapper(queryClient),
    });

    await act(async () => {
      await result.current.mutateAsync({ messageId: "m1", body: longUpdatedBody });
    });

    const cached = queryClient.getQueryData<InfiniteData<MessagePageResponse, string | undefined>>(
      getMessagesQueryKey("c1"),
    );
    const items = cached?.pages[0]?.items ?? [];
    expect(items[0]?.body).toBe(longUpdatedBody);
    expect(items[0]?.edited_at).toBe("2026-12-28T12:02:00.000Z");
    expect(items[1]?.quoted_message?.body_snippet).toBe(`${"a".repeat(200)}…`);
    expect(items[2]?.body).toBe("Unrelated");
  });

  it("useDeleteMessage marks message deleted, scrubs referencing quotes, and clears active reply target", async () => {
    const deleteResponse: DeleteMessageResponse = {
      id: "m1",
      seq: 1,
      conversation_id: "c1",
      body: "This message was deleted",
      is_deleted: true,
      deleted_at: "2026-12-28T12:03:00.000Z",
    };
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify(deleteResponse), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    useDraftStore.getState().setReplyTarget("c1", {
      messageId: "m1",
      seq: 1,
      senderId: "u1",
      senderDisplayName: "Alice",
      bodySnippet: "Original text",
    });

    const queryClient = new QueryClient();
    queryClient.setQueryData<InfiniteData<MessagePageResponse, string | undefined>>(
      getMessagesQueryKey("c1"),
      {
        pageParams: [undefined],
        pages: [
          {
            items: [
              makeMessage({
                id: "m1",
                seq: 1,
                body: "Original text",
                edited_at: "2026-12-28T12:01:00.000Z",
              }),
              makeMessage({
                id: "m2",
                seq: 2,
                body: "Reply",
                quoted_message: {
                  id: "m1",
                  seq: 1,
                  sender_id: "u1",
                  sender_display_name: "Alice",
                  body_snippet: "Original text",
                  is_deleted: false,
                  is_visible_to_viewer: true,
                },
              }),
            ],
            next_cursor: null,
            has_more: false,
          },
        ],
      },
    );

    const { result } = renderHook(() => useDeleteMessage("c1"), {
      wrapper: createWrapper(queryClient),
    });

    await act(async () => {
      await result.current.mutateAsync("m1");
    });

    const cached = queryClient.getQueryData<InfiniteData<MessagePageResponse, string | undefined>>(
      getMessagesQueryKey("c1"),
    );
    const items = cached?.pages[0]?.items ?? [];
    expect(items[0]?.is_deleted).toBe(true);
    expect(items[0]?.edited_at).toBeNull();
    expect(items[0]?.body).toBe("This message was deleted");
    expect(items[1]?.quoted_message?.is_deleted).toBe(true);
    expect(items[1]?.quoted_message?.body_snippet).toBeNull();
    expect(useDraftStore.getState().replyTargets["c1"]).toBeUndefined();
  });

  it("useSendMessage sends quoted_message_id when provided and appends message to cache", async () => {
    const sent = makeMessage({
      id: "m-new",
      seq: 2,
      body: "Replying now",
      quoted_message: {
        id: "m1",
        seq: 1,
        sender_id: "u1",
        sender_display_name: "Alice",
        body_snippet: "Original text",
        is_deleted: false,
        is_visible_to_viewer: true,
      },
    });
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify(sent), {
        status: 201,
        headers: { "Content-Type": "application/json" },
      }),
    );

    const queryClient = new QueryClient();
    queryClient.setQueryData<InfiniteData<MessagePageResponse, string | undefined>>(
      getMessagesQueryKey("c1"),
      {
        pageParams: [undefined],
        pages: [{ items: [makeMessage({ id: "m1", seq: 1 })], next_cursor: null, has_more: false }],
      },
    );

    const { result } = renderHook(() => useSendMessage("c1"), {
      wrapper: createWrapper(queryClient),
    });

    await act(async () => {
      await result.current.mutateAsync({ body: "Replying now", quotedMessageId: "m1" });
    });

    const bodySent = JSON.parse(String(fetchSpy.mock.calls[0]?.[1]?.body ?? "{}")) as {
      body?: string;
      quoted_message_id?: string;
    };
    expect(bodySent).toEqual({ body: "Replying now", quoted_message_id: "m1" });

    const cached = queryClient.getQueryData<InfiniteData<MessagePageResponse, string | undefined>>(
      getMessagesQueryKey("c1"),
    );
    expect(cached?.pages[0]?.items.some((item) => item.id === "m-new")).toBe(true);
  });
});
