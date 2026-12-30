import { Button } from "@/components/ui/button";

export interface DepartedGroupComposerNoticeProps {
  isPending?: boolean;
  onRemoveFromSidebar: () => void;
}

export function DepartedGroupComposerNotice({
  isPending = false,
  onRemoveFromSidebar,
}: DepartedGroupComposerNoticeProps) {
  return (
    <div
      role="region"
      aria-label="Departed group notice"
      className="border-t border-border bg-card px-4 py-3 sm:px-6"
    >
      <div className="flex flex-col items-start justify-between gap-3 sm:flex-row sm:items-center">
        <p className="min-w-0 flex-1 whitespace-pre-wrap break-words text-sm text-muted-foreground">
          You are no longer a member of this group.
        </p>
        <Button
          type="button"
          variant="outline"
          disabled={isPending}
          onClick={onRemoveFromSidebar}
          className="min-h-11 w-full shrink-0 sm:w-auto"
        >
          {isPending ? "Removing..." : "Remove from sidebar"}
        </Button>
      </div>
    </div>
  );
}
