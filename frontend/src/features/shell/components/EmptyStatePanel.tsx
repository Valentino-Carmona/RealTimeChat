import { MessageSquare } from "lucide-react";

export type EmptyStateVariant = "desktop-zero" | "mobile-zero" | "desktop-unselected";

interface EmptyStateCopy {
  readonly heading: string;
  readonly description: string;
  readonly showIcon: boolean;
}

const EMPTY_STATE_COPY: Record<EmptyStateVariant, EmptyStateCopy> = {
  "desktop-zero": {
    heading: "Start a conversation",
    description: "To start chatting, search for a person by name or @username in the sidebar.",
    showIcon: true,
  },
  "mobile-zero": {
    heading: "No conversations yet",
    description: "Search for a person above to start a direct message.",
    showIcon: false,
  },
  "desktop-unselected": {
    heading: "Select a conversation",
    description:
      "Select a conversation from the list, or search for a person by name or @username.",
    showIcon: true,
  },
};

export interface EmptyStatePanelProps {
  variant: EmptyStateVariant;
}

export function EmptyStatePanel({ variant }: EmptyStatePanelProps) {
  const { heading, description, showIcon } = EMPTY_STATE_COPY[variant];

  return (
    <div className="flex flex-1 flex-col items-center justify-center px-6 py-10 text-center">
      {showIcon && (
        <span
          aria-hidden="true"
          className="mb-4 inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-muted text-muted-foreground"
        >
          <MessageSquare aria-hidden="true" className="h-4 w-4" />
        </span>
      )}
      <h1 className="max-w-sm text-balance text-xl font-semibold tracking-tight text-foreground">
        {heading}
      </h1>
      <p className="mt-2 max-w-sm text-pretty text-sm leading-relaxed text-muted-foreground">
        {description}
      </p>
    </div>
  );
}
