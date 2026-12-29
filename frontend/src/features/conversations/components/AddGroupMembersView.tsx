import { Search, X } from "lucide-react";
import { type FormEvent, useEffect, useId, useMemo, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAddGroupMembers, useDirectorySearch } from "@/features/conversations/api";
import type { DirectoryUserEntry, GroupDetailResponse } from "@/features/conversations/types";
import { ApiError } from "@/lib/api-client";
import { useAuthStore } from "@/lib/auth-store";
import { cn } from "@/lib/utils";

const LIMIT_REACHED_MESSAGE = "This group has reached its 100-member limit.";
const MEMBER_NOT_ALLOWED_MESSAGE = "Some selected users cannot be added to this group.";

export interface AddGroupMembersViewProps {
  group: GroupDetailResponse;
  onCancel: () => void;
  onAdded: (updatedGroup: GroupDetailResponse) => void;
}

export function AddGroupMembersView({ group, onCancel, onAdded }: AddGroupMembersViewProps) {
  const user = useAuthStore((state) => state.user);
  const addMembers = useAddGroupMembers(group.id);
  const searchInputId = useId();
  const capacityHintId = useId();

  const [searchQuery, setSearchQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [selectedUsers, setSelectedUsers] = useState<DirectoryUserEntry[]>([]);
  const [submitError, setSubmitError] = useState<string | null>(null);

  useEffect(() => {
    const trimmed = searchQuery.trim();
    if (!trimmed) {
      setDebouncedQuery("");
      return;
    }
    const timer = window.setTimeout(() => {
      setDebouncedQuery(searchQuery);
    }, 150);
    return () => {
      window.clearTimeout(timer);
    };
  }, [searchQuery]);

  const activeMemberIds = useMemo(
    () => new Set(group.members.map((member) => member.id)),
    [group.members],
  );
  const selectedIds = useMemo(
    () => new Set(selectedUsers.map((entry) => entry.id)),
    [selectedUsers],
  );

  const isAdmin = group.viewer_role === "admin";
  const remainingCapacity = Math.max(0, group.max_members - group.active_member_count);
  const isAtLimit = remainingCapacity === 0;
  const exceedsCapacity = selectedUsers.length > remainingCapacity;
  const isPending = addMembers.isPending;

  const directoryQuery = useDirectorySearch(isAdmin && !isAtLimit ? debouncedQuery : "");
  const searchResults = (directoryQuery.data?.items ?? []).filter(
    (entry) => entry.id !== user?.id,
  );

  if (!isAdmin) {
    return null;
  }

  const handleSelectUser = (entry: DirectoryUserEntry) => {
    if (
      isPending ||
      isAtLimit ||
      entry.id === user?.id ||
      activeMemberIds.has(entry.id) ||
      selectedIds.has(entry.id)
    ) {
      return;
    }
    setSelectedUsers((prev) => [...prev, entry]);
    setSubmitError(null);
  };

  const handleRemoveUser = (targetId: string) => {
    setSelectedUsers((prev) => prev.filter((entry) => entry.id !== targetId));
    setSubmitError(null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isPending || isAtLimit || exceedsCapacity || selectedUsers.length === 0) {
      return;
    }
    setSubmitError(null);
    try {
      const result = await addMembers.mutateAsync({
        user_ids: selectedUsers.map((entry) => entry.id),
      });
      setSelectedUsers([]);
      setSearchQuery("");
      setDebouncedQuery("");
      onAdded(result.group);
    } catch (error) {
      if (error instanceof ApiError) {
        setSubmitError(
          error.code === "group_member_not_allowed" ? MEMBER_NOT_ALLOWED_MESSAGE : error.message,
        );
      } else {
        setSubmitError("Could not add members right now. Please check your connection and try again.");
      }
    }
  };

  const capacityText = isAtLimit
    ? LIMIT_REACHED_MESSAGE
    : `You can add up to ${remainingCapacity} more member${remainingCapacity === 1 ? "" : "s"}.`;

  return (
    <form
      onSubmit={(event) => {
        void handleSubmit(event);
      }}
      noValidate
      className="flex flex-col gap-4"
    >
      {submitError && (
        <Alert variant="destructive" role="alert">
          {submitError}
        </Alert>
      )}

      <div className="flex flex-col gap-1.5">
        <div className="flex items-baseline justify-between gap-2">
          <Label htmlFor={searchInputId}>Search users to add</Label>
          <span className="text-xs tabular-nums text-muted-foreground">
            {group.active_member_count + selectedUsers.length} / {group.max_members}
          </span>
        </div>

        <p
          id={capacityHintId}
          className={cn(
            "text-xs",
            isAtLimit || exceedsCapacity ? "font-medium text-destructive-text" : "text-muted-foreground",
          )}
        >
          {exceedsCapacity ? LIMIT_REACHED_MESSAGE : capacityText}
        </p>

        <div className="relative">
          <Search
            aria-hidden="true"
            className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground"
          />
          <Input
            id={searchInputId}
            type="search"
            value={searchQuery}
            disabled={isPending || isAtLimit}
            aria-describedby={capacityHintId}
            placeholder="Search by name or @username"
            onChange={(event) => setSearchQuery(event.target.value)}
            className="min-h-11 pl-9"
          />
        </div>
      </div>

      {selectedUsers.length > 0 && (
        <ul aria-label="Selected users to add" className="flex flex-wrap gap-1.5">
          {selectedUsers.map((entry) => (
            <li
              key={entry.id}
              className="inline-flex min-w-0 max-w-full items-center gap-1 rounded-full border border-border bg-muted pl-3 pr-1 text-xs text-foreground"
            >
              <span className="truncate whitespace-pre font-medium">{entry.display_name}</span>
              <button
                type="button"
                aria-label={`Remove ${entry.display_name}`}
                disabled={isPending}
                onClick={() => handleRemoveUser(entry.id)}
                className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-muted-foreground hover:bg-background hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <X aria-hidden="true" className="h-3.5 w-3.5" />
              </button>
            </li>
          ))}
        </ul>
      )}

      {!isAtLimit && debouncedQuery.trim().length > 0 && (
        <div className="max-h-56 overflow-y-auto rounded-md border border-border bg-background">
          {directoryQuery.isLoading ? (
            <p className="px-3 py-3 text-xs text-muted-foreground">Searching users...</p>
          ) : searchResults.length === 0 ? (
            <p className="px-3 py-3 text-xs text-muted-foreground">No users found.</p>
          ) : (
            <div
              role="listbox"
              aria-label="Users matching search"
              className="flex flex-col divide-y divide-border"
            >
              {searchResults.map((entry) => {
                const alreadyActive = activeMemberIds.has(entry.id);
                const isSelected = selectedIds.has(entry.id);
                const disabled = isPending || alreadyActive || isSelected;
                return (
                  <button
                    key={entry.id}
                    type="button"
                    disabled={disabled}
                    onClick={() => handleSelectUser(entry)}
                    className={cn(
                      "flex min-h-11 w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring",
                      disabled
                        ? "cursor-default bg-muted/60 text-muted-foreground"
                        : "text-foreground hover:bg-muted",
                    )}
                  >
                    <span className="min-w-0 flex-1">
                      <span className="block truncate whitespace-pre font-medium">
                        {entry.display_name}
                      </span>
                      <span className="block truncate text-xs text-muted-foreground">
                        @{entry.username}
                      </span>
                    </span>
                    <span className="shrink-0 text-xs font-medium text-muted-foreground">
                      {alreadyActive ? "Already in group" : isSelected ? "Selected" : "Add"}
                    </span>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      )}

      <div className="flex flex-col-reverse gap-2 pt-1 sm:flex-row sm:justify-end">
        <Button
          type="button"
          variant="outline"
          disabled={isPending}
          onClick={onCancel}
          className="min-h-11 w-full sm:w-auto"
        >
          Cancel
        </Button>
        <Button
          type="submit"
          disabled={isPending || isAtLimit || exceedsCapacity || selectedUsers.length === 0}
          className="min-h-11 w-full sm:w-auto"
        >
          {isPending ? "Adding..." : "Add selected"}
        </Button>
      </div>
    </form>
  );
}
