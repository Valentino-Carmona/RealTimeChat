import {
  type InfiniteData,
  useInfiniteQuery,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import { CONVERSATIONS_QUERY_KEY } from "@/features/conversations/api";
import type { ConversationListResponse } from "@/features/conversations/types";
import type { MessageItemResponse, MessagePageResponse } from "@/features/messaging/types";
import { apiRequest } from "@/lib/api-client";

export const MESSAGES_QUERY_KEY = ["messages"] as const;
export const DEFAULT_MESSAGES_PAGE_SIZE = 50;

export function getMessagesQueryKey(conversationId: string) {
  return [...MESSAGES_QUERY_KEY, conversationId] as const;
}

export function useMessagesInfiniteQuery(
  conversationId: string | null,
  options?: { enabled?: boolean; pageSize?: number },
) {
  const pageSize = options?.pageSize ?? DEFAULT_MESSAGES_PAGE_SIZE;

  return useInfiniteQuery<
    MessagePageResponse,
    Error,
    InfiniteData<MessagePageResponse, string | undefined>,
    readonly unknown[],
    string | undefined
  >({
    queryKey: conversationId ? getMessagesQueryKey(conversationId) : [...MESSAGES_QUERY_KEY, "none"],
    enabled: (options?.enabled ?? true) && conversationId !== null,
    initialPageParam: undefined,
    retry: false,
    queryFn: ({ pageParam, signal }) => {
      const params = new URLSearchParams({ limit: String(pageSize) });
      if (pageParam) {
        params.set("before", pageParam);
      }
      return apiRequest<MessagePageResponse>(
        `/api/v1/conversations/${encodeURIComponent(conversationId!)}/messages?${params.toString()}`,
        { signal },
      );
    },
    getNextPageParam: (lastPage) =>
      lastPage.has_more && lastPage.next_cursor ? lastPage.next_cursor : undefined,
  });
}

export function flattenMessagePages(
  data: InfiniteData<MessagePageResponse, string | undefined> | undefined,
): MessageItemResponse[] {
  if (!data) {
    return [];
  }
  const byId = new Map<string, MessageItemResponse>();
  // Pages are fetched newest-first; iterate from oldest page to newest page.
  for (let i = data.pages.length - 1; i >= 0; i -= 1) {
    const page = data.pages[i];
    if (!page || !Array.isArray(page.items)) {
      continue;
    }
    for (const item of page.items) {
      byId.set(item.id, item);
    }
  }
  return Array.from(byId.values()).sort((a, b) => {
    const timeDiff = Date.parse(a.created_at) - Date.parse(b.created_at);
    if (timeDiff !== 0) {
      return timeDiff;
    }
    return a.seq - b.seq;
  });
}

export function useSendMessage(conversationId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (body: string) =>
      apiRequest<MessageItemResponse>(
        `/api/v1/conversations/${encodeURIComponent(conversationId)}/messages`,
        {
          method: "POST",
          body: { body },
        },
      ),
    onSuccess: (createdMessage) => {
      const key = getMessagesQueryKey(conversationId);
      queryClient.setQueryData<InfiniteData<MessagePageResponse, string | undefined>>(
        key,
        (current) => {
          if (!current || current.pages.length === 0) {
            return {
              pages: [
                {
                  items: [createdMessage],
                  has_more: false,
                  next_cursor: null,
                },
              ],
              pageParams: [undefined],
            };
          }

          const firstPage = current.pages[0]!;
          if (firstPage.items.some((item) => item.id === createdMessage.id)) {
            return current;
          }

          const updatedFirstPage: MessagePageResponse = {
            ...firstPage,
            items: [...firstPage.items, createdMessage],
          };

          return {
            ...current,
            pages: [updatedFirstPage, ...current.pages.slice(1)],
          };
        },
      );

      const conversations = queryClient.getQueryData<ConversationListResponse>(
        CONVERSATIONS_QUERY_KEY,
      );
      const existingConv = conversations?.items.find((item) => item.id === conversationId);
      if (!existingConv || existingConv.last_message_at === null) {
        void queryClient.invalidateQueries({ queryKey: CONVERSATIONS_QUERY_KEY });
      } else {
        queryClient.setQueryData<ConversationListResponse>(CONVERSATIONS_QUERY_KEY, (current) => {
          if (!current) {
            return current;
          }
          return {
            items: current.items.map((item) =>
              item.id === conversationId
                ? { ...item, last_message_at: createdMessage.created_at }
                : item,
            ),
          };
        });
      }
    },
  });
}
