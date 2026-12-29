import { Search, X } from "lucide-react";
import { useEffect, useState, type KeyboardEvent } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Input } from "@/components/ui/input";
import { hasSearchableDirectoryTerm, useCombinedSearch } from "@/features/conversations/api";
import type { DirectoryUserEntry } from "@/features/conversations/types";
import { ApiError } from "@/lib/api-client";
import { cn } from "@/lib/utils";

const SEARCH_DEBOUNCE_MS = 250;
const RATE_LIMITED_MESSAGE = "Too many attempts. Please wait a moment and try again.";
const GENERIC_ERROR_MESSAGE = "Could not search right now. Please try again.";

export interface CombinedSidebarSearchProps {
  onSelectConversation: (conversationId: string) => void | Promise<void>;
  onSelectUser: (user: DirectoryUserEntry) => void | Promise<void>;
  onActiveChange?: (isActive: boolean) => void;
  disabled?: boolean;
  className?: string;
}

export function CombinedSidebarSearch({
  onSelectConversation,
  onSelectUser,
  onActiveChange,
  disabled = false,
  className,
}: CombinedSidebarSearchProps) {
  const [rawQuery, setRawQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");

  const isActive = hasSearchableDirectoryTerm(rawQuery);

  useEffect(() => {
    onActiveChange?.(isActive);
  }, [isActive, onActiveChange]);

  useEffect(() => {
    if (!isActive) {
      setDebouncedQuery("");
      return;
    }

    const timerId = window.setTimeout(() => {
      setDebouncedQuery(rawQuery);
    }, SEARCH_DEBOUNCE_MS);

    return () => {
      window.clearTimeout(timerId);
    };
  }, [isActive, rawQuery]);

  const query = useCombinedSearch(debouncedQuery);
  const isWaitingDebounce = isActive && debouncedQuery !== rawQuery;
  const isSearching = isActive && (isWaitingDebounce || query.isFetching);
  const conversations = query.data?.conversations ?? [];
  const users = query.data?.users ?? [];
  const hasAnyResults = conversations.length > 0 || users.length > 0;
  const isRateLimited = query.error instanceof ApiError && query.error.status === 429;
  const errorMessage = isRateLimited ? RATE_LIMITED_MESSAGE : GENERIC_ERROR_MESSAGE;

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
    }
  }

  function handleClear() {
    setRawQuery("");
    setDebouncedQuery("");
  }

  function handleSelectConversation(conversationId: string) {
    setRawQuery("");
    setDebouncedQuery("");
    void onSelectConversation(conversationId);
  }

  function handleSelectUser(user: DirectoryUserEntry) {
    setRawQuery("");
    setDebouncedQuery("");
    void onSelectUser(user);
  }

  return (
    <div className={cn("flex min-w-0 flex-col gap-2", className)}>
      <div className="relative min-w-0">
        <Search
          aria-hidden="true"
          className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground"
        />
        <Input
          type="search"
          value={rawQuery}
          maxLength={100}
          disabled={disabled}
          autoComplete="off"
          spellCheck={false}
          aria-label="Search conversations and users"
          placeholder="Search conversations or @username"
          onChange={(event) => setRawQuery(event.target.value)}
          onKeyDown={handleKeyDown}
          className={cn(
            "min-h-11 pl-9 text-sm focus-visible:ring-offset-card [&::-webkit-search-cancel-button]:hidden [&::-webkit-search-decoration]:hidden",
            rawQuery.length > 0 && "pr-12",
          )}
        />
        {rawQuery.length > 0 && (
          <button
            type="button"
            disabled={disabled}
            aria-label="Clear search"
            onClick={handleClear}
            className="absolute right-0 top-1/2 inline-flex min-h-11 min-w-11 -translate-y-1/2 items-center justify-center rounded-md text-muted-foreground transition-colors duration-150 hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card disabled:cursor-not-allowed disabled:opacity-60"
          >
            <X aria-hidden="true" className="h-4 w-4" />
          </button>
        )}
      </div>

      {isActive && (
        <div className="flex min-w-0 flex-col gap-3" aria-label="Search results">
          {isSearching ? (
            <p role="status" className="px-3 py-2 text-sm text-muted-foreground">
              Searching...
            </p>
          ) : query.isError ? (
            <Alert variant={isRateLimited ? "info" : "destructive"} className="px-3 py-2.5">
              <AlertDescription className="text-sm">{errorMessage}</AlertDescription>
            </Alert>
          ) : !hasAnyResults ? (
            <p role="status" className="px-3 py-2 text-sm text-muted-foreground">
              No conversations or people matched your search.
            </p>
          ) : (
            <>
              {conversations.length > 0 && (
                <section aria-label="Conversations" className="flex min-w-0 flex-col gap-1">
                  <h3 className="px-3 pt-1 text-xs font-semibold text-muted-foreground">
                    Conversations
                  </h3>
                  <ul className="flex min-w-0 flex-col gap-1">
                    {conversations.map((conversation) => {
                      const title =
                        conversation.title ??
                        conversation.partner?.display_name ??
                        "Group";
                      return (
                        <li key={conversation.id} className="min-w-0">
                          <button
                            type="button"
                            disabled={disabled}
                            onClick={() => handleSelectConversation(conversation.id)}
                            className="flex min-h-11 w-full min-w-0 flex-col items-start justify-center rounded-md px-3 py-2 text-left transition-colors duration-150 hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            <span className="w-full truncate whitespace-pre text-sm font-medium leading-snug text-foreground">
                              {title}
                            </span>
                            {conversation.type !== "group" && conversation.partner && (
                              <span className="w-full truncate text-xs leading-snug text-muted-foreground">
                                @{conversation.partner.username}
                              </span>
                            )}
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </section>
              )}

              {users.length > 0 && (
                <section aria-label="People" className="flex min-w-0 flex-col gap-1">
                  <h3 className="px-3 pt-1 text-xs font-semibold text-muted-foreground">People</h3>
                  <ul className="flex min-w-0 flex-col gap-1">
                    {users.map((user) => (
                      <li key={user.id} className="min-w-0">
                        <button
                          type="button"
                          disabled={disabled}
                          onClick={() => handleSelectUser(user)}
                          className="flex min-h-11 w-full min-w-0 flex-col items-start justify-center rounded-md px-3 py-2 text-left transition-colors duration-150 hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card disabled:cursor-not-allowed disabled:opacity-60"
                        >
                          <span className="w-full truncate whitespace-pre text-sm font-medium leading-snug text-foreground">
                            {user.display_name}
                          </span>
                          <span className="w-full truncate text-xs leading-snug text-muted-foreground">
                            @{user.username}
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </section>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
