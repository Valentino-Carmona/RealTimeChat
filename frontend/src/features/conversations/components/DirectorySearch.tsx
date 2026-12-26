import { Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Input } from "@/components/ui/input";
import { hasSearchableDirectoryTerm, useDirectorySearch } from "@/features/conversations/api";
import type { DirectoryUserEntry } from "@/features/conversations/types";
import { ApiError } from "@/lib/api-client";
import { cn } from "@/lib/utils";

const SEARCH_DEBOUNCE_MS = 250;
const RATE_LIMITED_MESSAGE = "Too many attempts. Please wait a moment and try again.";
const GENERIC_ERROR_MESSAGE = "Could not search users right now. Please try again.";

export interface DirectorySearchProps {
  onSelectUser: (user: DirectoryUserEntry) => void | Promise<void>;
  onActiveChange?: (isActive: boolean) => void;
  disabled?: boolean;
  className?: string;
}

export function DirectorySearch({
  onSelectUser,
  onActiveChange,
  disabled = false,
  className,
}: DirectorySearchProps) {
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

  const query = useDirectorySearch(debouncedQuery);
  const isWaitingDebounce = isActive && debouncedQuery !== rawQuery;
  const isSearching = isActive && (isWaitingDebounce || query.isFetching);
  const items = query.data?.items ?? [];

  const errorMessage =
    query.error instanceof ApiError && query.error.status === 429
      ? RATE_LIMITED_MESSAGE
      : GENERIC_ERROR_MESSAGE;

  function handleSelect(user: DirectoryUserEntry) {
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
          aria-label="Search users"
          placeholder="Search users by name or @username"
          onChange={(event) => setRawQuery(event.target.value)}
          className="pl-9 text-sm focus-visible:ring-offset-card"
        />
      </div>

      {isActive && (
        <div className="flex min-w-0 flex-col gap-1" aria-label="User search results">
          {isSearching ? (
            <p
              role="status"
              className="px-3 py-2 text-sm text-muted-foreground"
            >
              Searching...
            </p>
          ) : query.isError ? (
            <Alert variant="destructive" className="px-3 py-2.5">
              <AlertDescription className="text-sm">{errorMessage}</AlertDescription>
            </Alert>
          ) : items.length === 0 ? (
            <p
              role="status"
              className="px-3 py-2 text-sm text-muted-foreground"
            >
              No users found.
            </p>
          ) : (
            <ul className="flex min-w-0 flex-col gap-1">
              {items.map((user) => (
                <li key={user.id} className="min-w-0">
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => handleSelect(user)}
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
          )}
        </div>
      )}
    </div>
  );
}
