import { X } from "lucide-react";
import {
  type KeyboardEvent as ReactKeyboardEvent,
  type RefObject,
  useEffect,
  useId,
  useRef,
} from "react";
import { createPortal } from "react-dom";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useMessageDetailsQuery } from "@/features/messaging/api";
import { MessageReceiptIndicator } from "@/features/messaging/components/MessageReceiptIndicator";
import { formatRelativeDateTime } from "@/features/messaging/date-format";
import type { ReceiptStatus, UserMessageFeedItem } from "@/features/messaging/types";
import { ApiError } from "@/lib/api-client";

const FOCUSABLE_SELECTOR =
  'button:not([disabled]), input:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

const RECEIPT_LABEL_BY_STATUS: Readonly<Record<ReceiptStatus, string>> = {
  sent: "Sent",
  delivered: "Delivered",
  read: "Read",
};

export interface MessageDetailsDrawerProps {
  open: boolean;
  conversationId: string | null;
  message: UserMessageFeedItem | null;
  isDeleted?: boolean;
  restoreFocusRef?: RefObject<HTMLElement | null>;
  onClose: () => void;
}

export function MessageDetailsDrawer({
  open,
  conversationId,
  message,
  isDeleted = false,
  restoreFocusRef,
  onClose,
}: MessageDetailsDrawerProps) {
  const headingId = useId();
  const drawerRef = useRef<HTMLDivElement>(null);
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const previousFocusedRef = useRef<HTMLElement | null>(null);
  const wasOpenRef = useRef(false);

  const messageId = message?.id ?? null;
  const effectiveDeleted = isDeleted || Boolean(message?.isDeleted);

  const detailsQuery = useMessageDetailsQuery(conversationId, messageId, {
    enabled: open && conversationId !== null && messageId !== null && !effectiveDeleted,
  });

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
    if (!open) {
      return;
    }

    const handleWindowKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented || event.isComposing) {
        return;
      }
      event.preventDefault();
      event.stopPropagation();
      onClose();
    };

    window.addEventListener("keydown", handleWindowKeyDown);
    return () => {
      window.removeEventListener("keydown", handleWindowKeyDown);
    };
  }, [onClose, open]);

  if (!open || !conversationId || !message) {
    return null;
  }

  const handleKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (event.key !== "Tab") {
      return;
    }
    const container = drawerRef.current;
    if (!container) {
      return;
    }
    const focusable = Array.from(container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR));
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
  };

  const isDeletedError =
    detailsQuery.error instanceof ApiError &&
    detailsQuery.error.code === "message_already_deleted";
  const showDeletedState = effectiveDeleted || isDeletedError;

  const details = detailsQuery.data ?? null;
  const activeStatus: ReceiptStatus =
    details?.receipt_status ?? message.receiptStatus ?? "sent";
  const readBy = details?.read_by ?? [];
  const unreadBy = details?.unread_by ?? [];
  const isSoloOrEmpty = readBy.length === 0 && unreadBy.length === 0;

  return createPortal(
    <div
      className="fixed inset-0 z-50 flex justify-end bg-background/60 backdrop-blur-xs"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <div
        ref={drawerRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={headingId}
        onKeyDown={handleKeyDown}
        className="flex h-full w-full min-w-0 flex-col border-l border-border bg-card text-foreground shadow-card md:w-96"
      >
        <div className="flex shrink-0 items-center justify-between gap-2 border-b border-border px-4 py-2">
          <h2 id={headingId} className="min-w-0 truncate text-base font-semibold">
            Message details
          </h2>
          <Button
            ref={closeButtonRef}
            type="button"
            variant="ghost"
            size="icon"
            aria-label="Close message details"
            onClick={onClose}
            className="min-h-11 min-w-11 shrink-0"
          >
            <X aria-hidden="true" className="h-5 w-5" />
          </Button>
        </div>

        <div className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto px-4 py-4">
          {showDeletedState ? (
            <p className="rounded-md border border-border bg-muted/40 px-3 py-3 text-sm text-muted-foreground">
              This message was deleted.
            </p>
          ) : (
            <>
              <div className="flex min-w-0 flex-col gap-2 rounded-xl border border-border/70 bg-bubble-own px-3 py-2.5 text-bubble-own-foreground">
                <p className="m-0 line-clamp-4 min-w-0 whitespace-pre-wrap break-words text-sm leading-relaxed [overflow-wrap:anywhere]">
                  {message.body}
                </p>
                <div className="flex items-center justify-between gap-2 text-xs text-bubble-own-meta">
                  <span className="tabular-nums">
                    {formatRelativeDateTime(message.createdAt)}
                  </span>
                  <span className="inline-flex items-center gap-1.5 font-medium">
                    <MessageReceiptIndicator status={activeStatus} />
                    <span>{RECEIPT_LABEL_BY_STATUS[activeStatus]}</span>
                  </span>
                </div>
              </div>

              {detailsQuery.isLoading ? (
                <p role="status" className="text-sm text-muted-foreground">
                  Loading message details...
                </p>
              ) : detailsQuery.isError ? (
                <Alert variant="destructive" role="alert">
                  {detailsQuery.error instanceof ApiError
                    ? detailsQuery.error.message
                    : "Could not load message details. Please try again."}
                </Alert>
              ) : isSoloOrEmpty ? (
                <p className="text-sm leading-relaxed text-muted-foreground">
                  No other active members are eligible to read this message.
                </p>
              ) : (
                <>
                  <section aria-label="Read by" className="flex min-w-0 flex-col gap-2">
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="text-sm font-semibold text-foreground">Read by</h3>
                      <span className="text-xs font-medium tabular-nums text-muted-foreground">
                        {readBy.length}
                      </span>
                    </div>
                    {readBy.length === 0 ? (
                      <p className="text-sm text-muted-foreground">
                        No one has read this message yet.
                      </p>
                    ) : (
                      <ul className="flex min-w-0 flex-col divide-y divide-border/60 rounded-lg border border-border/70">
                        {readBy.map((entry) => (
                          <li
                            key={entry.user_id}
                            className="flex min-w-0 items-start justify-between gap-3 px-3 py-2.5"
                          >
                            <div className="min-w-0 flex-1">
                              <p className="m-0 truncate text-sm font-medium text-foreground">
                                {entry.display_name}
                              </p>
                              <p className="m-0 truncate text-xs text-muted-foreground">
                                @{entry.username}
                              </p>
                            </div>
                            <time
                              dateTime={entry.read_at}
                              className="shrink-0 whitespace-nowrap text-xs tabular-nums text-muted-foreground"
                            >
                              {formatRelativeDateTime(entry.read_at)}
                            </time>
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>

                  <section aria-label="Not yet read" className="flex min-w-0 flex-col gap-2">
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="text-sm font-semibold text-foreground">Not yet read</h3>
                      <span className="text-xs font-medium tabular-nums text-muted-foreground">
                        {unreadBy.length}
                      </span>
                    </div>
                    {unreadBy.length === 0 ? (
                      <p className="text-sm text-muted-foreground">
                        Everyone has read this message.
                      </p>
                    ) : (
                      <ul className="flex min-w-0 flex-col divide-y divide-border/60 rounded-lg border border-border/70">
                        {unreadBy.map((entry) => (
                          <li
                            key={entry.user_id}
                            className="flex min-w-0 flex-col px-3 py-2.5"
                          >
                            <p className="m-0 truncate text-sm font-medium text-foreground">
                              {entry.display_name}
                            </p>
                            <p className="m-0 truncate text-xs text-muted-foreground">
                              @{entry.username}
                            </p>
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>
                </>
              )}
            </>
          )}
        </div>
      </div>
    </div>,
    document.body,
  );
}
