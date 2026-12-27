import { MoreVertical, type LucideIcon } from "lucide-react";
import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
  type RefObject,
} from "react";
import { cn } from "@/lib/utils";

export interface ConversationActionMenuItem {
  id: string;
  label: string;
  icon?: LucideIcon;
  destructive?: boolean;
  disabled?: boolean;
  onSelect: () => void;
}

export interface ConversationActionMenuProps {
  triggerLabel: string;
  items: readonly ConversationActionMenuItem[];
  disabled?: boolean;
  align?: "start" | "end";
  className?: string;
  triggerClassName?: string;
  menuClassName?: string;
  triggerRef?: RefObject<HTMLButtonElement | null>;
  onOpenChange?: (open: boolean) => void;
}

export function ConversationActionMenu({
  triggerLabel,
  items,
  disabled = false,
  align = "end",
  className,
  triggerClassName,
  menuClassName,
  triggerRef: externalTriggerRef,
  onOpenChange,
}: ConversationActionMenuProps) {
  const [isOpen, setIsOpen] = useState(false);
  const isOpenRef = useRef(false);
  const onOpenChangeRef = useRef(onOpenChange);
  const menuId = useId();
  const containerRef = useRef<HTMLDivElement>(null);
  const internalTriggerRef = useRef<HTMLButtonElement>(null);
  const triggerRef = externalTriggerRef ?? internalTriggerRef;
  const itemRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const pendingFocusRef = useRef<"first" | "last" | null>(null);

  useEffect(() => {
    onOpenChangeRef.current = onOpenChange;
  }, [onOpenChange]);

  useEffect(() => {
    return () => {
      if (isOpenRef.current) {
        onOpenChangeRef.current?.(false);
      }
    };
  }, []);

  const setOpenState = useCallback((next: boolean) => {
    isOpenRef.current = next;
    setIsOpen(next);
    onOpenChangeRef.current?.(next);
  }, []);

  const closeMenu = useCallback(
    (restoreFocus: boolean) => {
      setOpenState(false);
      if (restoreFocus) {
        triggerRef.current?.focus();
      }
    },
    [setOpenState, triggerRef],
  );

  const getEnabledIndices = useCallback((): number[] => {
    const indices: number[] = [];
    items.forEach((item, index) => {
      if (!item.disabled) {
        indices.push(index);
      }
    });
    return indices;
  }, [items]);

  const focusEnabledIndex = useCallback(
    (target: "first" | "last") => {
      const enabled = getEnabledIndices();
      if (enabled.length === 0) {
        return;
      }
      const chosen = target === "first" ? enabled[0] : enabled[enabled.length - 1];
      if (chosen !== undefined) {
        itemRefs.current[chosen]?.focus();
      }
    },
    [getEnabledIndices],
  );

  useEffect(() => {
    if (!isOpen) {
      return;
    }

    if (pendingFocusRef.current !== null) {
      const target = pendingFocusRef.current;
      pendingFocusRef.current = null;
      focusEnabledIndex(target);
    }

    const handlePointerDown = (event: PointerEvent) => {
      const target = event.target as Node | null;
      if (containerRef.current && target && !containerRef.current.contains(target)) {
        closeMenu(false);
      }
    };

    document.addEventListener("pointerdown", handlePointerDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
    };
  }, [isOpen, closeMenu, focusEnabledIndex]);

  useEffect(() => {
    if (disabled && isOpen) {
      closeMenu(false);
    }
  }, [disabled, isOpen, closeMenu]);

  const handleTriggerClick = () => {
    if (disabled) {
      return;
    }
    if (isOpen) {
      closeMenu(false);
    } else {
      pendingFocusRef.current = null;
      setOpenState(true);
    }
  };

  const handleTriggerKeyDown = (event: ReactKeyboardEvent<HTMLButtonElement>) => {
    if (disabled) {
      return;
    }
    if (event.key === "ArrowDown" || event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      event.stopPropagation();
      pendingFocusRef.current = "first";
      if (isOpen) {
        pendingFocusRef.current = null;
        focusEnabledIndex("first");
      } else {
        setOpenState(true);
      }
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      event.stopPropagation();
      pendingFocusRef.current = "last";
      if (isOpen) {
        pendingFocusRef.current = null;
        focusEnabledIndex("last");
      } else {
        setOpenState(true);
      }
    } else if (event.key === "Escape" && isOpen) {
      event.preventDefault();
      event.stopPropagation();
      closeMenu(true);
    }
  };

  const handleMenuKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      closeMenu(true);
      return;
    }

    const enabled = getEnabledIndices();
    if (enabled.length === 0) {
      return;
    }

    const activeElement = document.activeElement;
    const currentIndex = itemRefs.current.findIndex((node) => node === activeElement);
    const enabledPos = enabled.indexOf(currentIndex);

    let nextIndex: number | undefined;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      event.stopPropagation();
      const pos = enabledPos === -1 ? 0 : (enabledPos + 1) % enabled.length;
      nextIndex = enabled[pos];
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      event.stopPropagation();
      const pos =
        enabledPos === -1 ? enabled.length - 1 : (enabledPos - 1 + enabled.length) % enabled.length;
      nextIndex = enabled[pos];
    } else if (event.key === "Home") {
      event.preventDefault();
      event.stopPropagation();
      nextIndex = enabled[0];
    } else if (event.key === "End") {
      event.preventDefault();
      event.stopPropagation();
      nextIndex = enabled[enabled.length - 1];
    } else if (event.key === "Tab") {
      closeMenu(false);
      return;
    }

    if (nextIndex !== undefined) {
      itemRefs.current[nextIndex]?.focus();
    }
  };

  return (
    <div ref={containerRef} className={cn("relative inline-flex shrink-0", className)}>
      <button
        ref={triggerRef}
        type="button"
        disabled={disabled}
        aria-label={triggerLabel}
        aria-haspopup="menu"
        aria-expanded={isOpen}
        aria-controls={isOpen ? menuId : undefined}
        onClick={handleTriggerClick}
        onKeyDown={handleTriggerKeyDown}
        className={cn(
          "inline-flex min-h-11 min-w-11 shrink-0 items-center justify-center rounded-md text-muted-foreground transition-colors duration-150 hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:pointer-events-none disabled:opacity-50",
          isOpen && "bg-muted text-foreground",
          triggerClassName,
        )}
      >
        <MoreVertical className="h-4 w-4 shrink-0" aria-hidden="true" />
      </button>

      {isOpen ? (
        <div
          id={menuId}
          role="menu"
          aria-orientation="vertical"
          onKeyDown={handleMenuKeyDown}
          className={cn(
            "shadow-card absolute top-full z-40 mt-1 flex w-max min-w-[11rem] max-w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-lg border border-border bg-card py-1 text-card-foreground",
            align === "end" ? "right-0" : "left-0",
            menuClassName,
          )}
        >
          {items.map((item, index) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                ref={(node) => {
                  itemRefs.current[index] = node;
                }}
                type="button"
                role="menuitem"
                disabled={item.disabled}
                onClick={() => {
                  if (item.disabled) {
                    return;
                  }
                  closeMenu(false);
                  item.onSelect();
                }}
                className={cn(
                  "flex min-h-11 w-full items-center gap-2.5 px-3 py-2 text-left text-sm font-medium whitespace-nowrap transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50",
                  item.destructive
                    ? "text-destructive-text hover:bg-destructive-surface focus-visible:bg-destructive-surface"
                    : "text-foreground hover:bg-muted focus-visible:bg-muted",
                )}
              >
                {Icon ? <Icon className="h-4 w-4 shrink-0" aria-hidden="true" /> : null}
                <span>{item.label}</span>
              </button>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
