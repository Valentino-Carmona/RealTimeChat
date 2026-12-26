import type { ReactNode, Ref } from "react";
import type { ConversationSummary } from "@/features/shell/conversation-data";

export interface ConversationPanelProps {
  conversation: ConversationSummary;
  titleHeadingRef?: Ref<HTMLHeadingElement>;
  backButton?: ReactNode;
  feed?: ReactNode;
  composer?: ReactNode;
}

export function ConversationPanel({
  conversation,
  titleHeadingRef,
  backButton,
  feed,
  composer,
}: ConversationPanelProps) {
  return (
    <main
      aria-label="Active conversation"
      className="flex h-full min-w-0 flex-1 flex-col bg-background text-foreground"
    >
      <header className="flex shrink-0 items-center gap-2 border-b border-border bg-card px-2 py-2 md:px-4 md:py-3">
        {backButton}
        <div className="flex min-w-0 flex-1 flex-col">
          <h1
            ref={titleHeadingRef}
            tabIndex={-1}
            className="min-w-0 flex-1 truncate whitespace-pre rounded-sm text-lg font-semibold leading-tight tracking-tight text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card"
          >
            {conversation.title}
          </h1>
          {conversation.partnerUsername && (
            <span className="min-w-0 truncate text-xs leading-snug text-muted-foreground">
              @{conversation.partnerUsername}
            </span>
          )}
        </div>
      </header>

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
