import {
  type InfiniteData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  CONVERSATIONS_QUERY_KEY,
  sortConversationItems,
} from "@/features/conversations/api";
import type {
  ConversationListResponse,
  ConversationSummaryResponse,
} from "@/features/conversations/types";
import { useDraftStore } from "@/features/messaging/draft-store";
import type {
  DeleteMessageResponse,
  MessageDetailsResponse,
  MessageItemResponse,
  MessagePageResponse,
  MessageSearchResponse,
} from "@/features/messaging/types";
import { apiRequest } from "@/lib/api-client";

export const MESSAGES_QUERY_KEY = ["messages"] as const;
export const MESSAGE_SEARCH_QUERY_KEY = ["message-search"] as const;
export const MESSAGE_DETAILS_QUERY_KEY = ["message-details"] as const;
export const DEFAULT_MESSAGES_PAGE_SIZE = 50;

export function getMessagesQueryKey(conversationId: string) {
  return [...MESSAGES_QUERY_KEY, conversationId] as const;
}

export function getMessageSearchQueryKey(conversationId: string, query: string) {
  return [...MESSAGE_SEARCH_QUERY_KEY, conversationId, query] as const;
}

export function getMessageDetailsQueryKey(conversationId: string, messageId: string) {
  return [...MESSAGE_DETAILS_QUERY_KEY, conversationId, messageId] as const;
}

export function useMessageDetailsQuery(
  conversationId: string | null,
  messageId: string | null,
  options?: { enabled?: boolean },
) {
  const isEnabled =
    (options?.enabled ?? true) && conversationId !== null && messageId !== null;

  return useQuery<MessageDetailsResponse, Error>({
    queryKey:
      conversationId && messageId
        ? getMessageDetailsQueryKey(conversationId, messageId)
        : [...MESSAGE_DETAILS_QUERY_KEY, "none", "none"],
    enabled: isEnabled,
    retry: false,
    queryFn: ({ signal }) =>
      apiRequest<MessageDetailsResponse>(
        `/api/v1/conversations/${encodeURIComponent(conversationId!)}/messages/${encodeURIComponent(messageId!)}/details`,
        { signal },
      ),
  });
}

export function useMessageSearchQuery(
  conversationId: string | null,
  trimmedQuery: string,
  options?: { enabled?: boolean },
) {
  const isEnabled =
    (options?.enabled ?? true) && conversationId !== null && trimmedQuery.length > 0;

  return useQuery<MessageSearchResponse, Error>({
    queryKey: conversationId
      ? getMessageSearchQueryKey(conversationId, trimmedQuery)
      : [...MESSAGE_SEARCH_QUERY_KEY, "none", trimmedQuery],
    enabled: isEnabled,
    retry: false,
    queryFn: ({ signal }) => {
      const params = new URLSearchParams({ q: trimmedQuery });
      return apiRequest<MessageSearchResponse>(
        `/api/v1/conversations/${encodeURIComponent(conversationId!)}/messages/search?${params.toString()}`,
        { signal },
      );
    },
  });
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

export interface SendMessageVariables {
  readonly body: string;
  readonly quotedMessageId?: string | null;
}

export function useSendMessage(conversationId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (input: string | SendMessageVariables) => {
      const body = typeof input === "string" ? input : input.body;
      const quotedMessageId = typeof input === "string" ? null : (input.quotedMessageId ?? null);
      const payload: { body: string; quoted_message_id?: string } = { body };
      if (quotedMessageId) {
        payload.quoted_message_id = quotedMessageId;
      }
      return apiRequest<MessageItemResponse>(
        `/api/v1/conversations/${encodeURIComponent(conversationId)}/messages`,
        {
          method: "POST",
          body: payload,
        },
      );
    },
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

      const collapsedPreview = createdMessage.body.replace(/\r\n|\r|\n/g, " ");
      const formattedPreview =
        collapsedPreview.length > 200 ? `${collapsedPreview.slice(0, 200)}…` : collapsedPreview;

      const convQueries = queryClient.getQueriesData<
        ConversationListResponse | InfiniteData<ConversationListResponse, string | undefined>
      >({
        queryKey: CONVERSATIONS_QUERY_KEY,
      });

      let foundAny = false;
      for (const [queryKey, cached] of convQueries) {
        if (!cached) {
          continue;
        }
        if (queryKey[1] === "detail") {
          if (queryKey[2] === conversationId) {
            foundAny = true;
            queryClient.setQueryData(queryKey, {
              ...(cached as unknown as ConversationSummaryResponse),
              last_message_at: createdMessage.created_at,
              effective_activity_at: createdMessage.created_at,
              last_message_preview: formattedPreview,
              last_message_sender_id: createdMessage.sender_id,
              last_message_is_deleted: false,
            });
          }
          continue;
        }
        const updateItem = (item: ConversationSummaryResponse): ConversationSummaryResponse =>
          item.id === conversationId
            ? {
                ...item,
                last_message_at: createdMessage.created_at,
                effective_activity_at: createdMessage.created_at,
                last_message_preview: formattedPreview,
                last_message_sender_id: createdMessage.sender_id,
                last_message_is_deleted: false,
              }
            : item;

        if ("pages" in cached && Array.isArray(cached.pages)) {
          const exists = cached.pages.some((p) => p.items.some((i) => i.id === conversationId));
          if (!exists) {
            continue;
          }
          foundAny = true;
          const allItems = cached.pages.flatMap((p) => p.items.map(updateItem));
          const updatedTarget = allItems.find((i) => i.id === conversationId);
          const updatedPages = cached.pages.map((page, index) => {
            const without = page.items.filter((i) => i.id !== conversationId);
            if (index === 0 && updatedTarget) {
              return {
                ...page,
                items: sortConversationItems([updatedTarget, ...without]),
              };
            }
            return {
              ...page,
              items: without,
            };
          });
          queryClient.setQueryData(queryKey, { ...cached, pages: updatedPages });
        } else if ("items" in cached && Array.isArray(cached.items)) {
          const exists = cached.items.some((i) => i.id === conversationId);
          if (!exists) {
            continue;
          }
          foundAny = true;
          queryClient.setQueryData(queryKey, {
            ...cached,
            items: sortConversationItems(cached.items.map(updateItem)),
          });
        }
      }

      if (!foundAny) {
        void queryClient.invalidateQueries({ queryKey: CONVERSATIONS_QUERY_KEY });
      }
    },
  });
}

export interface EditMessageVariables {
  readonly messageId: string;
  readonly body: string;
}

export function useEditMessage(conversationId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ messageId, body }: EditMessageVariables) =>
      apiRequest<MessageItemResponse>(
        `/api/v1/conversations/${encodeURIComponent(conversationId)}/messages/${encodeURIComponent(messageId)}`,
        {
          method: "PATCH",
          body: { body },
        },
      ),
    onSuccess: (updatedMessage) => {
      const collapsedSnippet = updatedMessage.body.replace(/\r\n|\r|\n/g, " ");
      const formattedSnippet =
        collapsedSnippet.length > 200
          ? `${collapsedSnippet.slice(0, 200)}…`
          : collapsedSnippet;

      const key = getMessagesQueryKey(conversationId);
      queryClient.setQueryData<InfiniteData<MessagePageResponse, string | undefined>>(
        key,
        (current) => {
          if (!current) {
            return current;
          }
          return {
            ...current,
            pages: current.pages.map((page) => ({
              ...page,
              items: page.items.map((item) => {
                if (item.id === updatedMessage.id) {
                  return {
                    ...item,
                    body: updatedMessage.body,
                    edited_at: updatedMessage.edited_at ?? item.edited_at ?? null,
                    is_deleted: updatedMessage.is_deleted ?? item.is_deleted ?? false,
                    deleted_at: updatedMessage.deleted_at ?? item.deleted_at ?? null,
                  };
                }
                if (
                  item.quoted_message &&
                  item.quoted_message.id === updatedMessage.id &&
                  !item.quoted_message.is_deleted &&
                  item.quoted_message.is_visible_to_viewer
                ) {
                  return {
                    ...item,
                    quoted_message: {
                      ...item.quoted_message,
                      body_snippet: formattedSnippet,
                    },
                  };
                }
                return item;
              }),
            })),
          };
        },
      );
    },
  });
}

export function useDeleteMessage(conversationId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (messageId: string) =>
      apiRequest<DeleteMessageResponse>(
        `/api/v1/conversations/${encodeURIComponent(conversationId)}/messages/${encodeURIComponent(messageId)}`,
        {
          method: "DELETE",
        },
      ),
    onSuccess: (deleted) => {
      const key = getMessagesQueryKey(conversationId);
      queryClient.setQueryData<InfiniteData<MessagePageResponse, string | undefined>>(
        key,
        (current) => {
          if (!current) {
            return current;
          }
          return {
            ...current,
            pages: current.pages.map((page) => ({
              ...page,
              items: page.items.map((item) => {
                if (item.id === deleted.id) {
                  return {
                    ...item,
                    body: deleted.body,
                    is_deleted: true,
                    deleted_at: deleted.deleted_at,
                    edited_at: null,
                  };
                }
                if (item.quoted_message && item.quoted_message.id === deleted.id) {
                  return {
                    ...item,
                    quoted_message: {
                      ...item.quoted_message,
                      is_deleted: true,
                      body_snippet: null,
                    },
                  };
                }
                return item;
              }),
            })),
          };
        },
      );

      const draftStore = useDraftStore.getState();
      if (draftStore.replyTargets[conversationId]?.messageId === deleted.id) {
        draftStore.clearReplyTarget(conversationId);
      }
    },
  });
}
