export interface DaySeparatorProps {
  label: string;
}

export function DaySeparator({ label }: DaySeparatorProps) {
  return (
    <div role="separator" aria-label={label} className="my-3 flex justify-center">
      <span className="inline-flex max-w-full items-center rounded-full bg-separator-surface px-3 py-1 text-xs font-medium tracking-wide text-separator-foreground">
        {label}
      </span>
    </div>
  );
}
