import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  ConversationListResponse,
  ConversationSummaryResponse,
  DirectorySearchResponse,
  OpenDmResponse,
} from "@/features/conversations/types";
import type { ConversationSummary } from "@/features/shell/conversation-data";
import { apiRequest } from "@/lib/api-client";

export const DIRECTORY_SEARCH_QUERY_KEY = ["directorySearch"] as const;
export const CONVERSATIONS_QUERY_KEY = ["conversations"] as const;

export function toConversationSummary(dto: ConversationSummaryResponse): ConversationSummary {
  return {
    id: dto.id,
    title: dto.partner.display_name,
    partnerUsername: dto.partner.username,
    type: dto.type,
  };
}

function sortConversationItems(
  items: readonly ConversationSummaryResponse[],
): ConversationSummaryResponse[] {
  return [...items].sort((a, b) => {
    const nameDiff = a.partner.display_name
      .toLowerCase()
      .localeCompare(b.partner.display_name.toLowerCase());
    if (nameDiff !== 0) {
      return nameDiff;
    }
    const usernameDiff = a.partner.username
      .toLowerCase()
      .localeCompare(b.partner.username.toLowerCase());
    if (usernameDiff !== 0) {
      return usernameDiff;
    }
    return a.id.localeCompare(b.id);
  });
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

export function useConversationsQuery(options?: { enabled?: boolean }) {
  return useQuery({
    queryKey: CONVERSATIONS_QUERY_KEY,
    enabled: options?.enabled ?? true,
    retry: false,
    queryFn: ({ signal }) =>
      apiRequest<ConversationListResponse>("/api/v1/conversations", { signal }),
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
      queryClient.setQueryData<ConversationListResponse>(CONVERSATIONS_QUERY_KEY, (current) => {
        const existing = current?.items ?? [];
        const filtered = existing.filter((item) => item.id !== data.conversation.id);
        return {
          items: sortConversationItems([...filtered, data.conversation]),
        };
      });
      void queryClient.invalidateQueries({ queryKey: CONVERSATIONS_QUERY_KEY });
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
