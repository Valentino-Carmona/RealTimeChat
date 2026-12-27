import {
  type InfiniteData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import type {
  CombinedSearchResponse,
  ConversationListResponse,
  ConversationSummaryResponse,
  DirectorySearchResponse,
  MarkReadResponse,
  OpenDmResponse,
  SidebarFilter,
} from "@/features/conversations/types";
import type { ConversationSummary } from "@/features/shell/conversation-data";
import { apiRequest } from "@/lib/api-client";

export const DIRECTORY_SEARCH_QUERY_KEY = ["directorySearch"] as const;
export const COMBINED_SEARCH_QUERY_KEY = ["combinedSearch"] as const;
export const CONVERSATIONS_QUERY_KEY = ["conversations"] as const;
export const DEFAULT_SIDEBAR_PAGE_SIZE = 50;

export function toConversationSummary(dto: ConversationSummaryResponse): ConversationSummary {
  return {
    id: dto.id,
    title: dto.title ?? dto.partner.display_name,
    partnerUsername: dto.partner.username,
    type: dto.type,
    effectiveActivityAt: dto.effective_activity_at ?? dto.last_message_at ?? dto.created_at,
    lastMessagePreview: dto.last_message_preview ?? null,
    lastMessageSenderId: dto.last_message_sender_id ?? null,
    unreadCount: dto.unread_count ?? 0,
    firstUnreadSeq: dto.first_unread_seq ?? null,
    lastReadSeq: dto.last_read_seq ?? null,
  };
}

function getEffectiveActivityMs(item: ConversationSummaryResponse): number {
  const raw = item.effective_activity_at ?? item.last_message_at ?? item.created_at;
  const parsed = Date.parse(raw);
  return Number.isFinite(parsed) ? parsed : 0;
}

export function sortConversationItems(
  items: readonly ConversationSummaryResponse[],
): ConversationSummaryResponse[] {
  return [...items].sort((a, b) => {
    const diff = getEffectiveActivityMs(b) - getEffectiveActivityMs(a);
    if (diff !== 0) {
      return diff;
    }
    return a.id.localeCompare(b.id);
  });
}

export function flattenConversationPages(
  data: InfiniteData<ConversationListResponse, string | undefined> | undefined,
): ConversationSummaryResponse[] {
  if (!data) {
    return [];
  }
  const byId = new Map<string, ConversationSummaryResponse>();
  for (const page of data.pages) {
    if (!page || !Array.isArray(page.items)) {
      continue;
    }
    for (const item of page.items) {
      byId.set(item.id, item);
    }
  }
  return sortConversationItems(Array.from(byId.values()));
}

export function getConversationsFilterKey(filter: SidebarFilter = "all") {
  return [...CONVERSATIONS_QUERY_KEY, filter] as const;
}

function isInfiniteConversationData(
  value: unknown,
): value is InfiniteData<ConversationListResponse, string | undefined> {
  return Boolean(value && typeof value === "object" && "pages" in value && Array.isArray(value.pages));
}

export function upsertConversationInCachedQueries(
  queryClient: ReturnType<typeof useQueryClient>,
  conversation: ConversationSummaryResponse,
): void {
  const queries = queryClient.getQueriesData<
    ConversationListResponse | InfiniteData<ConversationListResponse, string | undefined>
  >({
    queryKey: CONVERSATIONS_QUERY_KEY,
  });

  for (const [queryKey, data] of queries) {
    if (!data) {
      continue;
    }
    const keySecond = queryKey[1];
    if (keySecond === "detail") {
      if (queryKey[2] === conversation.id) {
        queryClient.setQueryData(queryKey, conversation);
      }
      continue;
    }
    const filter = typeof keySecond === "string" ? keySecond : "all";
    const matches =
      filter === "all" ||
      (filter === "dm" && conversation.type === "dm") ||
      (filter === "groups" && conversation.type === "group") ||
      (filter === "unread" && (conversation.unread_count ?? 0) > 0);

    if (isInfiniteConversationData(data)) {
      const updatedPages = data.pages.map((page, index) => {
        const without = page.items.filter((item) => item.id !== conversation.id);
        if (index === 0 && matches) {
          return {
            ...page,
            items: sortConversationItems([conversation, ...without]),
          };
        }
        return {
          ...page,
          items: without,
        };
      });
      queryClient.setQueryData(queryKey, { ...data, pages: updatedPages });
    } else if ("items" in data && Array.isArray(data.items)) {
      const without = data.items.filter((item) => item.id !== conversation.id);
      queryClient.setQueryData(queryKey, {
        ...data,
        items: matches ? sortConversationItems([conversation, ...without]) : without,
      });
    }
  }
}

export function hasSearchableDirectoryTerm(rawQuery: string): boolean {
  const trimmed = rawQuery.trim();
  if (!trimmed) {
    return false;
  }
  const term = trimmed.startsWith("@") ? trimmed.slice(1) : trimmed;
  return term.length > 0;
}

export function useDirectorySearch(rawQuery: string) {
  const enabled = hasSearchableDirectoryTerm(rawQuery);

  return useQuery({
    queryKey: [...DIRECTORY_SEARCH_QUERY_KEY, rawQuery],
    enabled,
    staleTime: 0,
    retry: false,
    queryFn: ({ signal }) => {
      const params = new URLSearchParams({ q: rawQuery });
      return apiRequest<DirectorySearchResponse>(`/api/v1/users/search?${params.toString()}`, {
        signal,
      });
    },
  });
}

export function useCombinedSearch(rawQuery: string) {
  const enabled = hasSearchableDirectoryTerm(rawQuery);

  return useQuery({
    queryKey: [...COMBINED_SEARCH_QUERY_KEY, rawQuery],
    enabled,
    staleTime: 0,
    retry: false,
    queryFn: ({ signal }) => {
      const params = new URLSearchParams({ q: rawQuery });
      return apiRequest<CombinedSearchResponse>(`/api/v1/search?${params.toString()}`, {
        signal,
      });
    },
  });
}

export function useConversationsQuery(options?: { enabled?: boolean }) {
  return useQuery({
    queryKey: CONVERSATIONS_QUERY_KEY,
    enabled: options?.enabled ?? true,
    retry: false,
    queryFn: ({ signal }) =>
      apiRequest<ConversationListResponse>("/api/v1/conversations", { signal }),
  });
}

export function useConversationsInfiniteQuery(
  filter: SidebarFilter = "all",
  options?: { enabled?: boolean; pageSize?: number },
) {
  const pageSize = options?.pageSize ?? DEFAULT_SIDEBAR_PAGE_SIZE;

  return useInfiniteQuery<
    ConversationListResponse,
    Error,
    InfiniteData<ConversationListResponse, string | undefined>,
    readonly unknown[],
    string | undefined
  >({
    queryKey: getConversationsFilterKey(filter),
    enabled: options?.enabled ?? true,
    initialPageParam: undefined,
    retry: false,
    queryFn: ({ pageParam, signal }) => {
      const params = new URLSearchParams({ limit: String(pageSize) });
      if (filter !== "all") {
        params.set("filter", filter);
      }
      if (pageParam) {
        params.set("cursor", pageParam);
      }
      return apiRequest<ConversationListResponse>(`/api/v1/conversations?${params.toString()}`, {
        signal,
      });
    },
    getNextPageParam: (lastPage) =>
      lastPage.has_more && lastPage.next_cursor ? lastPage.next_cursor : undefined,
  });
}

export function useOpenDm() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (recipientId: string) =>
      apiRequest<OpenDmResponse>("/api/v1/conversations/dm", {
        method: "POST",
        body: { recipient_id: recipientId },
      }),
    onSuccess: (data) => {
      upsertConversationInCachedQueries(queryClient, data.conversation);
    },
  });
}

export function useMarkConversationRead() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (params: { conversationId: string; lastReadSeq?: number | null }) =>
      apiRequest<MarkReadResponse>(
        `/api/v1/conversations/${encodeURIComponent(params.conversationId)}/read`,
        {
          method: "POST",
          body:
            params.lastReadSeq !== undefined && params.lastReadSeq !== null
              ? { last_read_seq: params.lastReadSeq }
              : {},
        },
      ),
    onSuccess: (data) => {
      const queries = queryClient.getQueriesData<
        ConversationListResponse | InfiniteData<ConversationListResponse, string | undefined>
      >({
        queryKey: CONVERSATIONS_QUERY_KEY,
      });

      for (const [queryKey, cached] of queries) {
        if (!cached) {
          continue;
        }
        if (queryKey[1] === "detail") {
          if (queryKey[2] === data.conversation_id) {
            queryClient.setQueryData(queryKey, {
              ...(cached as unknown as ConversationSummaryResponse),
              unread_count: data.unread_count,
              first_unread_seq: data.first_unread_seq,
              last_read_seq: data.last_read_seq,
            });
          }
          continue;
        }
        const isUnreadTab = queryKey[1] === "unread";
        const updateItems = (
          items: readonly ConversationSummaryResponse[],
        ): ConversationSummaryResponse[] => {
          const mapped = items.map((item) =>
            item.id === data.conversation_id
              ? {
                  ...item,
                  unread_count: data.unread_count,
                  first_unread_seq: data.first_unread_seq,
                  last_read_seq: data.last_read_seq,
                }
              : item,
          );
          if (isUnreadTab && data.unread_count === 0) {
            return mapped.filter((item) => item.id !== data.conversation_id);
          }
          return mapped;
        };

        if (isInfiniteConversationData(cached)) {
          queryClient.setQueryData(queryKey, {
            ...cached,
            pages: cached.pages.map((page) => ({
              ...page,
              items: updateItems(page.items),
            })),
          });
        } else if ("items" in cached && Array.isArray(cached.items)) {
          queryClient.setQueryData(queryKey, {
            ...cached,
            items: updateItems(cached.items),
          });
        }
      }
    },
  });
}

export function useConversationDetail(
  conversationId: string | null,
  options?: { enabled?: boolean },
) {
  return useQuery({
    queryKey: [...CONVERSATIONS_QUERY_KEY, "detail", conversationId],
    enabled: (options?.enabled ?? true) && conversationId !== null,
    retry: false,
    queryFn: ({ signal }) =>
      apiRequest<ConversationSummaryResponse>(
        `/api/v1/conversations/${encodeURIComponent(conversationId!)}`,
        { signal },
      ),
  });
}
