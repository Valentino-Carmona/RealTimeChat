import { useQuery } from "@tanstack/react-query";
import type { DirectorySearchResponse } from "@/features/conversations/types";
import { apiRequest } from "@/lib/api-client";

export const DIRECTORY_SEARCH_QUERY_KEY = ["directorySearch"] as const;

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
