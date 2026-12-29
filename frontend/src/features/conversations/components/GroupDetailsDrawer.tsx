import { LogOut, UserPlus, X } from "lucide-react";
import {
  type KeyboardEvent as ReactKeyboardEvent,
  type RefObject,
  useEffect,
  useRef,
  useState,
} from "react";
import { createPortal } from "react-dom";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useAuthStore } from "@/lib/auth-store";
import { useGroupDetailQuery, useLeaveGroup } from "@/features/conversations/api";
import { AddGroupMembersView } from "@/features/conversations/components/AddGroupMembersView";
import { EditGroupForm } from "@/features/conversations/components/EditGroupForm";
import { GroupConfirmDialog } from "@/features/conversations/components/GroupConfirmDialog";
import { GroupMemberActionMenu } from "@/features/conversations/components/GroupMemberActionMenu";
import { ApiError } from "@/lib/api-client";
import { cn } from "@/lib/utils";

const FOCUSABLE_SELECTOR =
  'button:not([disabled]), input:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
const LIMIT_REACHED_MESSAGE = "This group has reached its 100-member limit.";

type DrawerView = "details" | "edit" | "add";

export interface GroupDetailsDrawerProps {
  open: boolean;
  conversationId: string | null;
  restoreFocusRef?: RefObject<HTMLElement | null>;
  onClose: () => void;
}

export function GroupDetailsDrawer({
  open,
  conversationId,
  restoreFocusRef,
  onClose,
}: GroupDetailsDrawerProps) {
  const drawerRef = useRef<HTMLDivElement>(null);
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const leaveButtonRef = useRef<HTMLButtonElement>(null);
  const previousFocusedRef = useRef<HTMLElement | null>(null);
  const wasOpenRef = useRef(false);

  const currentUserId = useAuthStore((state) => state.user?.id ?? null);
  const [view, setView] = useState<DrawerView>("details");
  const [memberActionError, setMemberActionError] = useState<string | null>(null);
  const [leaveDialogOpen, setLeaveDialogOpen] = useState(false);
  const [leaveError, setLeaveError] = useState<string | null>(null);

  const groupQuery = useGroupDetailQuery(conversationId, {
    enabled: open && conversationId !== null,
  });
  const leaveGroupMutation = useLeaveGroup(conversationId ?? "");

  useEffect(() => {
    setView("details");
    setMemberActionError(null);
    setLeaveDialogOpen(false);
    setLeaveError(null);
  }, [conversationId, open]);

  useEffect(() => {
    if (open && !wasOpenRef.current) {
      previousFocusedRef.current =
        document.activeElement instanceof HTMLElement ? document.activeElement : null;
      closeButtonRef.current?.focus();
    } else if (!open && wasOpenRef.current) {
      const target = restoreFocusRef?.current ?? previousFocusedRef.current;
      previousFocusedRef.current = null;
      target?.focus();
    }
    wasOpenRef.current = open;
  }, [open, restoreFocusRef]);

  useEffect(() => {
    if (!open || leaveDialogOpen) {
      return;
    }

    const handleWindowKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented || event.isComposing) {
        return;
      }
      event.preventDefault();
      event.stopPropagation();
      if (view !== "details") {
        setView("details");
      } else {
        onClose();
      }
    };

    window.addEventListener("keydown", handleWindowKeyDown);
    return () => {
      window.removeEventListener("keydown", handleWindowKeyDown);
    };
  }, [leaveDialogOpen, onClose, open, view]);

  if (!open || !conversationId) {
    return null;
  }

  const group = groupQuery.data ?? null;
  const isAdmin = group?.viewer_role === "admin";
  const activeAdminCount = group
    ? group.members.filter((m) => m.role === "admin").length
    : 0;
  const isAtLimit = group ? group.active_member_count >= group.max_members : false;

  const handleKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Tab") {
      const container = drawerRef.current;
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
      const active = document.activeElement as HTMLElement | null;
      if (event.shiftKey && (active === first || !container.contains(active))) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && active === last) {
        event.preventDefault();
        first.focus();
      }
    }
  };

  const headingLabel =
    view === "edit" ? "Edit group" : view === "add" ? "Add members" : "Group details";

  const errorMessage = groupQuery.isError
    ? groupQuery.error instanceof ApiError
      ? groupQuery.error.message
      : "Could not load group details. Please check your connection and try again."
    : null;

  const handleConfirmLeave = () => {
    setLeaveError(null);
    leaveGroupMutation.mutate(undefined, {
      onSuccess: () => {
        setLeaveDialogOpen(false);
        onClose();
      },
      onError: (error) => {
        setLeaveDialogOpen(false);
        setLeaveError(
          error instanceof ApiError
            ? error.message
            : "Could not leave group. Please check your connection and try again.",
        );
      },
    });
  };

  return (
    <>
      {createPortal(
        <div
          className="fixed inset-0 z-50 flex justify-end bg-foreground/25"
          onClick={onClose}
        >
      <div
        ref={drawerRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="group-details-title"
        onKeyDown={handleKeyDown}
        onClick={(event) => event.stopPropagation()}
        className="flex h-full w-full flex-col border-border bg-card text-foreground shadow-lg md:max-w-sm md:border-l"
      >
        <div className="flex shrink-0 items-center justify-between gap-2 border-b border-border px-4 py-3">
          <h2
            id="group-details-title"
            className="min-w-0 truncate text-base font-semibold leading-tight text-foreground"
          >
            {headingLabel}
          </h2>
          <Button
            ref={closeButtonRef}
            type="button"
            variant="ghost"
            size="icon"
            aria-label="Close group details"
            onClick={onClose}
            className="min-h-11 min-w-11 shrink-0 focus-visible:ring-offset-card"
          >
            <X aria-hidden="true" className="h-5 w-5" />
          </Button>
        </div>

        <div className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto px-4 py-4">
          {groupQuery.isLoading ? (
            <p role="status" className="text-sm text-muted-foreground">
              Loading group details...
            </p>
          ) : errorMessage ? (
            <Alert variant="destructive" role="alert">
              {errorMessage}
            </Alert>
          ) : group ? (
            view === "edit" && isAdmin ? (
              <EditGroupForm
                group={group}
                onCancel={() => setView("details")}
                onSaved={() => setView("details")}
              />
            ) : view === "add" && isAdmin ? (
              <AddGroupMembersView
                group={group}
                onCancel={() => setView("details")}
                onAdded={() => setView("details")}
              />
            ) : (
              <>
                <section className="flex flex-col gap-2">
                  <h3 className="break-words whitespace-pre-wrap text-lg font-semibold leading-snug text-foreground">
                    {group.name}
                  </h3>
                  {group.description ? (
                    <p className="break-words whitespace-pre-wrap text-sm leading-relaxed text-foreground">
                      {group.description}
                    </p>
                  ) : (
                    <p className="text-sm text-muted-foreground">No description set.</p>
                  )}
                  <p className="text-xs font-medium tabular-nums text-muted-foreground">
                    {group.active_member_count} / {group.max_members} members
                  </p>
                </section>

                {isAdmin && (
                  <section aria-label="Group management actions" className="flex flex-col gap-2">
                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => setView("edit")}
                        className="min-h-11 flex-1"
                      >
                        Edit group
                      </Button>
                      <Button
                        type="button"
                        variant="outline"
                        disabled={isAtLimit}
                        onClick={() => setView("add")}
                        className="min-h-11 flex-1 gap-1.5"
                      >
                        <UserPlus aria-hidden="true" className="h-4 w-4" />
                        Add members
                      </Button>
                    </div>
                    {isAtLimit && (
                      <p className="text-xs text-muted-foreground">{LIMIT_REACHED_MESSAGE}</p>
                    )}
                  </section>
                )}

                <section aria-label="Group members" className="flex flex-col gap-2 border-t border-border pt-4">
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    Members
                  </h4>
                  {memberActionError && (
                    <Alert variant="destructive" role="alert">
                      {memberActionError}
                    </Alert>
                  )}
                  <ul className="flex flex-col divide-y divide-border">
                    {group.members.map((member) => {
                      const isMemberAdmin = member.role === "admin";
                      return (
                        <li
                          key={member.id}
                          className="flex min-h-11 items-center justify-between gap-2 py-2.5"
                        >
                          <div className="min-w-0 flex-1">
                            <p className="truncate whitespace-pre text-sm font-medium text-foreground">
                              {member.display_name}
                            </p>
                            <p className="truncate text-xs text-muted-foreground">
                              @{member.username}
                            </p>
                          </div>
                          <span
                            className={cn(
                              "shrink-0 rounded-full px-2.5 py-0.5 text-xs font-medium",
                              isMemberAdmin
                                ? "bg-primary/15 text-primary"
                                : "bg-muted text-muted-foreground",
                            )}
                          >
                            {isMemberAdmin ? "Admin" : "Regular Member"}
                          </span>
                          {isAdmin && currentUserId !== null && (
                            <GroupMemberActionMenu
                              conversationId={group.id}
                              groupName={group.name}
                              member={member}
                              viewerRole={group.viewer_role}
                              currentUserId={currentUserId}
                              activeAdminCount={activeAdminCount}
                              onActionStart={() => setMemberActionError(null)}
                              onError={(message) => setMemberActionError(message)}
                            />
                          )}
                        </li>
                      );
                    })}
                  </ul>
                </section>
              </>
            )
          ) : null}
        </div>

        {group && view === "details" && (
          <div className="shrink-0 border-t border-border bg-card px-4 py-3">
            {leaveError && (
              <Alert variant="destructive" role="alert" className="mb-2.5">
                {leaveError}
              </Alert>
            )}
            <Button
              ref={leaveButtonRef}
              type="button"
              variant="outline"
              disabled={leaveGroupMutation.isPending}
              onClick={() => {
                setLeaveError(null);
                setLeaveDialogOpen(true);
              }}
              className="min-h-11 w-full justify-center gap-2 border-destructive/40 text-destructive hover:bg-destructive/10 hover:text-destructive focus-visible:ring-destructive"
            >
              <LogOut aria-hidden="true" className="h-4 w-4 shrink-0" />
              Leave group
            </Button>
          </div>
        )}
      </div>
        </div>,
        document.body,
      )}

      {group && (
        <GroupConfirmDialog
          open={leaveDialogOpen}
          variant="leave_group"
          groupName={group.name}
          isPending={leaveGroupMutation.isPending}
          restoreFocusRef={leaveButtonRef}
          onCancel={() => setLeaveDialogOpen(false)}
          onConfirm={handleConfirmLeave}
        />
      )}
    </>
  );
}
