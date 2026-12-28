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

export interface DeleteMessageDialogProps {
  open: boolean;
  isPending?: boolean;
  errorMessage?: string | null;
  restoreFocusRef?: RefObject<HTMLElement | null>;
  onCancel: () => void;
  onConfirm: () => void;
}

export function DeleteMessageDialog({
  open,
  isPending = false,
  errorMessage = null,
  restoreFocusRef,
  onCancel,
  onConfirm,
}: DeleteMessageDialogProps) {
  const titleId = useId();
  const descriptionId = useId();
  const cancelButtonRef = useRef<HTMLButtonElement>(null);
  const confirmButtonRef = useRef<HTMLButtonElement>(null);
  const previousFocusedElementRef = useRef<HTMLElement | null>(null);
  const wasOpenRef = useRef(false);

  useEffect(() => {
    if (open && !wasOpenRef.current) {
      previousFocusedElementRef.current =
        document.activeElement instanceof HTMLElement ? document.activeElement : null;
      cancelButtonRef.current?.focus();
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

  if (!open) {
    return null;
  }

  const handleKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      if (!isPending) {
        onCancel();
      }
      return;
    }

    if (event.key === "Tab") {
      const cancelEl = cancelButtonRef.current;
      const confirmEl = confirmButtonRef.current;
      if (!cancelEl || !confirmEl || isPending) {
        event.preventDefault();
        return;
      }

      const active = document.activeElement;
      event.preventDefault();
      if (event.shiftKey) {
        if (active === cancelEl) {
          confirmEl.focus();
        } else {
          cancelEl.focus();
        }
      } else if (active === confirmEl) {
        cancelEl.focus();
      } else {
        confirmEl.focus();
      }
    }
  };

  const handleBackdropClick = () => {
    if (!isPending) {
      onCancel();
    }
  };

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div
        data-testid="delete-message-dialog-backdrop"
        aria-hidden="true"
        onClick={handleBackdropClick}
        className="absolute inset-0 bg-foreground/40"
      />
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={descriptionId}
        onKeyDown={handleKeyDown}
        className="shadow-card relative z-10 max-h-[calc(100dvh-2rem)] w-full max-w-md overflow-y-auto rounded-lg border border-border bg-card p-6 text-card-foreground"
      >
        <h2
          id={titleId}
          className="text-lg font-semibold leading-tight tracking-tight text-foreground"
        >
          Delete message?
        </h2>
        <p id={descriptionId} className="mt-2.5 text-sm leading-relaxed text-muted-foreground">
          This message will be permanently deleted for everyone in this conversation.
        </p>

        {errorMessage && (
          <Alert variant="destructive" role="alert" className="mt-4 py-2 text-sm">
            {errorMessage}
          </Alert>
        )}

        <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button
            ref={cancelButtonRef}
            type="button"
            variant="outline"
            disabled={isPending}
            onClick={onCancel}
            className="min-h-11 w-full sm:w-auto"
          >
            Cancel
          </Button>
          <Button
            ref={confirmButtonRef}
            type="button"
            variant="destructive"
            disabled={isPending}
            onClick={onConfirm}
            className="min-h-11 w-full sm:w-auto"
          >
            {isPending ? "Deleting..." : "Delete"}
          </Button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
