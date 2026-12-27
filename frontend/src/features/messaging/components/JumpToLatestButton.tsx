import { ArrowDown } from "lucide-react";

export interface JumpToLatestButtonProps {
  readonly pendingNewCount: number;
  readonly onClick: () => void;
}

export function JumpToLatestButton({
  pendingNewCount,
  onClick,
}: JumpToLatestButtonProps) {
  const hasPending = pendingNewCount > 0;
  const badgeText = pendingNewCount >= 100 ? "99+" : String(pendingNewCount);
  const ariaLabel = hasPending
    ? `Jump to latest, ${pendingNewCount} new message${pendingNewCount === 1 ? "" : "s"}`
    : "Jump to latest";

  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={ariaLabel}
      data-testid="jump-to-latest-button"
      className="shadow-card inline-flex min-h-11 min-w-11 max-w-full cursor-pointer items-center justify-center gap-2 rounded-full bg-jump-latest-surface px-4 py-2 text-sm font-medium text-jump-latest-foreground hover:bg-jump-latest-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background motion-safe:transition-colors"
    >
      <ArrowDown aria-hidden="true" className="h-4 w-4 shrink-0" />
      <span className="truncate">Jump to latest</span>
      {hasPending && (
        <span
          aria-hidden="true"
          className="inline-flex h-5 min-w-5 shrink-0 items-center justify-center rounded-full bg-jump-latest-badge px-1.5 text-xs font-semibold tabular-nums text-jump-latest-badge-foreground"
        >
          {badgeText}
        </span>
      )}
    </button>
  );
}
