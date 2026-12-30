import { X } from "lucide-react";
import { type ClipboardEvent, type DragEvent, type ReactNode, type Ref, useEffect, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { formatLastSeenLabel } from "@/features/messaging/date-format";
import type { ConversationSummary } from "@/features/shell/conversation-data";

const MEDIA_REJECTED_MESSAGE = "Only text messages are supported.";

export interface ConversationPanelProps {
  conversation: ConversationSummary;
  titleHeadingRef?: Ref<HTMLHeadingElement>;
  identityTriggerRef?: Ref<HTMLButtonElement>;
  isProfilePopoverOpen?: boolean;
  onOpenProfile?: () => void;
  isGroupDetailsOpen?: boolean;
  onOpenGroupDetails?: () => void;
  profilePopover?: ReactNode;
  typingLabel?: string | null;
  backButton?: ReactNode;
  searchToggleButton?: ReactNode;
  searchBar?: ReactNode;
  actionsMenu?: ReactNode;
  errorNotice?: ReactNode;
  feed?: ReactNode;
  composer?: ReactNode;
  showMediaRejectedNotice?: boolean;
  onMediaRejected?: () => void;
  onDismissMediaRejected?: () => void;
}

function hasDisallowedTransferMedia(dataTransfer: DataTransfer | null): boolean {
  if (!dataTransfer) {
    return false;
  }
  if (dataTransfer.types && Array.from(dataTransfer.types).includes("Files")) {
    return true;
  }
  if (dataTransfer.files && dataTransfer.files.length > 0) {
    return true;
  }
  if (dataTransfer.items) {
    for (const item of Array.from(dataTransfer.items)) {
      if (item.kind === "file") {
        return true;
      }
    }
  }
  return false;
}

export function ConversationPanel({
  conversation,
  titleHeadingRef,
  identityTriggerRef,
  isProfilePopoverOpen = false,
  onOpenProfile,
  isGroupDetailsOpen = false,
  onOpenGroupDetails,
  profilePopover,
  typingLabel = null,
  backButton,
  searchToggleButton,
  searchBar,
  actionsMenu,
  errorNotice,
  feed,
  composer,
  showMediaRejectedNotice,
  onMediaRejected,
  onDismissMediaRejected,
}: ConversationPanelProps) {
  const [internalNoticeVisible, setInternalNoticeVisible] = useState(false);

  const isControlled = showMediaRejectedNotice !== undefined;
  const isNoticeVisible = isControlled ? showMediaRejectedNotice : internalNoticeVisible;

  useEffect(() => {
    setInternalNoticeVisible(false);
  }, [conversation.id]);

  function handleMediaRejected() {
    if (onMediaRejected) {
      onMediaRejected();
    } else {
      setInternalNoticeVisible(true);
    }
  }

  function handleDismissNotice() {
    if (onDismissMediaRejected) {
      onDismissMediaRejected();
    } else {
      setInternalNoticeVisible(false);
    }
  }

  function handleDragEnter(event: DragEvent<HTMLElement>) {
    if (hasDisallowedTransferMedia(event.dataTransfer)) {
      event.preventDefault();
    }
  }

  function handleDragOver(event: DragEvent<HTMLElement>) {
    if (hasDisallowedTransferMedia(event.dataTransfer)) {
      event.preventDefault();
    }
  }

  function handleDrop(event: DragEvent<HTMLElement>) {
    if (hasDisallowedTransferMedia(event.dataTransfer)) {
      event.preventDefault();
      handleMediaRejected();
    }
  }

  function handlePaste(event: ClipboardEvent<HTMLElement>) {
    if (event.defaultPrevented) {
      return;
    }
    if (hasDisallowedTransferMedia(event.clipboardData)) {
      event.preventDefault();
      handleMediaRejected();
    }
  }

  const isDepartedGroup =
    conversation.type === "group" &&
    (conversation.membershipStatus === "left" || conversation.membershipStatus === "removed");

  const dmPresenceLabel =
    conversation.type === "group" || !conversation.partnerPresence
      ? null
      : conversation.partnerPresence.isOnline
        ? "Online"
        : conversation.partnerPresence.lastSeenAt
          ? formatLastSeenLabel(conversation.partnerPresence.lastSeenAt)
          : null;
  const isDmPartnerOnline =
    conversation.type !== "group" && conversation.partnerPresence?.isOnline === true;

  return (
    <main
      aria-label="Active conversation"
      onDragEnter={handleDragEnter}
      onDragOver={handleDragOver}
      onDrop={handleDrop}
      onPaste={handlePaste}
      className="flex h-full min-w-0 flex-1 flex-col bg-background text-foreground"
    >
      <header className="relative flex shrink-0 items-center gap-2 border-b border-border bg-card px-2 py-2 md:px-4 md:py-3">
        {backButton}
        <div className="flex min-w-0 flex-1 flex-col">
          <h1
            ref={titleHeadingRef}
            tabIndex={-1}
            className="min-w-0 flex-1 truncate whitespace-pre rounded-sm text-lg font-semibold leading-tight tracking-tight text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card"
          >
            {isDepartedGroup ? (
              conversation.title
            ) : conversation.type === "group" && onOpenGroupDetails ? (
              <button
                ref={identityTriggerRef}
                type="button"
                aria-haspopup="dialog"
                aria-expanded={isGroupDetailsOpen}
                aria-label={`Open group details for ${conversation.title}`}
                onClick={onOpenGroupDetails}
                className="inline-flex min-h-11 max-w-full items-center truncate whitespace-pre rounded-sm text-left text-lg font-semibold leading-tight tracking-tight text-foreground transition-colors duration-150 hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card"
              >
                {conversation.title}
              </button>
            ) : onOpenProfile ? (
              <button
                ref={identityTriggerRef}
                type="button"
                aria-haspopup="dialog"
                aria-expanded={isProfilePopoverOpen}
                aria-label={`View profile for ${conversation.title}`}
                onClick={onOpenProfile}
                className="inline-flex min-h-11 max-w-full items-center truncate whitespace-pre rounded-sm text-left text-lg font-semibold leading-tight tracking-tight text-foreground transition-colors duration-150 hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card"
              >
                {conversation.title}
              </button>
            ) : (
              conversation.title
            )}
          </h1>
          {!isDepartedGroup &&
          conversation.type === "group" &&
          (typingLabel ||
            (conversation.activeMemberCount !== undefined &&
              conversation.activeMemberCount !== null)) ? (
            <span
              aria-live={typingLabel ? "polite" : undefined}
              className={
                typingLabel
                  ? "min-w-0 truncate text-xs font-medium leading-snug text-primary"
                  : "min-w-0 truncate text-xs leading-snug text-muted-foreground"
              }
            >
              {typingLabel ??
                `${conversation.activeMemberCount} member${conversation.activeMemberCount === 1 ? "" : "s"}`}
            </span>
          ) : conversation.type !== "group" ? (
            <>
              {(typingLabel || dmPresenceLabel) && (
                <span
                  aria-live="polite"
                  className={
                    typingLabel || isDmPartnerOnline
                      ? "min-w-0 truncate text-xs font-medium leading-snug text-primary"
                      : "min-w-0 truncate text-xs leading-snug text-muted-foreground"
                  }
                >
                  {typingLabel ?? dmPresenceLabel}
                </span>
              )}
              {conversation.partnerUsername && (
                <span className="min-w-0 truncate text-xs leading-snug text-muted-foreground">
                  @{conversation.partnerUsername}
                </span>
              )}
            </>
          ) : null}
        </div>
        {searchToggleButton}
        {actionsMenu}
        {profilePopover}
      </header>

      {searchBar}

      {errorNotice}

      {isNoticeVisible && (
        <div className="shrink-0 px-3 pt-2 md:px-4 md:pt-3">
          <Alert
            variant="info"
            role="status"
            aria-live="polite"
            className="flex min-w-0 items-center justify-between gap-2 py-1.5"
          >
            <span className="min-w-0 flex-1 break-words">{MEDIA_REJECTED_MESSAGE}</span>
            <Button
              variant="ghost"
              size="icon"
              type="button"
              aria-label="Dismiss notice"
              onClick={handleDismissNotice}
              className="min-h-11 min-w-11 shrink-0 text-info-text hover:bg-info-border/15 hover:text-info-text focus-visible:ring-offset-info-surface"
            >
              <X aria-hidden="true" className="h-4 w-4" />
            </Button>
          </Alert>
        </div>
      )}

      <div
        data-conversation-body={conversation.id}
        className="flex min-h-0 flex-1 flex-col overflow-hidden"
      >
        {feed}
      </div>

      {composer}
    </main>
  );
}
