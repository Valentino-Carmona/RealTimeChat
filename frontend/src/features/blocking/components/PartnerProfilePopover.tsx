import { X } from "lucide-react";
import { type KeyboardEvent as ReactKeyboardEvent, type RefObject, useEffect, useRef } from "react";
import { Button } from "@/components/ui/button";

export interface PartnerProfilePopoverProps {
  open: boolean;
  displayName: string;
  username: string;
  isBlockedByMe: boolean;
  isPending?: boolean;
  restoreFocusRef?: RefObject<HTMLElement | null>;
  onBlockClick: () => void;
  onUnblockClick: () => void;
  onClose: () => void;
}

export function PartnerProfilePopover({
  open,
  displayName,
  username,
  isBlockedByMe,
  isPending = false,
  restoreFocusRef,
  onBlockClick,
  onUnblockClick,
  onClose,
}: PartnerProfilePopoverProps) {
  const dialogRef = useRef<HTMLDivElement>(null);
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const previousFocusedElementRef = useRef<HTMLElement | null>(null);
  const wasOpenRef = useRef(false);

  useEffect(() => {
    if (open && !wasOpenRef.current) {
      previousFocusedElementRef.current =
        document.activeElement instanceof HTMLElement ? document.activeElement : null;
      closeButtonRef.current?.focus();
    } else if (!open && wasOpenRef.current) {
      const target = restoreFocusRef?.current ?? previousFocusedElementRef.current;
      previousFocusedElementRef.current = null;
      target?.focus();
    }
    wasOpenRef.current = open;
  }, [open, restoreFocusRef]);

  useEffect(() => {
    const restoreTarget = restoreFocusRef?.current ?? null;
    return () => {
      if (wasOpenRef.current) {
        const target = restoreTarget ?? previousFocusedElementRef.current;
        previousFocusedElementRef.current = null;
        wasOpenRef.current = false;
        target?.focus();
      }
    };
  }, [restoreFocusRef]);

  useEffect(() => {
    if (!open) {
      return;
    }

    const handleMouseDown = (event: MouseEvent) => {
      if (isPending) {
        return;
      }
      const target = event.target;
      if (!(target instanceof Node)) {
        return;
      }
      if (dialogRef.current?.contains(target)) {
        return;
      }
      if (restoreFocusRef?.current?.contains(target)) {
        return;
      }
      onClose();
    };

    document.addEventListener("mousedown", handleMouseDown);
    return () => {
      document.removeEventListener("mousedown", handleMouseDown);
    };
  }, [open, isPending, onClose, restoreFocusRef]);

  if (!open) {
    return null;
  }

  const handleKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      if (!isPending) {
        onClose();
      }
    }
  };

  return (
    <div
      ref={dialogRef}
      role="dialog"
      aria-label={`${displayName} profile`}
      onKeyDown={handleKeyDown}
      className="shadow-card absolute left-3 top-full z-40 mt-1.5 w-[min(calc(100vw-1.5rem),20rem)] max-w-full rounded-lg border border-border bg-card p-5 text-card-foreground sm:left-4"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1 pt-1">
          <h2 className="whitespace-pre truncate text-lg font-semibold leading-tight tracking-tight text-foreground">
            {displayName}
          </h2>
          <p className="mt-1 break-words text-sm text-muted-foreground">@{username}</p>
        </div>
        <Button
          ref={closeButtonRef}
          type="button"
          variant="ghost"
          size="icon"
          aria-label="Close"
          disabled={isPending}
          onClick={onClose}
          className="min-h-11 min-w-11 shrink-0"
        >
          <X className="size-4" aria-hidden="true" />
        </Button>
      </div>

      <div className="mt-6">
        {isBlockedByMe ? (
          <Button
            type="button"
            variant="outline"
            disabled={isPending}
            onClick={onUnblockClick}
            className="min-h-11 w-full"
          >
            {isPending ? "Unblocking..." : "Unblock"}
          </Button>
        ) : (
          <Button
            type="button"
            variant="destructive"
            disabled={isPending}
            onClick={onBlockClick}
            className="min-h-11 w-full"
          >
            Block
          </Button>
        )}
      </div>
    </div>
  );
}
