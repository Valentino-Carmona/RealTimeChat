import { formatTypingLabel } from "@/features/messaging/date-format";
import type { ConversationKind } from "@/features/messaging/types";
import type { TypingUser } from "@/features/realtime/presence-typing-store";

export interface TypingIndicatorBubbleProps {
  readonly conversationType: ConversationKind;
  readonly typers: readonly TypingUser[];
}

export function TypingIndicatorBubble({ conversationType, typers }: TypingIndicatorBubbleProps) {
  const label = formatTypingLabel(typers);
  if (!label) {
    return null;
  }

  return (
    <div className="flex min-w-0 justify-start" data-testid="typing-indicator-bubble">
      <div
        role="status"
        aria-live="polite"
        className="inline-flex max-w-[min(85%,36rem)] min-w-0 items-center gap-2 rounded-2xl rounded-bl-sm border border-border/70 bg-bubble-other px-3 py-2 text-xs text-bubble-other-foreground shadow-xs"
      >
        {conversationType === "group" ? (
          <span className="min-w-0 truncate text-xs leading-snug text-bubble-other-meta">
            {label}
          </span>
        ) : (
          <span className="sr-only">{label}</span>
        )}
        <span aria-hidden="true" className="inline-flex shrink-0 items-center gap-1 py-0.5">
          <span className="typing-dot h-1.5 w-1.5 rounded-full bg-bubble-other-meta motion-reduce:animate-none" />
          <span className="typing-dot h-1.5 w-1.5 rounded-full bg-bubble-other-meta motion-reduce:animate-none" />
          <span className="typing-dot h-1.5 w-1.5 rounded-full bg-bubble-other-meta motion-reduce:animate-none" />
        </span>
      </div>
    </div>
  );
}
