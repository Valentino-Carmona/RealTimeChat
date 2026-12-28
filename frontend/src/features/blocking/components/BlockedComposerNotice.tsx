import { Button } from "@/components/ui/button";

export interface BlockedComposerNoticeProps {
  displayName: string;
  isPending?: boolean;
  onUnblock: () => void;
}

export function BlockedComposerNotice({
  displayName,
  isPending = false,
  onUnblock,
}: BlockedComposerNoticeProps) {
  return (
    <div
      role="region"
      aria-label="Blocked contact notice"
      className="border-t border-border bg-card px-4 py-3 sm:px-6"
    >
      <div className="flex flex-col items-start justify-between gap-3 sm:flex-row sm:items-center">
        <p className="min-w-0 flex-1 whitespace-pre-wrap break-words text-sm text-muted-foreground">
          You blocked <span className="font-medium text-foreground">{displayName}</span>. Unblock to
          send messages.
        </p>
        <Button
          type="button"
          variant="outline"
          disabled={isPending}
          onClick={onUnblock}
          className="min-h-11 w-full shrink-0 sm:w-auto"
        >
          {isPending ? "Unblocking..." : "Unblock"}
        </Button>
      </div>
    </div>
  );
}
