import {
  type KeyboardEvent,
  type MouseEvent as ReactMouseEvent,
  type TouchEvent as ReactTouchEvent,
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";
import { InlineMessageEditor } from "@/features/messaging/components/InlineMessageEditor";
import {
  MessageActionMenu,
  type MessageActionMenuHandle,
} from "@/features/messaging/components/MessageActionMenu";
import { MessageReceiptIndicator } from "@/features/messaging/components/MessageReceiptIndicator";
import { QuotedMessagePreview } from "@/features/messaging/components/QuotedMessagePreview";
import { formatBubbleTime, formatFullDateTime } from "@/features/messaging/date-format";
import { linkifyPlainText } from "@/features/messaging/linkify";
import type { UserMessageFeedItem } from "@/features/messaging/types";
import { useFineHoverPointer } from "@/features/messaging/use-fine-hover-pointer";
import { cn } from "@/lib/utils";

const LONG_PRESS_DELAY_MS = 500;
const LONG_PRESS_MOVE_THRESHOLD_PX = 10;
const INTERACTIVE_TOUCH_SELECTOR = "a, button, textarea, input, [role='menu'], [role='menuitem']";

export interface MessageBubbleProps {
  item: UserMessageFeedItem;
  isOwn: boolean;
  showSenderName: boolean;
  currentUserId?: string;
  canModifyMessages?: boolean;
  canReply?: boolean;
  isEditing?: boolean;
  isHighlighted?: boolean;
  searchHighlightQuery?: string;
  isSearchActive?: boolean;
  onReply?: (item: UserMessageFeedItem) => void;
  onJumpToMessage?: (messageId: string) => void;
  onStartEdit?: (messageId: string) => void;
  onSaveEdit?: (messageId: string, body: string) => Promise<void>;
  onCancelEdit?: () => void;
  onRequestDelete?: (messageId: string, triggerEl: HTMLElement | null) => void;
  onOpenMessageDetails?: (item: UserMessageFeedItem, triggerEl: HTMLElement | null) => void;
  onMediaRejected?: () => void;
  onActionMenuOpenChange?: (open: boolean) => void;
}

export function MessageBubble({
  item,
  isOwn,
  showSenderName,
  currentUserId = "",
  canModifyMessages = true,
  canReply = true,
  isEditing = false,
  isHighlighted = false,
  searchHighlightQuery,
  isSearchActive = false,
  onReply,
  onJumpToMessage,
  onStartEdit,
  onSaveEdit,
  onCancelEdit,
  onRequestDelete,
  onOpenMessageDetails,
  onMediaRejected,
  onActionMenuOpenChange,
}: MessageBubbleProps) {
  const [isHoveredOrFocused, setIsHoveredOrFocused] = useState(false);
  const [isPopoverOpen, setIsPopoverOpen] = useState(false);
  const [isLongPressFeedback, setIsLongPressFeedback] = useState(false);
  const supportsFineHover = useFineHoverPointer();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const actionTriggerRef = useRef<HTMLButtonElement | null>(null);
  const actionMenuHandleRef = useRef<MessageActionMenuHandle | null>(null);
  const longPressTimerRef = useRef<number | null>(null);
  const feedbackTimerRef = useRef<number | null>(null);
  const suppressResetTimerRef = useRef<number | null>(null);
  const touchOriginRef = useRef<{ x: number; y: number } | null>(null);
  const suppressContextMenuRef = useRef(false);
  const suppressClickRef = useRef(false);
  const tooltipId = useId();
  const popoverId = useId();

  const shortTime = formatBubbleTime(item.createdAt);
  const fullDateTime = formatFullDateTime(item.createdAt);
  const showTooltip = isHoveredOrFocused && !isPopoverOpen;
  const isDeleted = Boolean(item.isDeleted);
  const showEditedLabel = Boolean(item.editedAt) && !isDeleted;
  const hasActionCallbacks = Boolean(
    onReply || onStartEdit || onRequestDelete || onOpenMessageDetails,
  );
  const canRenderActionMenu = !isEditing && !isDeleted && hasActionCallbacks;

  const cancelLongPress = useCallback(() => {
    if (longPressTimerRef.current !== null) {
      window.clearTimeout(longPressTimerRef.current);
      longPressTimerRef.current = null;
    }
    touchOriginRef.current = null;
  }, []);

  useEffect(() => {
    if (isEditing || isDeleted) {
      cancelLongPress();
    }
  }, [cancelLongPress, isDeleted, isEditing]);

  useEffect(() => {
    return () => {
      cancelLongPress();
      if (feedbackTimerRef.current !== null) {
        window.clearTimeout(feedbackTimerRef.current);
      }
      if (suppressResetTimerRef.current !== null) {
        window.clearTimeout(suppressResetTimerRef.current);
      }
    };
  }, [cancelLongPress]);

  const actionMenu = canRenderActionMenu ? (
    <MessageActionMenu
      isOwn={isOwn}
      isDeleted={isDeleted}
      canModifyMessages={canModifyMessages}
      canReply={canReply}
      createdAt={item.createdAt}
      showTrigger={supportsFineHover}
      revealOnGroupHover={supportsFineHover}
      triggerRef={actionTriggerRef}
      handleRef={actionMenuHandleRef}
      onReply={onReply ? () => onReply(item) : undefined}
      onDetails={
        isOwn && onOpenMessageDetails
          ? () => onOpenMessageDetails(item, actionTriggerRef.current)
          : undefined
      }
      onEdit={onStartEdit ? () => onStartEdit(item.id) : undefined}
      onDelete={
        onRequestDelete
          ? () => onRequestDelete(item.id, actionTriggerRef.current)
          : undefined
      }
      onOpenChange={onActionMenuOpenChange}
    />
  ) : null;

  function handleBubbleTouchStart(event: ReactTouchEvent<HTMLDivElement>) {
    if (!canRenderActionMenu || event.touches.length !== 1) {
      cancelLongPress();
      return;
    }
    const target = event.target as HTMLElement | null;
    if (target?.closest(INTERACTIVE_TOUCH_SELECTOR)) {
      cancelLongPress();
      return;
    }
    const touch = event.touches[0];
    if (!touch) {
      return;
    }
    cancelLongPress();
    touchOriginRef.current = { x: touch.clientX, y: touch.clientY };
    longPressTimerRef.current = window.setTimeout(() => {
      longPressTimerRef.current = null;
      touchOriginRef.current = null;
      const opened = actionMenuHandleRef.current?.open() ?? false;
      if (!opened) {
        return;
      }
      suppressContextMenuRef.current = true;
      suppressClickRef.current = true;
      if (suppressResetTimerRef.current !== null) {
        window.clearTimeout(suppressResetTimerRef.current);
      }
      suppressResetTimerRef.current = window.setTimeout(() => {
        suppressContextMenuRef.current = false;
        suppressClickRef.current = false;
        suppressResetTimerRef.current = null;
      }, 600);

      setIsLongPressFeedback(true);
      if (feedbackTimerRef.current !== null) {
        window.clearTimeout(feedbackTimerRef.current);
      }
      feedbackTimerRef.current = window.setTimeout(() => {
        setIsLongPressFeedback(false);
        feedbackTimerRef.current = null;
      }, 250);

      if (typeof navigator !== "undefined" && typeof navigator.vibrate === "function") {
        navigator.vibrate(10);
      }
    }, LONG_PRESS_DELAY_MS);
  }

  function handleBubbleTouchMove(event: ReactTouchEvent<HTMLDivElement>) {
    if (longPressTimerRef.current === null || !touchOriginRef.current) {
      return;
    }
    const touch = event.touches[0];
    if (!touch) {
      cancelLongPress();
      return;
    }
    const delta = Math.hypot(
      touch.clientX - touchOriginRef.current.x,
      touch.clientY - touchOriginRef.current.y,
    );
    if (delta > LONG_PRESS_MOVE_THRESHOLD_PX) {
      cancelLongPress();
    }
  }

  function handleBubbleContextMenu(event: ReactMouseEvent<HTMLDivElement>) {
    if (suppressContextMenuRef.current || (!supportsFineHover && longPressTimerRef.current !== null)) {
      event.preventDefault();
    }
  }

  function handleBubbleClickCapture(event: ReactMouseEvent<HTMLDivElement>) {
    if (!suppressClickRef.current) {
      return;
    }
    suppressClickRef.current = false;
    const target = event.target as HTMLElement | null;
    if (target?.closest("[role='menu'], [role='menuitem']")) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
  }

  useEffect(() => {
    if (!isPopoverOpen) {
      return;
    }

    const handlePointerDown = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setIsPopoverOpen(false);
      }
    };

    const handleEscape = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopImmediatePropagation();
        setIsPopoverOpen(false);
      }
    };

    document.addEventListener("mousedown", handlePointerDown);
    window.addEventListener("keydown", handleEscape, true);

    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      window.removeEventListener("keydown", handleEscape, true);
    };
  }, [isPopoverOpen]);

  function handleTimeKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key === "Escape" && (isPopoverOpen || isHoveredOrFocused)) {
      event.preventDefault();
      event.stopPropagation();
      setIsPopoverOpen(false);
      setIsHoveredOrFocused(false);
    }
  }

  return (
    <div
      data-testid={`message-bubble-${item.id}`}
      data-alignment={isOwn ? "right" : "left"}
      className={cn(
        "group/message flex min-w-0 items-start gap-1",
        isOwn ? "justify-end" : "justify-start",
      )}
    >
      {isOwn && supportsFineHover && actionMenu}

      <div
        ref={containerRef}
        data-highlighted={isHighlighted ? "true" : undefined}
        data-search-active={isSearchActive ? "true" : undefined}
        data-long-press-active={isLongPressFeedback ? "true" : undefined}
        onTouchStart={handleBubbleTouchStart}
        onTouchMove={handleBubbleTouchMove}
        onTouchEnd={cancelLongPress}
        onTouchCancel={cancelLongPress}
        onContextMenu={handleBubbleContextMenu}
        onClickCapture={handleBubbleClickCapture}
        className={cn(
          "relative flex min-w-0 flex-col gap-0.5 rounded-2xl px-3 py-2 text-sm leading-relaxed transition-[box-shadow,transform] duration-200 motion-reduce:transition-none",
          isEditing ? "w-full max-w-[min(85%,36rem)]" : "max-w-[min(85%,36rem)]",
          !supportsFineHover && !isEditing && "select-none [-webkit-touch-callout:none]",
          isLongPressFeedback && "scale-[0.98]",
          isOwn
            ? "rounded-br-sm bg-bubble-own text-bubble-own-foreground"
            : "rounded-bl-sm border border-border/70 bg-bubble-other text-bubble-other-foreground",
          (isHighlighted || isSearchActive) &&
            "ring-2 ring-[var(--jump-highlight)] ring-offset-2 ring-offset-background",
        )}
      >
        {showSenderName && !isOwn && (
          <span className="min-w-0 truncate whitespace-pre text-xs font-semibold text-primary">
            {item.senderDisplayName}
          </span>
        )}

        {!isDeleted && item.quotedMessage && (
          <QuotedMessagePreview
            quoted={item.quotedMessage}
            currentUserId={currentUserId}
            isOwnBubble={isOwn}
            onJump={onJumpToMessage}
          />
        )}

        {isDeleted ? (
          <p
            className={cn(
              "m-0 min-w-0 break-words italic",
              isOwn ? "text-bubble-own-meta" : "text-bubble-other-meta",
            )}
          >
            This message was deleted
          </p>
        ) : isEditing && onSaveEdit && onCancelEdit ? (
          <InlineMessageEditor
            initialBody={item.body}
            onSave={(body) => onSaveEdit(item.id, body)}
            onCancel={onCancelEdit}
            onMediaRejected={onMediaRejected}
          />
        ) : (
          <p className="m-0 min-w-0 whitespace-pre-wrap break-words [overflow-wrap:anywhere]">
            {linkifyPlainText(item.body, searchHighlightQuery)}
          </p>
        )}

        <div className="relative mt-0.5 flex items-center justify-end gap-1.5">
          {showEditedLabel && (
            <span
              className={cn(
                "text-[11px] font-normal leading-none",
                isOwn ? "text-bubble-own-meta" : "text-bubble-other-meta",
              )}
            >
              Edited
            </span>
          )}

          <button
            type="button"
            aria-label={`Message details, sent ${fullDateTime}`}
            aria-expanded={isPopoverOpen}
            aria-controls={isPopoverOpen ? popoverId : undefined}
            aria-describedby={showTooltip ? tooltipId : undefined}
            onMouseEnter={() => setIsHoveredOrFocused(true)}
            onMouseLeave={() => setIsHoveredOrFocused(false)}
            onFocus={() => setIsHoveredOrFocused(true)}
            onBlur={() => setIsHoveredOrFocused(false)}
            onClick={() => setIsPopoverOpen((prev) => !prev)}
            onKeyDown={handleTimeKeyDown}
            className={cn(
              "inline-flex items-center rounded-sm px-1 py-0.5 text-[11px] font-medium leading-none tabular-nums transition-opacity hover:opacity-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1",
              isOwn
                ? "text-bubble-own-meta focus-visible:ring-offset-bubble-own"
                : "text-bubble-other-meta focus-visible:ring-offset-bubble-other",
            )}
          >
            <time dateTime={item.createdAt}>{shortTime}</time>
          </button>

          {isOwn && !isDeleted && item.receiptStatus != null && (
            <MessageReceiptIndicator status={item.receiptStatus} />
          )}

          {showTooltip && (
            <span
              id={tooltipId}
              role="tooltip"
              className={cn(
                "pointer-events-none absolute bottom-full z-20 mb-1.5 whitespace-nowrap rounded-md border border-border bg-card px-2 py-1 text-[11px] font-medium text-foreground shadow-card",
                isOwn ? "right-0" : "left-0",
              )}
            >
              {fullDateTime}
            </span>
          )}

          {isPopoverOpen && (
            <div
              id={popoverId}
              className={cn(
                "absolute bottom-full z-30 mb-1.5 whitespace-nowrap rounded-md border border-border bg-card px-2.5 py-1.5 text-xs font-medium text-foreground shadow-card",
                isOwn ? "right-0" : "left-0",
              )}
            >
              {fullDateTime}
            </div>
          )}
        </div>
        {!supportsFineHover && actionMenu}
      </div>

      {!isOwn && supportsFineHover && actionMenu}
    </div>
  );
}
