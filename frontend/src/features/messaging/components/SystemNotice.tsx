export interface SystemNoticeProps {
  id: string;
  text: string;
}

export function SystemNotice({ id, text }: SystemNoticeProps) {
  return (
    <div className="my-1.5 flex justify-center px-2">
      <div
        data-testid={`system-notice-${id}`}
        className="max-w-[min(90%,34rem)] rounded-md bg-notice-surface px-3 py-1.5 text-center text-xs leading-relaxed text-notice-foreground [overflow-wrap:anywhere]"
      >
        {text}
      </div>
    </div>
  );
}
