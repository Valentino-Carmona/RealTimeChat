import {
  type InfiniteData,
  type QueryClient,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import type {
  BlockUserResponse,
  BlockedUserEntry,
  BlockedUsersListResponse,
} from "@/features/blocking/types";
import { CONVERSATIONS_QUERY_KEY } from "@/features/conversations/api";
import type {
  ConversationListResponse,
  ConversationSummaryResponse,
} from "@/features/conversations/types";
import { useDraftStore } from "@/features/messaging/draft-store";
import { apiRequest } from "@/lib/api-client";

export const BLOCKS_QUERY_KEY = ["blocks"] as const;

type CachedConversationList =
  | ConversationListResponse
  | InfiniteData<ConversationListResponse, string | undefined>;

function isInfiniteData(
  value: CachedConversationList,
): value is InfiniteData<ConversationListResponse, string | undefined> {
  return "pages" in value && Array.isArray(value.pages);
}

export function applyUserBlockedToCache(
  queryClient: QueryClient,
  blockedUser: BlockedUserEntry,
): void {
  const existingBlocks = queryClient.getQueryData<BlockedUsersListResponse>(BLOCKS_QUERY_KEY);
  if (existingBlocks) {
    const deduped = existingBlocks.items.filter((item) => item.id !== blockedUser.id);
    queryClient.setQueryData<BlockedUsersListResponse>(BLOCKS_QUERY_KEY, {
      items: [blockedUser, ...deduped],
    });
  }

  const queries = queryClient.getQueriesData<CachedConversationList>({
    queryKey: CONVERSATIONS_QUERY_KEY,
  });

  const affectedConversationIds = new Set<string>();

  for (const [queryKey, data] of queries) {
    if (!data) {
      continue;
    }
    if (queryKey[1] === "detail") {
      const detail = data as unknown as ConversationSummaryResponse;
      if (detail.partner?.id === blockedUser.id) {
        affectedConversationIds.add(detail.id);
        queryClient.setQueryData<ConversationSummaryResponse>(queryKey, {
          ...detail,
          is_blocked_by_me: true,
        });
      }
      continue;
    }

    const updateItems = (
      items: readonly ConversationSummaryResponse[],
    ): ConversationSummaryResponse[] =>
      items.map((item) => {
        if (item.partner?.id === blockedUser.id) {
          affectedConversationIds.add(item.id);
          return {
            ...item,
            is_blocked_by_me: true,
          };
        }
        return item;
      });

    if (isInfiniteData(data)) {
      queryClient.setQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
        queryKey,
        {
          ...data,
          pages: data.pages.map((page) => ({
            ...page,
            items: updateItems(page.items),
          })),
        },
      );
    } else if ("items" in data && Array.isArray(data.items)) {
      queryClient.setQueryData<ConversationListResponse>(queryKey, {
        ...data,
        items: updateItems(data.items),
      });
    }
  }

  const draftStore = useDraftStore.getState();
  for (const conversationId of affectedConversationIds) {
    draftStore.clearDraft(conversationId);
  }
}

export function useBlockUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (userId: string) =>
      apiRequest<BlockUserResponse>(`/api/v1/blocks/${encodeURIComponent(userId)}`, {
        method: "PUT",
      }),
    onSuccess: (data) => {
      applyUserBlockedToCache(queryClient, data.blocked_user);
    },
  });
}
