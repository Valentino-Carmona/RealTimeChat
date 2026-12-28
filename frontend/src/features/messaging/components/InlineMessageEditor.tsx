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
const GENERIC_EDIT_ERROR_MESSAGE = "Your edit could not be saved. Please try again.";
const MAX_EDITOR_HEIGHT_PX = 180;

export interface InlineMessageEditorProps {
  readonly initialBody: string;
  readonly onSave: (body: string) => Promise<void>;
  readonly onCancel: () => void;
  readonly onMediaRejected?: () => void;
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

export function InlineMessageEditor({
  initialBody,
  onSave,
  onCancel,
  onMediaRejected,
}: InlineMessageEditorProps) {
  const [value, setValue] = useState(initialBody);
  const [isSaving, setIsSaving] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [truncatedWarning, setTruncatedWarning] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const isComposingRef = useRef(false);

  const codePointCount = countCodePoints(value);
  const counter = getCounterState(codePointCount);
  const canSave = !isSaving && !isMessageBlank(value);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) {
      return;
    }
    el.focus();
    const end = el.value.length;
    if (typeof el.setSelectionRange === "function") {
      el.setSelectionRange(end, end);
    }
  }, []);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) {
      return;
    }
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, MAX_EDITOR_HEIGHT_PX)}px`;
  }, [value]);

  async function submitEdit() {
    if (!canSave) {
      return;
    }
    if (value.trim() === initialBody.trim()) {
      onCancel();
      return;
    }
    setIsSaving(true);
    setErrorMessage(null);
    try {
      await onSave(value);
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.status === 429) {
          setErrorMessage(RATE_LIMITED_MESSAGE);
        } else {
          setErrorMessage(error.message);
        }
      } else {
        setErrorMessage(GENERIC_EDIT_ERROR_MESSAGE);
      }
    } finally {
      setIsSaving(false);
    }
  }

  function handleChange(event: ChangeEvent<HTMLTextAreaElement>) {
    const rawValue = event.target.value;
    setErrorMessage(null);

    if (isComposingRef.current) {
      setValue(rawValue);
      return;
    }
    if (countCodePoints(rawValue) > MAX_MESSAGE_LENGTH) {
      setValue(sliceCodePoints(rawValue, MAX_MESSAGE_LENGTH));
      setTruncatedWarning(true);
      return;
    }
    setTruncatedWarning(false);
    setValue(rawValue);
  }

  function handleCompositionStart() {
    isComposingRef.current = true;
  }

  function handleCompositionEnd(event: React.CompositionEvent<HTMLTextAreaElement>) {
    isComposingRef.current = false;
    const rawValue = event.currentTarget.value;
    if (countCodePoints(rawValue) > MAX_MESSAGE_LENGTH) {
      setValue(sliceCodePoints(rawValue, MAX_MESSAGE_LENGTH));
      setTruncatedWarning(true);
    } else {
      setValue(rawValue);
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
    const start = el.selectionStart ?? value.length;
    const end = el.selectionEnd ?? value.length;
    const before = value.slice(0, start);
    const after = value.slice(end);
    const { textToInsert, truncated } = capPastedText(before + after, pastedText);
    if (!truncated) {
      return;
    }
    event.preventDefault();
    const nextValue = before + textToInsert + after;
    setValue(nextValue);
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
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      onCancel();
      return;
    }
    if (event.key !== "Enter") {
      return;
    }
    if (event.shiftKey || event.nativeEvent.isComposing || isComposingRef.current) {
      return;
    }
    event.preventDefault();
    void submitEdit();
  }

  const limitWarning =
    counter.level === "limit" ? counter.message : truncatedWarning ? MAX_LENGTH_WARNING_MESSAGE : null;

  return (
    <div className="flex w-full min-w-0 flex-col gap-2">
      <textarea
        ref={textareaRef}
        rows={1}
        value={value}
        disabled={isSaving}
        aria-label="Edit message"
        onChange={handleChange}
        onCompositionStart={handleCompositionStart}
        onCompositionEnd={handleCompositionEnd}
        onPaste={handlePaste}
        onKeyDown={handleKeyDown}
        className="min-h-11 max-h-44 w-full min-w-0 resize-none overflow-y-auto rounded-md border border-input bg-background px-3 py-2 text-sm leading-relaxed text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1 focus-visible:ring-offset-card disabled:cursor-not-allowed disabled:opacity-60"
      />

      {(counter.visible || limitWarning) && (
        <div
          aria-live="polite"
          className="flex min-w-0 items-center justify-between gap-2 text-xs"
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

      {errorMessage && (
        <Alert variant="destructive" className="px-3 py-2">
          <AlertDescription className="text-xs leading-snug">{errorMessage}</AlertDescription>
        </Alert>
      )}

      <div className="flex flex-wrap items-center justify-end gap-2">
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={isSaving}
          onClick={onCancel}
          className="min-h-11 px-3 text-xs focus-visible:ring-offset-card"
        >
          Cancel
        </Button>
        <Button
          type="button"
          size="sm"
          disabled={!canSave}
          onClick={() => void submitEdit()}
          className="min-h-11 px-3 text-xs focus-visible:ring-offset-card"
        >
          {isSaving ? "Saving..." : "Save"}
        </Button>
      </div>
    </div>
  );
}
