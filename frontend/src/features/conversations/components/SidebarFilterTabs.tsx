import type { SidebarFilter } from "@/features/conversations/types";
import { cn } from "@/lib/utils";

export interface SidebarFilterTabsProps {
  value: SidebarFilter;
  onChange: (filter: SidebarFilter) => void;
}

const FILTER_OPTIONS: readonly { readonly value: SidebarFilter; readonly label: string }[] = [
  { value: "all", label: "All" },
  { value: "dm", label: "Direct messages" },
  { value: "groups", label: "Groups" },
  { value: "unread", label: "Unread" },
];

export function SidebarFilterTabs({ value, onChange }: SidebarFilterTabsProps) {
  return (
    <div
      role="group"
      aria-label="Filter conversations"
      className="flex min-w-0 flex-wrap items-center gap-1.5"
    >
      {FILTER_OPTIONS.map((option) => {
        const isActive = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            aria-pressed={isActive}
            onClick={() => onChange(option.value)}
            className={cn(
              "inline-flex min-h-11 shrink-0 items-center justify-center rounded-md border px-2.5 text-xs leading-snug whitespace-nowrap transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card",
              isActive
                ? "border-primary bg-primary font-medium text-primary-foreground"
                : "border-border bg-card font-normal text-muted-foreground hover:bg-muted hover:text-foreground",
            )}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
