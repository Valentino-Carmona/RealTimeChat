import { ChevronDown, ChevronUp, X } from "lucide-react";
import { type KeyboardEvent, type RefObject, useEffect, useRef } from "react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";

const SEARCH_DEBOUNCE_MS = 250;

export interface ConversationSearchBarProps {
  query: string;
  onQueryChange: (rawQuery: string) => void;
  onDebouncedQueryChange?: (trimmedQuery: string) => void;
  totalMatches: number;
  activeIndex: number;
  hasCompletedSearch: boolean;
  isLoading?: boolean;
  errorMessage?: string | null;
  onPrevious: () => void;
  onNext: () => void;
  onClose: () => void;
  restoreFocusRef?: RefObject<HTMLElement | null>;
}

export function ConversationSearchBar({
  query,
  onQueryChange,
  onDebouncedQueryChange,
  totalMatches,
  activeIndex,
  hasCompletedSearch,
  isLoading = false,
  errorMessage = null,
  onPrevious,
  onNext,
  onClose,
  restoreFocusRef,
}: ConversationSearchBarProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const didMountRef = useRef(false);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  useEffect(() => {
    if (!onDebouncedQueryChange) {
      return;
    }
    const trimmed = query.trim();
    if (!didMountRef.current) {
      didMountRef.current = true;
      if (trimmed.length === 0) {
        return;
      }
    }
    const timer = window.setTimeout(() => {
      onDebouncedQueryChange(trimmed);
    }, SEARCH_DEBOUNCE_MS);
    return () => {
      window.clearTimeout(timer);
    };
  }, [query, onDebouncedQueryChange]);

  function handleClose() {
    onClose();
    restoreFocusRef?.current?.focus();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      handleClose();
      return;
    }
    if (event.key === "Enter" && event.target === inputRef.current && totalMatches > 0) {
      event.preventDefault();
      if (event.shiftKey) {
        onPrevious();
      } else {
        onNext();
      }
    }
  }

  const trimmedQuery = query.trim();
  const showStatus =
    trimmedQuery.length > 0 && hasCompletedSearch && !isLoading && !errorMessage;
  const statusText = showStatus
    ? totalMatches > 0
      ? `${activeIndex + 1} of ${totalMatches}`
      : "No matches found"
    : isLoading && trimmedQuery.length > 0
      ? "Searching..."
      : "";
  const navDisabled = totalMatches <= 1;

  return (
    <div
      role="search"
      aria-label="Search messages in conversation"
      onKeyDown={handleKeyDown}
      className="flex shrink-0 flex-col gap-1.5 border-b border-border bg-card px-2 py-2 md:px-4"
    >
      <div className="flex min-w-0 flex-wrap items-center gap-1.5 sm:flex-nowrap">
        <input
          ref={inputRef}
          type="search"
          value={query}
          onChange={(event) => onQueryChange(event.target.value)}
          aria-label="Search in conversation"
          placeholder="Search in conversation..."
          className="h-11 min-w-0 flex-1 rounded-md border border-input bg-background px-3 text-sm text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1 focus-visible:ring-offset-card"
        />

        <span
          role="status"
          aria-live="polite"
          className="min-w-0 shrink-0 whitespace-nowrap px-1 text-xs font-medium tabular-nums text-muted-foreground"
        >
          {statusText}
        </span>

        <div className="flex shrink-0 items-center gap-0.5">
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label="Previous match"
            disabled={navDisabled}
            onClick={onPrevious}
            className="min-h-11 min-w-11 shrink-0 focus-visible:ring-offset-card"
          >
            <ChevronUp aria-hidden="true" className="h-4 w-4" />
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label="Next match"
            disabled={navDisabled}
            onClick={onNext}
            className="min-h-11 min-w-11 shrink-0 focus-visible:ring-offset-card"
          >
            <ChevronDown aria-hidden="true" className="h-4 w-4" />
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label="Close search"
            onClick={handleClose}
            className="min-h-11 min-w-11 shrink-0 focus-visible:ring-offset-card"
          >
            <X aria-hidden="true" className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {errorMessage && (
        <Alert variant="destructive" role="alert" className="py-1.5 text-xs">
          {errorMessage}
        </Alert>
      )}
    </div>
  );
}
