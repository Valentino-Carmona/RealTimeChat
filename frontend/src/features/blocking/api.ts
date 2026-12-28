import { type QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  BlockUserResponse,
  BlockedUserEntry,
  BlockedUsersListResponse,
  UnblockUserResponse,
} from "@/features/blocking/types";
import {
  CONVERSATIONS_QUERY_KEY,
  mapCachedConversations,
} from "@/features/conversations/api";
import { useDraftStore } from "@/features/messaging/draft-store";
import { apiRequest } from "@/lib/api-client";

export const BLOCKS_QUERY_KEY = ["blocks"] as const;

function updateConversationBlockState(
  queryClient: QueryClient,
  partnerId: string,
  isBlockedByMe: boolean,
): Set<string> {
  const affectedConversationIds = new Set<string>();

  mapCachedConversations(queryClient, (conversation) => {
    if (conversation.partner?.id === partnerId) {
      affectedConversationIds.add(conversation.id);
      return {
        ...conversation,
        is_blocked_by_me: isBlockedByMe,
        ...(isBlockedByMe ? { can_modify_messages: false } : {}),
      };
    }
    return conversation;
  });

  return affectedConversationIds;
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

  const affectedConversationIds = updateConversationBlockState(queryClient, blockedUser.id, true);

  const draftStore = useDraftStore.getState();
  for (const conversationId of affectedConversationIds) {
    draftStore.clearDraft(conversationId);
  }
}

export function applyUserUnblockedToCache(
  queryClient: QueryClient,
  unblockedUserId: string,
): void {
  const existingBlocks = queryClient.getQueryData<BlockedUsersListResponse>(BLOCKS_QUERY_KEY);
  if (existingBlocks) {
    queryClient.setQueryData<BlockedUsersListResponse>(BLOCKS_QUERY_KEY, {
      items: existingBlocks.items.filter((item) => item.id !== unblockedUserId),
    });
  }

  updateConversationBlockState(queryClient, unblockedUserId, false);
  void queryClient.invalidateQueries({ queryKey: CONVERSATIONS_QUERY_KEY });
}

export function useBlockedUsersQuery() {
  return useQuery({
    queryKey: BLOCKS_QUERY_KEY,
    queryFn: () => apiRequest<BlockedUsersListResponse>("/api/v1/blocks"),
    refetchOnMount: "always",
    refetchOnWindowFocus: true,
  });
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

export function useUnblockUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (userId: string) =>
      apiRequest<UnblockUserResponse>(`/api/v1/blocks/${encodeURIComponent(userId)}`, {
        method: "DELETE",
      }),
    onSuccess: (data) => {
      applyUserUnblockedToCache(queryClient, data.unblocked_user_id);
    },
  });
}
