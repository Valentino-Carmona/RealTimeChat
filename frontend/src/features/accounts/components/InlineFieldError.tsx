import { AlertCircle } from "lucide-react";
import { cn } from "@/lib/utils";

export interface InlineFieldErrorProps {
  id: string;
  errors?: readonly string[] | null;
  className?: string;
}

export function InlineFieldError({ id, errors, className }: InlineFieldErrorProps) {
  if (!errors || errors.length === 0) {
    return null;
  }

  return (
    <div
      id={id}
      role="alert"
      className={cn("mt-1.5 flex flex-col gap-1 text-sm text-destructive-text", className)}
    >
      {errors.map((message, index) => (
        <p key={`${id}-${index}`} className="flex items-start gap-1.5 leading-snug">
          <AlertCircle aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{message}</span>
        </p>
      ))}
    </div>
  );
}
