import { Reply } from "lucide-react";
import type { QuotedMessageFeedItem } from "@/features/messaging/types";
import { cn } from "@/lib/utils";

export interface QuotedMessagePreviewProps {
  readonly quoted: QuotedMessageFeedItem;
  readonly currentUserId: string;
  readonly isOwnBubble?: boolean;
  readonly onJump?: (quotedMessageId: string) => void;
}

export function QuotedMessagePreview({
  quoted,
  currentUserId,
  isOwnBubble = false,
  onJump,
}: QuotedMessagePreviewProps) {
  const authorLabel = quoted.senderId === currentUserId ? "You" : quoted.senderDisplayName;

  const containerClass = cn(
    "mb-1 flex w-full min-w-0 items-start gap-1.5 rounded-lg border px-2.5 py-1.5 text-left text-xs",
    isOwnBubble
      ? "border-border/50 bg-background/40 text-bubble-own-foreground"
      : "border-border/70 bg-muted/70 text-bubble-other-foreground",
  );

  const metaClass = isOwnBubble ? "text-bubble-own-meta" : "text-bubble-other-meta";

  if (!quoted.isVisibleToViewer) {
    return (
      <div data-testid={`quoted-preview-${quoted.id}`} className={containerClass}>
        <Reply aria-hidden="true" className={cn("mt-0.5 h-3.5 w-3.5 shrink-0", metaClass)} />
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className={cn("truncate italic", metaClass)}>Original message unavailable</span>
        </div>
      </div>
    );
  }

  if (quoted.isDeleted) {
    return (
      <div data-testid={`quoted-preview-${quoted.id}`} className={containerClass}>
        <Reply aria-hidden="true" className={cn("mt-0.5 h-3.5 w-3.5 shrink-0", metaClass)} />
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className="truncate whitespace-pre font-semibold text-primary">{authorLabel}</span>
          <span className={cn("truncate italic", metaClass)}>This message was deleted</span>
        </div>
      </div>
    );
  }

  const snippet = quoted.bodySnippet ?? "";

  if (!onJump) {
    return (
      <div data-testid={`quoted-preview-${quoted.id}`} className={containerClass}>
        <Reply aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" />
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className="truncate whitespace-pre font-semibold text-primary">{authorLabel}</span>
          <span className={cn("line-clamp-2 break-words", metaClass)}>{snippet}</span>
        </div>
      </div>
    );
  }

  return (
    <button
      type="button"
      data-testid={`quoted-preview-${quoted.id}`}
      aria-label={`Jump to quoted message from ${authorLabel}`}
      onClick={() => onJump(quoted.id)}
      className={cn(
        containerClass,
        "min-h-11 cursor-pointer transition-colors hover:bg-background/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1",
        isOwnBubble ? "focus-visible:ring-offset-bubble-own" : "focus-visible:ring-offset-bubble-other",
      )}
    >
      <Reply aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" />
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="truncate whitespace-pre font-semibold text-primary">{authorLabel}</span>
        <span className={cn("line-clamp-2 break-words", metaClass)}>{snippet}</span>
      </span>
    </button>
  );
}
