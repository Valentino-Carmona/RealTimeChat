export function UnreadDivider() {
  return (
    <div
      role="separator"
      aria-label="Unread messages"
      data-testid="unread-divider"
      className="my-3 flex items-center gap-3"
    >
      <span
        aria-hidden="true"
        className="h-px flex-1 bg-unread-divider-border/50"
      />
      <span className="inline-flex max-w-full shrink-0 items-center rounded-full border border-unread-divider-border/40 bg-unread-divider-surface px-3 py-1 text-xs font-semibold tracking-wide text-unread-divider-foreground">
        Unread messages
      </span>
      <span
        aria-hidden="true"
        className="h-px flex-1 bg-unread-divider-border/50"
      />
    </div>
  );
}
