import { Check, CheckCheck } from "lucide-react";
import type { ReceiptStatus } from "@/features/messaging/types";
import { cn } from "@/lib/utils";

const RECEIPT_LABELS: Readonly<Record<ReceiptStatus, string>> = {
  sent: "Sent",
  delivered: "Delivered",
  read: "Read",
};

export interface MessageReceiptIndicatorProps {
  status: ReceiptStatus;
  className?: string;
}

export function MessageReceiptIndicator({ status, className }: MessageReceiptIndicatorProps) {
  const label = RECEIPT_LABELS[status];
  const isRead = status === "read";
  const Icon = status === "sent" ? Check : CheckCheck;

  return (
    <span
      role="img"
      aria-label={label}
      title={label}
      data-receipt-status={status}
      className={cn(
        "inline-flex h-3.5 w-3.5 shrink-0 items-center justify-center leading-none",
        isRead ? "text-receipt-read" : "text-bubble-own-meta",
        className,
      )}
    >
      <Icon
        className="h-3.5 w-3.5"
        strokeWidth={isRead ? 2.25 : 1.75}
        aria-hidden="true"
      />
    </span>
  );
}
