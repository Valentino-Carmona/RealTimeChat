import {
  type InfiniteData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import type {
  AddGroupMembersRequest,
  AddGroupMembersResponse,
  ClearConversationResponse,
  CombinedSearchResponse,
  ConversationListResponse,
  ConversationSummaryResponse,
  CreateGroupRequest,
  CreateGroupResponse,
  DirectorySearchResponse,
  GroupDetailResponse,
  GroupRole,
  HideConversationResponse,
  LeaveGroupResponse,
  MarkReadResponse,
  OpenDmResponse,
  RemoveDepartedGroupResponse,
  RemoveGroupMemberResponse,
  SidebarFilter,
  UpdateGroupMemberRoleResponse,
  UpdateGroupRequest,
  UpdateGroupResponse,
} from "@/features/conversations/types";
import { getMessagesQueryKey, MESSAGE_SEARCH_QUERY_KEY } from "@/features/messaging/api";
import { useDraftStore } from "@/features/messaging/draft-store";
import type { MessagePageResponse } from "@/features/messaging/types";
import { useRealtimeControlStore } from "@/features/realtime/control-store";
import type { ConversationSummary } from "@/features/shell/conversation-data";
import { apiRequest } from "@/lib/api-client";

export const DIRECTORY_SEARCH_QUERY_KEY = ["directorySearch"] as const;
export const COMBINED_SEARCH_QUERY_KEY = ["combinedSearch"] as const;
export const CONVERSATIONS_QUERY_KEY = ["conversations"] as const;
export const GROUP_DETAIL_QUERY_KEY = ["group-detail"] as const;
export const DEFAULT_SIDEBAR_PAGE_SIZE = 50;

export function toConversationSummary(dto: ConversationSummaryResponse): ConversationSummary {
  const isGroup = dto.type === "group";
  return {
    id: dto.id,
    title: dto.title ?? dto.partner?.display_name ?? (isGroup ? "Group" : ""),
    partnerId: dto.partner?.id,
    partnerUsername: dto.partner?.username,
    type: dto.type,
    effectiveActivityAt: dto.effective_activity_at ?? dto.last_message_at ?? dto.created_at,
    lastMessagePreview: dto.last_message_preview ?? null,
    lastMessageSenderId: dto.last_message_sender_id ?? null,
    lastMessageSenderDisplayName: dto.last_message_sender_display_name ?? null,
    lastMessageKind: dto.last_message_kind ?? null,
    unreadCount: dto.unread_count ?? 0,
    firstUnreadSeq: dto.first_unread_seq ?? null,
    lastReadSeq: dto.last_read_seq ?? null,
    isBlockedByMe: dto.is_blocked_by_me ?? false,
    lastMessageIsDeleted: dto.last_message_is_deleted ?? false,
    canModifyMessages: dto.can_modify_messages ?? true,
    groupDescription: dto.group_description ?? null,
    activeMemberCount: dto.active_member_count ?? null,
    viewerRole: dto.viewer_role ?? null,
    membershipStatus: dto.membership_status ?? null,
    partnerPresence:
      dto.partner_presence === undefined
        ? undefined
        : dto.partner_presence === null
          ? null
          : {
              isOnline: dto.partner_presence.is_online,
              lastSeenAt: dto.partner_presence.last_seen_at,
            },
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

function isConversationSummary(value: unknown): value is ConversationSummaryResponse {
  return Boolean(
    value &&
      typeof value === "object" &&
      "id" in value &&
      typeof value.id === "string" &&
      "partner" in value,
  );
}

type CachedConversationQueryData =
  | ConversationSummaryResponse
  | ConversationListResponse
  | InfiniteData<ConversationListResponse, string | undefined>;

export function mapCachedConversations(
  queryClient: ReturnType<typeof useQueryClient>,
  updater: (conversation: ConversationSummaryResponse) => ConversationSummaryResponse,
): void {
  const queries = queryClient.getQueriesData<CachedConversationQueryData>({
    queryKey: CONVERSATIONS_QUERY_KEY,
  });

  for (const [queryKey, data] of queries) {
    if (!data) {
      continue;
    }
    if (queryKey[1] === "detail") {
      if (isConversationSummary(data)) {
        const next = updater(data);
        if (next !== data) {
          queryClient.setQueryData<ConversationSummaryResponse>(queryKey, next);
        }
      }
      continue;
    }

    if (isInfiniteConversationData(data)) {
      let changed = false;
      const pages = data.pages.map((page) => {
        const items = page.items.map((item) => {
          const next = updater(item);
          if (next !== item) {
            changed = true;
          }
          return next;
        });
        return { ...page, items };
      });
      if (changed) {
        queryClient.setQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
          queryKey,
          { ...data, pages },
        );
      }
    } else if ("items" in data && Array.isArray(data.items)) {
      let changed = false;
      const items = data.items.map((item) => {
        const next = updater(item);
        if (next !== item) {
          changed = true;
        }
        return next;
      });
      if (changed) {
        queryClient.setQueryData<ConversationListResponse>(queryKey, { ...data, items });
      }
    }
  }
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

export function useGroupDetailQuery(
  conversationId: string | null,
  options?: { enabled?: boolean },
) {
  return useQuery({
    queryKey: [...GROUP_DETAIL_QUERY_KEY, conversationId],
    enabled: (options?.enabled ?? true) && conversationId !== null,
    retry: false,
    queryFn: ({ signal }) =>
      apiRequest<GroupDetailResponse>(
        `/api/v1/conversations/${encodeURIComponent(conversationId!)}/group`,
        { signal },
      ),
  });
}

export function useCreateGroup() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: CreateGroupRequest) =>
      apiRequest<CreateGroupResponse>("/api/v1/conversations/groups", {
        method: "POST",
        body: payload,
      }),
    onSuccess: (data) => {
      upsertConversationInCachedQueries(queryClient, data.conversation);
      queryClient.setQueryData([...GROUP_DETAIL_QUERY_KEY, data.group.id], data.group);
    },
  });
}

export function useUpdateGroup(conversationId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: UpdateGroupRequest) =>
      apiRequest<UpdateGroupResponse>(
        `/api/v1/conversations/${encodeURIComponent(conversationId)}/group`,
        {
          method: "PATCH",
          body: payload,
        },
      ),
    onSuccess: (data) => {
      queryClient.setQueryData([...GROUP_DETAIL_QUERY_KEY, data.group.id], data.group);
      mapCachedConversations(queryClient, (conversation) => {
        if (conversation.id !== data.group.id) {
          return conversation;
        }
        const next: ConversationSummaryResponse = {
          ...conversation,
          title: data.group.name,
          group_description: data.group.description,
        };
        if (data.system_notice) {
          next.last_message_preview = data.system_notice.body;
          next.last_message_kind = "system_notice";
          next.last_message_is_deleted = false;
          next.last_message_at = data.system_notice.created_at;
          next.effective_activity_at = data.system_notice.created_at;
        }
        return next;
      });
    },
  });
}

export function useAddGroupMembers(conversationId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: AddGroupMembersRequest) =>
      apiRequest<AddGroupMembersResponse>(
        `/api/v1/conversations/${encodeURIComponent(conversationId)}/members`,
        {
          method: "POST",
          body: payload,
        },
      ),
    onSuccess: (data) => {
      queryClient.setQueryData([...GROUP_DETAIL_QUERY_KEY, data.group.id], data.group);
      mapCachedConversations(queryClient, (conversation) =>
        conversation.id === data.group.id
          ? {
              ...conversation,
              active_member_count: data.group.active_member_count,
            }
          : conversation,
      );
    },
  });
}

export function useRemoveGroupMember(conversationId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (memberUserId: string) =>
      apiRequest<RemoveGroupMemberResponse>(
        `/api/v1/conversations/${encodeURIComponent(conversationId)}/members/${encodeURIComponent(memberUserId)}`,
        {
          method: "DELETE",
        },
      ),
    onSuccess: (data) => {
      queryClient.setQueryData([...GROUP_DETAIL_QUERY_KEY, data.group.id], data.group);
      mapCachedConversations(queryClient, (conversation) => {
        if (conversation.id !== data.group.id) {
          return conversation;
        }
        return {
          ...conversation,
          active_member_count: data.group.active_member_count,
          last_message_preview: data.system_notice.body,
          last_message_kind: "system_notice",
          last_message_is_deleted: false,
          last_message_at: data.system_notice.created_at,
          effective_activity_at: data.system_notice.created_at,
        };
      });
    },
  });
}

export function useLeaveGroup(conversationId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () =>
      apiRequest<LeaveGroupResponse>(
        `/api/v1/conversations/${encodeURIComponent(conversationId)}/leave`,
        {
          method: "POST",
        },
      ),
    onSuccess: (data) => {
      queryClient.removeQueries({
        queryKey: [...GROUP_DETAIL_QUERY_KEY, data.conversation.id],
        exact: true,
      });
      mapCachedConversations(queryClient, (conversation) => {
        if (conversation.id !== data.conversation.id) {
          return conversation;
        }
        return {
          ...conversation,
          ...data.conversation,
          unread_count: data.conversation.unread_count ?? conversation.unread_count,
        };
      });
      useDraftStore.getState().clearDraft(data.conversation.id);
    },
  });
}

export function purgeDepartedGroupCaches(
  queryClient: ReturnType<typeof useQueryClient>,
  conversationId: string,
): void {
  removeConversationFromCaches(queryClient, conversationId);
  queryClient.removeQueries({ queryKey: getMessagesQueryKey(conversationId), exact: true });
  queryClient.removeQueries({ queryKey: [...MESSAGE_SEARCH_QUERY_KEY, conversationId] });
  queryClient.removeQueries({ queryKey: [...GROUP_DETAIL_QUERY_KEY, conversationId], exact: true });
  useDraftStore.getState().clearReplyTarget(conversationId);
  void queryClient.invalidateQueries({ queryKey: COMBINED_SEARCH_QUERY_KEY });
}

export function useRemoveDepartedGroupFromSidebar() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (conversationId: string) =>
      apiRequest<RemoveDepartedGroupResponse>(
        `/api/v1/conversations/${encodeURIComponent(conversationId)}/remove-from-sidebar`,
        {
          method: "POST",
        },
      ),
    onSuccess: (data) => {
      purgeDepartedGroupCaches(queryClient, data.conversation_id);
    },
  });
}

export function useUpdateGroupMemberRole(conversationId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (params: { memberUserId: string; role: GroupRole }) =>
      apiRequest<UpdateGroupMemberRoleResponse>(
        `/api/v1/conversations/${encodeURIComponent(conversationId)}/members/${encodeURIComponent(params.memberUserId)}/role`,
        {
          method: "PATCH",
          body: { role: params.role },
        },
      ),
    onSuccess: (data) => {
      queryClient.setQueryData<GroupDetailResponse>(
        [...GROUP_DETAIL_QUERY_KEY, data.group.id],
        data.group,
      );
      if (data.changed && data.system_notice) {
        const notice = data.system_notice;
        mapCachedConversations(queryClient, (conversation) => {
          if (conversation.id !== data.group.id) {
            return conversation;
          }
          return {
            ...conversation,
            viewer_role: data.group.viewer_role,
            active_member_count: data.group.active_member_count,
            last_message_preview: notice.body,
            last_message_kind: "system_notice",
            last_message_is_deleted: false,
            last_message_at: notice.created_at,
            effective_activity_at: notice.created_at,
          };
        });
      }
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

function normalizeUtcForCompare(raw: string): string {
  // Normalize ISO-8601 UTC timestamp to fixed microsecond precision for lexical comparison.
  const withoutOffset = raw.endsWith("Z")
    ? raw.slice(0, -1)
    : raw.replace(/\+00:00$/, "");
  const [datePart, fracPart = ""] = withoutOffset.split(".");
  return `${datePart}.${fracPart.padEnd(6, "0").slice(0, 6)}Z`;
}

export function applyConversationClearedToCaches(
  queryClient: ReturnType<typeof useQueryClient>,
  payload: ClearConversationResponse,
): void {
  const { conversation_id, cleared_at, cleared_before_seq, last_read_seq, unread_count } = payload;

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
      if (queryKey[2] === conversation_id) {
        queryClient.setQueryData(queryKey, {
          ...(cached as unknown as ConversationSummaryResponse),
          last_message_preview: null,
          last_message_sender_id: null,
          unread_count,
          first_unread_seq: null,
          last_read_seq,
        });
      }
      continue;
    }

    const isUnreadTab = queryKey[1] === "unread";
    const updateItems = (
      items: readonly ConversationSummaryResponse[],
    ): ConversationSummaryResponse[] => {
      if (isUnreadTab) {
        return items.filter((item) => item.id !== conversation_id);
      }
      return items.map((item) =>
        item.id === conversation_id
          ? {
              ...item,
              last_message_preview: null,
              last_message_sender_id: null,
              unread_count,
              first_unread_seq: null,
              last_read_seq,
            }
          : item,
      );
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

  const messagesKey = getMessagesQueryKey(conversation_id);
  const currentMessages = queryClient.getQueryData<
    InfiniteData<MessagePageResponse, string | undefined>
  >(messagesKey);

  if (currentMessages) {
    const normalizedCutoff = normalizeUtcForCompare(cleared_at);
    const survivingItems = currentMessages.pages.flatMap((page) => page.items).filter((msg) => {
      if (msg.seq <= cleared_before_seq) {
        return false;
      }
      const normalizedMsg = normalizeUtcForCompare(msg.created_at);
      return normalizedMsg >= normalizedCutoff;
    });

    queryClient.setQueryData<InfiniteData<MessagePageResponse, string | undefined>>(messagesKey, {
      pages: [
        {
          items: survivingItems,
          has_more: false,
          next_cursor: null,
        },
      ],
      pageParams: [undefined],
    });
  }

  useDraftStore.getState().clearDraft(conversation_id);
  useRealtimeControlStore.getState().bumpClearGeneration(conversation_id);
}

export function removeConversationFromCaches(
  queryClient: ReturnType<typeof useQueryClient>,
  conversationId: string,
): void {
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
      if (queryKey[2] === conversationId) {
        queryClient.removeQueries({ queryKey, exact: true });
      }
      continue;
    }
    if (isInfiniteConversationData(cached)) {
      queryClient.setQueryData(queryKey, {
        ...cached,
        pages: cached.pages.map((page) => ({
          ...page,
          items: page.items.filter((item) => item.id !== conversationId),
        })),
      });
    } else if ("items" in cached && Array.isArray(cached.items)) {
      queryClient.setQueryData(queryKey, {
        ...cached,
        items: cached.items.filter((item) => item.id !== conversationId),
      });
    }
  }

  useDraftStore.getState().clearDraft(conversationId);
  useRealtimeControlStore.getState().notifyConversationHidden(conversationId);
}

export function useHideConversation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (conversationId: string) =>
      apiRequest<HideConversationResponse>(
        `/api/v1/conversations/${encodeURIComponent(conversationId)}/hide`,
        {
          method: "POST",
        },
      ),
    onSuccess: (data) => {
      removeConversationFromCaches(queryClient, data.conversation_id);
    },
  });
}

export function useClearConversation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (conversationId: string) =>
      apiRequest<ClearConversationResponse>(
        `/api/v1/conversations/${encodeURIComponent(conversationId)}/clear`,
        {
          method: "POST",
        },
      ),
    onSuccess: (data) => {
      applyConversationClearedToCaches(queryClient, data);
    },
  });
}
