import { Send } from "lucide-react";
import {
  type ChangeEvent,
  type ClipboardEvent,
  type KeyboardEvent,
  useEffect,
  useRef,
  useState,
} from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { QuotedReplyBanner } from "@/features/messaging/components/QuotedReplyBanner";
import { useDraftStore } from "@/features/messaging/draft-store";
import { useTypingEmitter } from "@/features/messaging/use-typing-emitter";
import {
  capPastedText,
  countCodePoints,
  getCounterState,
  isMessageBlank,
  MAX_LENGTH_WARNING_MESSAGE,
  MAX_MESSAGE_LENGTH,
  sliceCodePoints,
} from "@/features/messaging/validation";
import { ApiError } from "@/lib/api-client";
import { cn } from "@/lib/utils";

const RATE_LIMITED_MESSAGE = "Too many attempts. Please wait a moment and try again.";
const GENERIC_SEND_ERROR_MESSAGE = "Your message could not be sent. Please try again.";
const MAX_COMPOSER_HEIGHT_PX = 160;

export interface MessageComposerProps {
  conversationId: string;
  currentUserId?: string;
  onSend: (body: string, quotedMessageId?: string | null) => Promise<void>;
  onMediaRejected?: () => void;
  disabled?: boolean;
  className?: string;
}

function hasDisallowedClipboardMedia(clipboardData: DataTransfer | null): boolean {
  if (!clipboardData) {
    return false;
  }
  if (clipboardData.files && clipboardData.files.length > 0) {
    return true;
  }
  if (clipboardData.items) {
    for (const item of Array.from(clipboardData.items)) {
      if (item.kind === "file") {
        return true;
      }
    }
  }
  return false;
}

export function MessageComposer({
  conversationId,
  currentUserId = "",
  onSend,
  onMediaRejected,
  disabled = false,
  className,
}: MessageComposerProps) {
  const draft = useDraftStore((state) => state.drafts[conversationId] ?? "");
  const replyTarget = useDraftStore((state) => state.replyTargets[conversationId] ?? null);
  const setDraft = useDraftStore((state) => state.setDraft);
  const clearDraft = useDraftStore((state) => state.clearDraft);
  const clearReplyTarget = useDraftStore((state) => state.clearReplyTarget);
  const { notifyTyping, stopTyping } = useTypingEmitter({ conversationId, disabled });

  const [isSending, setIsSending] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [truncatedWarning, setTruncatedWarning] = useState(false);

  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const isComposingRef = useRef(false);

  const codePointCount = countCodePoints(draft);
  const counter = getCounterState(codePointCount);
  const canSend = !disabled && !isSending && !isMessageBlank(draft);

  // Reset transient feedback when switching conversations.
  useEffect(() => {
    setErrorMessage(null);
    setTruncatedWarning(false);
  }, [conversationId]);

  // Auto-grow plain textarea up to a calm bounded height.
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) {
      return;
    }
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, MAX_COMPOSER_HEIGHT_PX)}px`;
  }, [draft]);

  async function submitMessage() {
    if (!canSend) {
      return;
    }
    const payload = draft;
    setIsSending(true);
    setErrorMessage(null);

    try {
      await onSend(payload, replyTarget?.messageId ?? null);
      stopTyping();
      clearDraft(conversationId);
      setTruncatedWarning(false);
    } catch (error) {
      if (error instanceof ApiError && error.status === 429) {
        setErrorMessage(RATE_LIMITED_MESSAGE);
      } else if (error instanceof ApiError && error.code === "invalid_quoted_message") {
        clearReplyTarget(conversationId);
        setErrorMessage(error.message);
      } else {
        setErrorMessage(GENERIC_SEND_ERROR_MESSAGE);
      }
    } finally {
      setIsSending(false);
    }
  }

  function handleChange(event: ChangeEvent<HTMLTextAreaElement>) {
    const rawValue = event.target.value;
    setErrorMessage(null);

    // Respect active IME composition; enforce cap once finalized.
    if (isComposingRef.current) {
      setDraft(conversationId, rawValue);
      notifyTyping(rawValue);
      return;
    }

    if (countCodePoints(rawValue) > MAX_MESSAGE_LENGTH) {
      const capped = sliceCodePoints(rawValue, MAX_MESSAGE_LENGTH);
      setDraft(conversationId, capped);
      notifyTyping(capped);
      setTruncatedWarning(true);
      return;
    }

    setTruncatedWarning(false);
    setDraft(conversationId, rawValue);
    notifyTyping(rawValue);
  }

  function handleCompositionStart() {
    isComposingRef.current = true;
  }

  function handleCompositionEnd(event: React.CompositionEvent<HTMLTextAreaElement>) {
    isComposingRef.current = false;
    const rawValue = event.currentTarget.value;
    if (countCodePoints(rawValue) > MAX_MESSAGE_LENGTH) {
      const capped = sliceCodePoints(rawValue, MAX_MESSAGE_LENGTH);
      setDraft(conversationId, capped);
      notifyTyping(capped);
      setTruncatedWarning(true);
    } else {
      setDraft(conversationId, rawValue);
      notifyTyping(rawValue);
    }
  }

  function handlePaste(event: ClipboardEvent<HTMLTextAreaElement>) {
    if (hasDisallowedClipboardMedia(event.clipboardData)) {
      event.preventDefault();
      onMediaRejected?.();
      return;
    }

    const pastedText = event.clipboardData.getData("text/plain");
    if (!pastedText) {
      return;
    }

    const el = event.currentTarget;
    const start = el.selectionStart ?? draft.length;
    const end = el.selectionEnd ?? draft.length;
    const before = draft.slice(0, start);
    const after = draft.slice(end);
    const { textToInsert, truncated } = capPastedText(before + after, pastedText);

    if (!truncated) {
      return;
    }

    event.preventDefault();
    const nextValue = before + textToInsert + after;
    setDraft(conversationId, nextValue);
    notifyTyping(nextValue);
    setTruncatedWarning(true);
    setErrorMessage(null);

    const nextCaret = before.length + textToInsert.length;
    window.requestAnimationFrame(() => {
      if (textareaRef.current) {
        textareaRef.current.setSelectionRange(nextCaret, nextCaret);
      }
    });
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter") {
      return;
    }
    if (event.shiftKey || event.nativeEvent.isComposing || isComposingRef.current) {
      return;
    }
    event.preventDefault();
    void submitMessage();
  }

  const limitWarning =
    counter.level === "limit" ? counter.message : truncatedWarning ? MAX_LENGTH_WARNING_MESSAGE : null;

  return (
    <div
      className={cn(
        "flex min-w-0 flex-col gap-2 border-t border-border bg-card px-3 py-2.5 sm:px-4 sm:py-3",
        className,
      )}
    >
      {errorMessage && (
        <Alert variant="destructive" className="px-3 py-2">
          <AlertDescription className="text-sm">{errorMessage}</AlertDescription>
        </Alert>
      )}

      {replyTarget && (
        <QuotedReplyBanner
          target={replyTarget}
          currentUserId={currentUserId}
          onCancel={() => clearReplyTarget(conversationId)}
        />
      )}

      {(counter.visible || limitWarning) && (
        <div
          aria-live="polite"
          className="flex min-w-0 items-center justify-between gap-2 px-1 text-xs"
        >
          <span
            className={cn(
              "min-w-0 truncate",
              limitWarning ? "font-medium text-destructive-text" : "text-muted-foreground",
            )}
          >
            {limitWarning ?? ""}
          </span>
          {counter.visible && (
            <span
              className={cn(
                "shrink-0 tabular-nums",
                counter.level === "limit"
                  ? "font-semibold text-destructive-text"
                  : counter.level === "warning"
                    ? "font-medium text-foreground"
                    : "text-muted-foreground",
              )}
            >
              {counter.label}
            </span>
          )}
        </div>
      )}

      <div className="flex min-w-0 items-end gap-2">
        <textarea
          ref={textareaRef}
          rows={1}
          value={draft}
          disabled={disabled || isSending}
          aria-label="Message"
          placeholder="Type a message..."
          onChange={handleChange}
          onCompositionStart={handleCompositionStart}
          onCompositionEnd={handleCompositionEnd}
          onPaste={handlePaste}
          onKeyDown={handleKeyDown}
          className="min-h-11 max-h-40 w-full min-w-0 flex-1 resize-none overflow-y-auto rounded-md border border-input bg-background px-3 py-2.5 text-sm leading-relaxed text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card disabled:cursor-not-allowed disabled:opacity-60"
        />

        <Button
          type="button"
          onClick={() => void submitMessage()}
          disabled={!canSend}
          className="min-h-11 min-w-11 shrink-0 gap-1.5 px-3.5 focus-visible:ring-offset-card"
        >
          <Send aria-hidden="true" className="h-4 w-4" />
          <span>Send</span>
        </Button>
      </div>
    </div>
  );
}
