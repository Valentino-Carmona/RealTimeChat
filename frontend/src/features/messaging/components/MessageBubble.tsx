import { type KeyboardEvent, useEffect, useId, useRef, useState } from "react";
import { InlineMessageEditor } from "@/features/messaging/components/InlineMessageEditor";
import { MessageActionMenu } from "@/features/messaging/components/MessageActionMenu";
import { QuotedMessagePreview } from "@/features/messaging/components/QuotedMessagePreview";
import { formatBubbleTime, formatFullDateTime } from "@/features/messaging/date-format";
import { linkifyPlainText } from "@/features/messaging/linkify";
import type { UserMessageFeedItem } from "@/features/messaging/types";
import { cn } from "@/lib/utils";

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
  onMediaRejected,
  onActionMenuOpenChange,
}: MessageBubbleProps) {
  const [isHoveredOrFocused, setIsHoveredOrFocused] = useState(false);
  const [isPopoverOpen, setIsPopoverOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const actionTriggerRef = useRef<HTMLButtonElement | null>(null);
  const tooltipId = useId();
  const popoverId = useId();

  const shortTime = formatBubbleTime(item.createdAt);
  const fullDateTime = formatFullDateTime(item.createdAt);
  const showTooltip = isHoveredOrFocused && !isPopoverOpen;
  const isDeleted = Boolean(item.isDeleted);
  const showEditedLabel = Boolean(item.editedAt) && !isDeleted;

  const actionMenu =
    !isEditing && !isDeleted && (onReply || onStartEdit || onRequestDelete) ? (
      <MessageActionMenu
        isOwn={isOwn}
        isDeleted={isDeleted}
        canModifyMessages={canModifyMessages}
        canReply={canReply}
        createdAt={item.createdAt}
        triggerRef={actionTriggerRef}
        onReply={onReply ? () => onReply(item) : undefined}
        onEdit={onStartEdit ? () => onStartEdit(item.id) : undefined}
        onDelete={
          onRequestDelete
            ? () => onRequestDelete(item.id, actionTriggerRef.current)
            : undefined
        }
        onOpenChange={onActionMenuOpenChange}
      />
    ) : null;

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
      className={cn("flex min-w-0 items-start gap-1", isOwn ? "justify-end" : "justify-start")}
    >
      {isOwn && actionMenu}

      <div
        ref={containerRef}
        data-highlighted={isHighlighted ? "true" : undefined}
        data-search-active={isSearchActive ? "true" : undefined}
        className={cn(
          "relative flex min-w-0 flex-col gap-0.5 rounded-2xl px-3 py-2 text-sm leading-relaxed transition-shadow duration-300 motion-reduce:transition-none",
          isEditing ? "w-full max-w-[min(85%,36rem)]" : "max-w-[min(85%,36rem)]",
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
      </div>

      {!isOwn && actionMenu}
    </div>
  );
}
