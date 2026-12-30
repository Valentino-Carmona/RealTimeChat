import { Info, MoreVertical, Pencil, Reply, Trash2 } from "lucide-react";
import {
  type KeyboardEvent,
  type RefObject,
  useCallback,
  useEffect,
  useId,
  useImperativeHandle,
  useRef,
  useState,
} from "react";
import { isWithinEditDeleteWindow } from "@/features/messaging/validation";
import { cn } from "@/lib/utils";

export interface MessageActionMenuHandle {
  open: () => boolean;
  close: () => void;
}

export interface MessageActionMenuProps {
  readonly isOwn: boolean;
  readonly isDeleted: boolean;
  readonly canModifyMessages: boolean;
  readonly canReply?: boolean;
  readonly createdAt: string;
  readonly showTrigger?: boolean;
  readonly revealOnGroupHover?: boolean;
  readonly onReply?: () => void;
  readonly onDetails?: () => void;
  readonly onEdit?: () => void;
  readonly onDelete?: () => void;
  readonly onOpenChange?: (open: boolean) => void;
  readonly triggerRef?: RefObject<HTMLButtonElement | null>;
  readonly handleRef?: RefObject<MessageActionMenuHandle | null>;
}

interface ActionEntry {
  readonly id: string;
  readonly label: string;
  readonly destructive?: boolean;
  readonly icon: typeof Pencil;
  readonly onSelect: () => void;
}

export function MessageActionMenu({
  isOwn,
  isDeleted,
  canModifyMessages,
  canReply = true,
  createdAt,
  showTrigger = true,
  revealOnGroupHover = false,
  onReply,
  onDetails,
  onEdit,
  onDelete,
  onOpenChange,
  triggerRef: externalTriggerRef,
  handleRef,
}: MessageActionMenuProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [openSnapshotActions, setOpenSnapshotActions] = useState<ActionEntry[]>([]);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const internalTriggerRef = useRef<HTMLButtonElement | null>(null);
  const triggerRef = externalTriggerRef ?? internalTriggerRef;
  const itemRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const menuId = useId();

  const buildActions = useCallback(
    (nowMs: number): ActionEntry[] => {
      if (isDeleted) {
        return [];
      }
      const entries: ActionEntry[] = [];
      if (canReply && onReply) {
        entries.push({ id: "reply", label: "Reply", icon: Reply, onSelect: onReply });
      }
      if (isOwn && canModifyMessages && onDetails) {
        entries.push({ id: "details", label: "Message details", icon: Info, onSelect: onDetails });
      }
      const canEditOrDelete =
        isOwn && canModifyMessages && isWithinEditDeleteWindow(createdAt, nowMs);
      if (canEditOrDelete && onEdit) {
        entries.push({ id: "edit", label: "Edit", icon: Pencil, onSelect: onEdit });
      }
      if (canEditOrDelete && onDelete) {
        entries.push({
          id: "delete",
          label: "Delete",
          destructive: true,
          icon: Trash2,
          onSelect: onDelete,
        });
      }
      return entries;
    },
    [
      canModifyMessages,
      canReply,
      createdAt,
      isDeleted,
      isOwn,
      onDelete,
      onDetails,
      onEdit,
      onReply,
    ],
  );

  const closeMenu = useCallback(
    (restoreFocus: boolean) => {
      setIsOpen(false);
      setOpenSnapshotActions([]);
      onOpenChange?.(false);
      if (restoreFocus) {
        triggerRef.current?.focus();
      }
    },
    [onOpenChange, triggerRef],
  );

  const openMenu = useCallback((): boolean => {
    const freshActions = buildActions(Date.now());
    if (freshActions.length === 0) {
      return false;
    }
    setOpenSnapshotActions(freshActions);
    setIsOpen(true);
    onOpenChange?.(true);
    return true;
  }, [buildActions, onOpenChange]);

  useImperativeHandle(
    handleRef,
    () => ({
      open: openMenu,
      close: () => closeMenu(false),
    }),
    [closeMenu, openMenu],
  );

  useEffect(() => {
    if (!isOpen) {
      return;
    }
    const handleOutsideInteraction = (event: MouseEvent | TouchEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        closeMenu(false);
      }
    };
    const handleWindowEscape = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        closeMenu(true);
      }
    };
    document.addEventListener("mousedown", handleOutsideInteraction);
    document.addEventListener("touchstart", handleOutsideInteraction);
    window.addEventListener("keydown", handleWindowEscape, true);
    return () => {
      document.removeEventListener("mousedown", handleOutsideInteraction);
      document.removeEventListener("touchstart", handleOutsideInteraction);
      window.removeEventListener("keydown", handleWindowEscape, true);
    };
  }, [closeMenu, isOpen]);

  useEffect(() => {
    if (isOpen && openSnapshotActions.length > 0) {
      itemRefs.current[0]?.focus();
    }
  }, [isOpen, openSnapshotActions.length]);

  const initialActions = buildActions(Date.now());
  if (!isOpen && (!showTrigger || initialActions.length === 0)) {
    return null;
  }

  function handleTriggerClick() {
    if (isOpen) {
      closeMenu(false);
      return;
    }
    openMenu();
  }

  function handleMenuKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      closeMenu(true);
      return;
    }
    if (openSnapshotActions.length === 0) {
      return;
    }
    const activeIdx = itemRefs.current.findIndex((el) => el === document.activeElement);
    if (event.key === "ArrowDown") {
      event.preventDefault();
      const nextIdx = activeIdx < 0 ? 0 : (activeIdx + 1) % openSnapshotActions.length;
      itemRefs.current[nextIdx]?.focus();
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      const prevIdx =
        activeIdx < 0
          ? openSnapshotActions.length - 1
          : (activeIdx - 1 + openSnapshotActions.length) % openSnapshotActions.length;
      itemRefs.current[prevIdx]?.focus();
    }
  }

  return (
    <div
      ref={containerRef}
      className={cn(showTrigger ? "relative shrink-0 self-start" : "relative h-0 w-full")}
    >
      {showTrigger && (
        <button
          ref={triggerRef}
          type="button"
          aria-label="Message actions"
          aria-haspopup="menu"
          aria-expanded={isOpen}
          aria-controls={isOpen ? menuId : undefined}
          onClick={handleTriggerClick}
          className={cn(
            "inline-flex min-h-11 min-w-11 items-center justify-center rounded-md text-muted-foreground transition-[opacity,color,background-color] hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1 focus-visible:ring-offset-background motion-reduce:transition-none",
            revealOnGroupHover &&
              !isOpen &&
              "opacity-0 group-hover/message:opacity-100 group-focus-within/message:opacity-100 focus-visible:opacity-100",
            revealOnGroupHover && isOpen && "opacity-100",
          )}
        >
          <MoreVertical aria-hidden="true" className="h-4 w-4" />
        </button>
      )}

      {isOpen && openSnapshotActions.length > 0 && (
        <div
          id={menuId}
          role="menu"
          aria-label="Message actions"
          onKeyDown={handleMenuKeyDown}
          className={cn(
            "absolute top-full z-40 mt-1 min-w-[8.5rem] rounded-md border border-border bg-card p-1 shadow-card",
            isOwn ? "right-0" : "left-0",
          )}
        >
          {openSnapshotActions.map((action, index) => {
            const Icon = action.icon;
            return (
              <button
                key={action.id}
                ref={(el) => {
                  itemRefs.current[index] = el;
                }}
                type="button"
                role="menuitem"
                onClick={() => {
                  closeMenu(false);
                  action.onSelect();
                }}
                className={cn(
                  "flex min-h-11 w-full items-center gap-2 rounded-sm px-3 py-2 text-left text-sm font-medium transition-colors hover:bg-muted focus-visible:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  action.destructive ? "text-destructive" : "text-foreground",
                )}
              >
                <Icon
                  aria-hidden="true"
                  className={cn(
                    "h-3.5 w-3.5",
                    action.destructive ? "text-destructive" : "text-muted-foreground",
                  )}
                />
                <span>{action.label}</span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
