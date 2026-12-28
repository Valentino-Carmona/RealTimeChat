import { Reply, X } from "lucide-react";
import type { ReplyTargetSnapshot } from "@/features/messaging/draft-store";

export interface QuotedReplyBannerProps {
  readonly target: ReplyTargetSnapshot;
  readonly currentUserId: string;
  readonly onCancel: () => void;
}

export function QuotedReplyBanner({ target, currentUserId, onCancel }: QuotedReplyBannerProps) {
  const authorLabel = target.senderId === currentUserId ? "You" : target.senderDisplayName;

  return (
    <div
      data-testid="quoted-reply-banner"
      className="flex min-w-0 items-center gap-2 rounded-lg border border-border bg-muted/70 px-2.5 py-1.5"
    >
      <Reply aria-hidden="true" className="h-4 w-4 shrink-0 text-primary" />
      <div className="flex min-w-0 flex-1 flex-col">
        <span className="truncate whitespace-pre text-xs font-semibold text-primary">{authorLabel}</span>
        <span className="truncate text-xs text-muted-foreground">{target.bodySnippet}</span>
      </div>
      <button
        type="button"
        aria-label="Cancel reply"
        onClick={onCancel}
        className="inline-flex min-h-11 min-w-11 shrink-0 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-background/70 hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1 focus-visible:ring-offset-card"
      >
        <X aria-hidden="true" className="h-4 w-4" />
      </button>
    </div>
  );
}
