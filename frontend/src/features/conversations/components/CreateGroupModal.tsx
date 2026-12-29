import { Search, X } from "lucide-react";
import {
  type FormEvent,
  type KeyboardEvent as ReactKeyboardEvent,
  type RefObject,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";
import { createPortal } from "react-dom";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useCreateGroup, useDirectorySearch } from "@/features/conversations/api";
import {
  countCodePoints,
  GROUP_DESCRIPTION_MAX_LENGTH,
  GROUP_MAX_PARTICIPANTS,
  GROUP_NAME_MAX_LENGTH,
  validateGroupDescription,
  validateGroupName,
} from "@/features/conversations/group-validation";
import type {
  ConversationSummaryResponse,
  DirectoryUserEntry,
} from "@/features/conversations/types";
import { ApiError } from "@/lib/api-client";
import { useAuthStore } from "@/lib/auth-store";
import { cn } from "@/lib/utils";

const FOCUSABLE_SELECTOR =
  'button:not([disabled]), input:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
const MEMBER_NOT_ALLOWED_MESSAGE = "Some selected users cannot be added to this group.";

export interface CreateGroupModalProps {
  open: boolean;
  restoreFocusRef?: RefObject<HTMLElement | null>;
  onClose: () => void;
  onCreated: (conversation: ConversationSummaryResponse) => void;
}

export function CreateGroupModal({
  open,
  restoreFocusRef,
  onClose,
  onCreated,
}: CreateGroupModalProps) {
  const user = useAuthStore((state) => state.user);
  const createGroup = useCreateGroup();

  const titleId = useId();
  const nameInputId = useId();
  const nameErrorId = useId();
  const descInputId = useId();
  const descErrorId = useId();
  const searchInputId = useId();
  const participantsErrorId = useId();

  const dialogRef = useRef<HTMLDivElement>(null);
  const nameInputRef = useRef<HTMLInputElement>(null);
  const previousFocusedRef = useRef<HTMLElement | null>(null);
  const wasOpenRef = useRef(false);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [selectedUsers, setSelectedUsers] = useState<DirectoryUserEntry[]>([]);
  const [nameError, setNameError] = useState<string | null>(null);
  const [descriptionError, setDescriptionError] = useState<string | null>(null);
  const [participantsError, setParticipantsError] = useState<string | null>(null);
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

  const directoryQuery = useDirectorySearch(open ? debouncedQuery : "");
  const searchResults = (directoryQuery.data?.items ?? []).filter(
    (entry) => entry.id !== user?.id,
  );
  const selectedIds = new Set(selectedUsers.map((entry) => entry.id));

  useEffect(() => {
    if (open && !wasOpenRef.current) {
      previousFocusedRef.current =
        document.activeElement instanceof HTMLElement ? document.activeElement : null;
      setName("");
      setDescription("");
      setSearchQuery("");
      setDebouncedQuery("");
      setSelectedUsers([]);
      setNameError(null);
      setDescriptionError(null);
      setParticipantsError(null);
      setSubmitError(null);
      nameInputRef.current?.focus();
    } else if (!open && wasOpenRef.current) {
      const target = restoreFocusRef?.current ?? previousFocusedRef.current;
      previousFocusedRef.current = null;
      target?.focus();
    }
    wasOpenRef.current = open;
  }, [open, restoreFocusRef]);

  useEffect(() => {
    const restoreTarget = restoreFocusRef?.current ?? null;
    return () => {
      if (wasOpenRef.current) {
        const target = restoreTarget ?? previousFocusedRef.current;
        previousFocusedRef.current = null;
        wasOpenRef.current = false;
        target?.focus();
      }
    };
  }, [restoreFocusRef]);

  if (!open) {
    return null;
  }

  const trimmedNameCount = countCodePoints(name.trim());
  const trimmedDescCount = countCodePoints(
    description.replace(/\r\n/g, "\n").replace(/\r/g, "\n").trim(),
  );
  const totalParticipants = 1 + selectedUsers.length;
  const isPending = createGroup.isPending;

  const handleClose = () => {
    if (!isPending) {
      onClose();
    }
  };

  const handleKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      handleClose();
      return;
    }

    if (event.key === "Tab") {
      const container = dialogRef.current;
      if (!container) {
        return;
      }
      const focusable = Array.from(
        container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR),
      );
      if (focusable.length === 0) {
        event.preventDefault();
        return;
      }
      const first = focusable[0]!;
      const last = focusable[focusable.length - 1]!;
      const active = document.activeElement;
      if (event.shiftKey && active === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && active === last) {
        event.preventDefault();
        first.focus();
      }
    }
  };

  const handleSelectUser = (entry: DirectoryUserEntry) => {
    if (entry.id === user?.id || selectedIds.has(entry.id)) {
      return;
    }
    setSelectedUsers((prev) => [...prev, entry]);
    setParticipantsError(null);
    setSubmitError(null);
  };

  const handleRemoveUser = (targetId: string) => {
    setSelectedUsers((prev) => prev.filter((entry) => entry.id !== targetId));
    setParticipantsError(null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isPending) {
      return;
    }

    const nameCheck = validateGroupName(name);
    const descCheck = validateGroupDescription(description);
    const participantErr =
      selectedUsers.length < 1 || totalParticipants > GROUP_MAX_PARTICIPANTS
        ? "A group requires between 2 and 100 participants."
        : null;

    setNameError(nameCheck.error);
    setDescriptionError(descCheck.error);
    setParticipantsError(participantErr);
    setSubmitError(null);

    if (nameCheck.error || descCheck.error || participantErr) {
      return;
    }

    try {
      const result = await createGroup.mutateAsync({
        name: nameCheck.value,
        description: descCheck.value,
        member_ids: selectedUsers.map((entry) => entry.id),
      });
      onCreated(result.conversation);
      onClose();
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.code === "group_member_not_allowed") {
          setSubmitError(MEMBER_NOT_ALLOWED_MESSAGE);
        } else {
          if (error.fieldErrors?.name?.[0]) {
            setNameError(error.fieldErrors.name[0]);
          }
          if (error.fieldErrors?.description?.[0]) {
            setDescriptionError(error.fieldErrors.description[0]);
          }
          if (error.fieldErrors?.member_ids?.[0]) {
            setParticipantsError(error.fieldErrors.member_ids[0]);
          }
          setSubmitError(error.message);
        }
      } else {
        setSubmitError("Could not create this group. Please check your connection and try again.");
      }
    }
  };

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-4">
      <div
        aria-hidden="true"
        onClick={handleClose}
        className="absolute inset-0 bg-foreground/40"
      />
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onKeyDown={handleKeyDown}
        className="shadow-card relative z-10 flex max-h-[calc(100dvh-1.5rem)] w-full max-w-lg flex-col rounded-lg border border-border bg-card text-card-foreground sm:max-h-[calc(100dvh-2rem)]"
      >
        <div className="flex shrink-0 items-center justify-between gap-2 border-b border-border px-4 py-3 sm:px-6">
          <h2
            id={titleId}
            className="text-lg font-semibold leading-tight tracking-tight text-foreground"
          >
            New group
          </h2>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label="Close"
            disabled={isPending}
            onClick={handleClose}
            className="min-h-11 min-w-11 shrink-0"
          >
            <X aria-hidden="true" className="h-5 w-5" />
          </Button>
        </div>

        <form
          onSubmit={(event) => {
            void handleSubmit(event);
          }}
          noValidate
          className="flex min-h-0 flex-1 flex-col"
        >
          <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-4 py-4 sm:px-6">
            {submitError && (
              <Alert variant="destructive" role="alert">
                {submitError}
              </Alert>
            )}

            <div className="flex flex-col gap-1.5">
              <div className="flex items-baseline justify-between gap-2">
                <Label htmlFor={nameInputId}>Group name</Label>
                <span
                  className={cn(
                    "text-xs tabular-nums",
                    trimmedNameCount > GROUP_NAME_MAX_LENGTH
                      ? "text-destructive-text font-medium"
                      : "text-muted-foreground",
                  )}
                >
                  {trimmedNameCount} / {GROUP_NAME_MAX_LENGTH}
                </span>
              </div>
              <Input
                ref={nameInputRef}
                id={nameInputId}
                type="text"
                value={name}
                disabled={isPending}
                aria-invalid={nameError !== null}
                aria-describedby={nameError ? nameErrorId : undefined}
                placeholder="Enter a group name"
                onChange={(event) => {
                  setName(event.target.value);
                  if (nameError) {
                    setNameError(null);
                  }
                }}
                className="min-h-11"
              />
              {nameError && (
                <p id={nameErrorId} className="text-xs text-destructive-text">
                  {nameError}
                </p>
              )}
            </div>

            <div className="flex flex-col gap-1.5">
              <div className="flex items-baseline justify-between gap-2">
                <Label htmlFor={descInputId}>Description (optional)</Label>
                <span
                  className={cn(
                    "text-xs tabular-nums",
                    trimmedDescCount > GROUP_DESCRIPTION_MAX_LENGTH
                      ? "text-destructive-text font-medium"
                      : "text-muted-foreground",
                  )}
                >
                  {trimmedDescCount} / {GROUP_DESCRIPTION_MAX_LENGTH}
                </span>
              </div>
              <textarea
                id={descInputId}
                rows={3}
                value={description}
                disabled={isPending}
                aria-invalid={descriptionError !== null}
                aria-describedby={descriptionError ? descErrorId : undefined}
                placeholder="What is this group about?"
                onChange={(event) => {
                  setDescription(event.target.value);
                  if (descriptionError) {
                    setDescriptionError(null);
                  }
                }}
                className="flex w-full resize-y rounded-md border border-input bg-background px-3 py-2 text-sm text-foreground ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
              />
              {descriptionError && (
                <p id={descErrorId} className="text-xs text-destructive-text">
                  {descriptionError}
                </p>
              )}
            </div>

            <div className="flex flex-col gap-2">
              <div className="flex items-baseline justify-between gap-2">
                <Label htmlFor={searchInputId}>Add participants</Label>
                <span
                  className={cn(
                    "text-xs tabular-nums",
                    totalParticipants > GROUP_MAX_PARTICIPANTS
                      ? "text-destructive-text font-medium"
                      : "text-muted-foreground",
                  )}
                >
                  {totalParticipants} / {GROUP_MAX_PARTICIPANTS} members
                </span>
              </div>

              <div className="relative">
                <Search
                  aria-hidden="true"
                  className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground"
                />
                <Input
                  id={searchInputId}
                  type="search"
                  value={searchQuery}
                  disabled={isPending}
                  placeholder="Search users by name or @username"
                  onChange={(event) => setSearchQuery(event.target.value)}
                  className="min-h-11 pl-9"
                />
              </div>

              {selectedUsers.length > 0 && (
                <ul
                  aria-label="Selected participants"
                  className="flex flex-wrap gap-1.5"
                >
                  {selectedUsers.map((entry) => (
                    <li
                      key={entry.id}
                      className="inline-flex min-w-0 max-w-full items-center gap-1 rounded-full border border-border bg-muted pl-3 pr-1 text-xs text-foreground"
                    >
                      <span className="truncate whitespace-pre font-medium">
                        {entry.display_name}
                      </span>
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

              {participantsError && (
                <p id={participantsErrorId} className="text-xs text-destructive-text">
                  {participantsError}
                </p>
              )}

              {debouncedQuery.trim().length > 0 && (
                <div className="max-h-48 overflow-y-auto rounded-md border border-border bg-background">
                  {directoryQuery.isLoading ? (
                    <p className="px-3 py-3 text-xs text-muted-foreground">Searching users...</p>
                  ) : searchResults.length === 0 ? (
                    <p className="px-3 py-3 text-xs text-muted-foreground">No users found.</p>
                  ) : (
                    <div
                      role="listbox"
                      aria-label="Search results"
                      className="flex flex-col divide-y divide-border"
                    >
                      {searchResults.map((entry) => {
                        const isSelected = selectedIds.has(entry.id);
                        return (
                          <button
                            key={entry.id}
                            type="button"
                            disabled={isPending || isSelected}
                            onClick={() => handleSelectUser(entry)}
                            className={cn(
                              "flex min-h-11 w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring",
                              isSelected
                                ? "cursor-default bg-muted/60 text-muted-foreground"
                                : "hover:bg-muted text-foreground",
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
                              {isSelected ? "Selected" : "Add"}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>

          <div className="flex shrink-0 flex-col-reverse gap-2 border-t border-border px-4 py-3 sm:flex-row sm:justify-end sm:px-6">
            <Button
              type="button"
              variant="outline"
              disabled={isPending}
              onClick={handleClose}
              className="min-h-11 w-full sm:w-auto"
            >
              Cancel
            </Button>
            <Button
              type="submit"
              disabled={isPending}
              className="min-h-11 w-full sm:w-auto"
            >
              {isPending ? "Creating..." : "Create group"}
            </Button>
          </div>
        </form>
      </div>
    </div>,
    document.body,
  );
}
