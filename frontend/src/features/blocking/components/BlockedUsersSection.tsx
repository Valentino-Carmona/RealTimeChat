import { AlertCircle, ShieldOff } from "lucide-react";
import * as React from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { useBlockedUsersQuery, useUnblockUser } from "@/features/blocking/api";
import { ApiError } from "@/lib/api-client";

const BLOCKED_USERS_HEADING_ID = "settings-blocked-users-heading";

function getErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError && error.message.trim().length > 0) {
    return error.message;
  }
  return fallback;
}

export function BlockedUsersSection() {
  const blockedUsersQuery = useBlockedUsersQuery();
  const unblockUser = useUnblockUser();

  const [pendingUserId, setPendingUserId] = React.useState<string | null>(null);
  const [actionError, setActionError] = React.useState<string | null>(null);

  const handleUnblock = (userId: string): void => {
    setActionError(null);
    setPendingUserId(userId);
    unblockUser.mutate(userId, {
      onError: (error) => {
        setActionError(
          getErrorMessage(error, "Unable to unblock this user right now. Please try again."),
        );
      },
      onSettled: () => {
        setPendingUserId(null);
      },
    });
  };

  const items = blockedUsersQuery.data?.items ?? [];
  const fetchErrorMessage = blockedUsersQuery.isError
    ? getErrorMessage(
        blockedUsersQuery.error,
        "Unable to load your blocked users right now. Please try again.",
      )
    : null;

  return (
    <section aria-labelledby={BLOCKED_USERS_HEADING_ID} className="mt-10">
      <div className="mb-4">
        <h2
          id={BLOCKED_USERS_HEADING_ID}
          className="text-xl font-semibold tracking-tight text-foreground"
        >
          Blocked users
        </h2>
        <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">
          People you block cannot send you direct messages or add you to groups. They are not
          notified.
        </p>
      </div>

      {actionError ? (
        <Alert variant="destructive" className="mb-4">
          <AlertDescription className="flex items-start gap-2">
            <AlertCircle aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{actionError}</span>
          </AlertDescription>
        </Alert>
      ) : null}

      <Card>
        <CardContent className="p-0">
          {blockedUsersQuery.isPending ? (
            <p
              role="status"
              aria-live="polite"
              className="px-6 py-8 text-sm text-muted-foreground"
            >
              Loading blocked users...
            </p>
          ) : fetchErrorMessage ? (
            <div className="p-6">
              <Alert variant="destructive">
                <AlertDescription className="flex items-start gap-2">
                  <AlertCircle aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{fetchErrorMessage}</span>
                </AlertDescription>
              </Alert>
            </div>
          ) : items.length === 0 ? (
            <div className="flex flex-col items-center justify-center px-6 py-10 text-center">
              <span
                aria-hidden="true"
                className="mb-3 inline-flex h-10 w-10 items-center justify-center rounded-full bg-muted text-muted-foreground"
              >
                <ShieldOff aria-hidden="true" className="h-5 w-5" />
              </span>
              <p className="text-sm font-medium text-foreground">No blocked users</p>
              <p className="mt-1 text-sm text-muted-foreground">You have not blocked anyone.</p>
            </div>
          ) : (
            <ul aria-label="Blocked users list" className="divide-y divide-border">
              {items.map((blockedUser) => {
                const isPending = pendingUserId === blockedUser.id;
                return (
                  <li
                    key={blockedUser.id}
                    className="flex items-center justify-between gap-3 px-4 py-3 sm:px-6"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="truncate whitespace-pre text-sm font-medium leading-snug text-foreground">
                        {blockedUser.display_name}
                      </p>
                      <p className="truncate text-xs leading-snug text-muted-foreground">
                        @{blockedUser.username}
                      </p>
                    </div>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={isPending}
                      aria-label={
                        isPending
                          ? `Unblocking ${blockedUser.display_name}`
                          : `Unblock ${blockedUser.display_name}`
                      }
                      onClick={() => handleUnblock(blockedUser.id)}
                      className="min-h-11 min-w-11 shrink-0 px-4"
                    >
                      {isPending ? "Unblocking..." : "Unblock"}
                    </Button>
                  </li>
                );
              })}
            </ul>
          )}
        </CardContent>
      </Card>
    </section>
  );
}
