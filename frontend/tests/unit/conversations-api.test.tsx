import { QueryClient, QueryClientProvider, type InfiniteData } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  CONVERSATIONS_QUERY_KEY,
  flattenConversationPages,
  hasSearchableDirectoryTerm,
  sortConversationItems,
  toConversationSummary,
  upsertConversationInCachedQueries,
  useConversationsInfiniteQuery,
  useMarkConversationRead,
  useOpenDm,
} from "@/features/conversations/api";
import type {
  ConversationListResponse,
  ConversationSummaryResponse,
} from "@/features/conversations/types";

function makeSummary(
  id: string,
  overrides?: Partial<ConversationSummaryResponse>,
): ConversationSummaryResponse {
  return {
    id,
    type: "dm",
    title: `Title ${id}`,
    partner: { id: `p-${id}`, display_name: `Partner ${id}`, username: `u_${id}` },
    created_at: "2026-12-26T10:00:00Z",
    last_message_at: "2026-12-26T10:00:00Z",
    effective_activity_at: "2026-12-26T10:00:00Z",
    last_message_preview: null,
    last_message_sender_id: null,
    unread_count: 0,
    first_unread_seq: null,
    last_read_seq: null,
    ...overrides,
  };
}

function makeWrapper(queryClient: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
  };
}

describe("conversations api helpers and hooks", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("maps DTO to view summary with fallbacks for optional fields", () => {
    const mapped = toConversationSummary({
      id: "c1",
      type: "dm",
      partner: { id: "u1", display_name: "Alice", username: "alice" },
      created_at: "2026-12-26T09:00:00Z",
      last_message_at: null,
    });
    expect(mapped).toMatchObject({
      id: "c1",
      title: "Alice",
      partnerUsername: "alice",
      effectiveActivityAt: "2026-12-26T09:00:00Z",
      lastMessagePreview: null,
      lastMessageSenderId: null,
      unreadCount: 0,
      firstUnreadSeq: null,
      lastReadSeq: null,
    });
  });

  it("sorts by effective_activity_at DESC with id ASC tie-break and handles invalid dates", () => {
    const items = [
      makeSummary("b", { effective_activity_at: "2026-12-26T10:00:00Z" }),
      makeSummary("a", { effective_activity_at: "2026-12-26T10:00:00Z" }),
      makeSummary("c", { effective_activity_at: "2026-12-26T12:00:00Z" }),
      makeSummary("d", { effective_activity_at: "not-a-date" }),
    ];
    expect(sortConversationItems(items).map((i) => i.id)).toEqual(["c", "a", "b", "d"]);
  });

  it("flattens infinite conversation pages with deduplication and ignores empty pages", () => {
    expect(flattenConversationPages(undefined)).toEqual([]);
    const data: InfiniteData<ConversationListResponse, string | undefined> = {
      pages: [
        { items: [makeSummary("1", { effective_activity_at: "2026-12-26T12:00:00Z" })] },
        { items: [makeSummary("1", { effective_activity_at: "2026-12-26T12:00:00Z", unread_count: 2 }), makeSummary("2", { effective_activity_at: "2026-12-26T11:00:00Z" })] },
      ],
      pageParams: [undefined, "cursor-2"],
    };
    const flattened = flattenConversationPages(data);
    expect(flattened.map((i) => i.id)).toEqual(["1", "2"]);
    expect(flattened[0]?.unread_count).toBe(2);
  });

  it("validates searchable directory terms", () => {
    expect(hasSearchableDirectoryTerm("")).toBe(false);
    expect(hasSearchableDirectoryTerm("   ")).toBe(false);
    expect(hasSearchableDirectoryTerm("@")).toBe(false);
    expect(hasSearchableDirectoryTerm(" @ ")).toBe(false);
    expect(hasSearchableDirectoryTerm("@a")).toBe(true);
    expect(hasSearchableDirectoryTerm("d")).toBe(true);
  });

  it("upserts conversations into cached InfiniteData and flat lists honoring filter rules", () => {
    const queryClient = new QueryClient();
    const older = makeSummary("old", { effective_activity_at: "2026-12-26T08:00:00Z" });
    const incoming = makeSummary("new", {
      effective_activity_at: "2026-12-26T12:00:00Z",
      unread_count: 1,
    });

    queryClient.setQueryData([...CONVERSATIONS_QUERY_KEY, "detail", "old"], older);
    queryClient.setQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      [...CONVERSATIONS_QUERY_KEY, "all"],
      { pages: [{ items: [older] }, { items: [incoming] }], pageParams: [undefined, "c2"] },
    );
    queryClient.setQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      [...CONVERSATIONS_QUERY_KEY, "groups"],
      { pages: [{ items: [] }], pageParams: [undefined] },
    );
    queryClient.setQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      [...CONVERSATIONS_QUERY_KEY, "unread"],
      { pages: [{ items: [] }], pageParams: [undefined] },
    );
    queryClient.setQueryData<ConversationListResponse>(CONVERSATIONS_QUERY_KEY, {
      items: [older],
    });

    upsertConversationInCachedQueries(queryClient, incoming);

    const allData = queryClient.getQueryData<InfiniteData<ConversationListResponse, string | undefined>>([
      ...CONVERSATIONS_QUERY_KEY,
      "all",
    ]);
    expect(allData?.pages[0]?.items.map((i) => i.id)).toEqual(["new", "old"]);
    expect(allData?.pages[1]?.items).toEqual([]);

    const groupsData = queryClient.getQueryData<InfiniteData<ConversationListResponse, string | undefined>>([
      ...CONVERSATIONS_QUERY_KEY,
      "groups",
    ]);
    expect(groupsData?.pages[0]?.items).toEqual([]);

    const unreadData = queryClient.getQueryData<InfiniteData<ConversationListResponse, string | undefined>>([
      ...CONVERSATIONS_QUERY_KEY,
      "unread",
    ]);
    expect(unreadData?.pages[0]?.items.map((i) => i.id)).toEqual(["new"]);

    const flatData = queryClient.getQueryData<ConversationListResponse>(CONVERSATIONS_QUERY_KEY);
    expect(flatData?.items.map((i) => i.id)).toEqual(["new", "old"]);
  });

  it("supports useConversationsInfiniteQuery pagination params and getNextPageParam", async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          items: [makeSummary("1")],
          has_more: true,
          next_cursor: "cur-1",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    ).mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          items: [makeSummary("2")],
          has_more: false,
          next_cursor: null,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { result } = renderHook(() => useConversationsInfiniteQuery("unread", { pageSize: 20 }), {
      wrapper: makeWrapper(queryClient),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.hasNextPage).toBe(true);
    expect(String(fetchMock.mock.calls[0]?.[0])).toContain("filter=unread");
    expect(String(fetchMock.mock.calls[0]?.[0])).toContain("limit=20");

    await act(async () => {
      await result.current.fetchNextPage();
    });
    await waitFor(() => expect(result.current.hasNextPage).toBe(false));
    expect(String(fetchMock.mock.calls[1]?.[0])).toContain("cursor=cur-1");
  });

  it("updates cached lists on useOpenDm and clears unread tab on useMarkConversationRead", async () => {
    const conv = makeSummary("c-read", { unread_count: 3, first_unread_seq: 1, last_read_seq: 0 });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ conversation: conv, created: true }), {
          status: 201,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            conversation_id: "c-read",
            last_read_seq: 3,
            unread_count: 0,
            first_unread_seq: null,
            last_read_at: "2026-12-26T12:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    vi.stubGlobal("fetch", fetchMock);

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    queryClient.setQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      [...CONVERSATIONS_QUERY_KEY, "all"],
      { pages: [{ items: [] }], pageParams: [undefined] },
    );
    queryClient.setQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      [...CONVERSATIONS_QUERY_KEY, "unread"],
      { pages: [{ items: [] }], pageParams: [undefined] },
    );
    queryClient.setQueryData<ConversationListResponse>(CONVERSATIONS_QUERY_KEY, { items: [] });
    queryClient.setQueryData([...CONVERSATIONS_QUERY_KEY, "detail", "c-read"], conv);

    const { result: openDm } = renderHook(() => useOpenDm(), { wrapper: makeWrapper(queryClient) });
    await act(async () => {
      await openDm.current.mutateAsync("p-c-read");
    });

    expect(
      queryClient.getQueryData<InfiniteData<ConversationListResponse, string | undefined>>([
        ...CONVERSATIONS_QUERY_KEY,
        "unread",
      ])?.pages[0]?.items,
    ).toHaveLength(1);

    const { result: markRead } = renderHook(() => useMarkConversationRead(), {
      wrapper: makeWrapper(queryClient),
    });
    await act(async () => {
      await markRead.current.mutateAsync({ conversationId: "c-read", lastReadSeq: 3 });
    });

    expect(
      queryClient.getQueryData<InfiniteData<ConversationListResponse, string | undefined>>([
        ...CONVERSATIONS_QUERY_KEY,
        "unread",
      ])?.pages[0]?.items,
    ).toEqual([]);
    expect(
      queryClient.getQueryData<ConversationListResponse>(CONVERSATIONS_QUERY_KEY)?.items[0]
        ?.unread_count,
    ).toBe(0);
    expect(
      queryClient.getQueryData<ConversationSummaryResponse>([
        ...CONVERSATIONS_QUERY_KEY,
        "detail",
        "c-read",
      ]),
    ).toMatchObject({
      unread_count: 0,
      first_unread_seq: null,
      last_read_seq: 3,
    });
  });
});
