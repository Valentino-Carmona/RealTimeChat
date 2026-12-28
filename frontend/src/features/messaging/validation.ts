export const MAX_MESSAGE_LENGTH = 2000;
export const MESSAGE_EDIT_DELETE_WINDOW_MS = 15 * 60 * 1000;
export const COUNTER_SHOW_THRESHOLD = 1800;
export const COUNTER_WARN_THRESHOLD = 1950;
export const MAX_LENGTH_WARNING_MESSAGE = "Maximum 2,000 characters reached.";

export function isWithinEditDeleteWindow(createdAtIso: string, nowMs: number = Date.now()): boolean {
  const createdMs = Date.parse(createdAtIso);
  if (!Number.isFinite(createdMs) || !Number.isFinite(nowMs)) {
    return false;
  }
  return nowMs <= createdMs + MESSAGE_EDIT_DELETE_WINDOW_MS;
}

export type CounterLevel = "hidden" | "subtle" | "warning" | "limit";

export interface CounterState {
  readonly visible: boolean;
  readonly level: CounterLevel;
  readonly count: number;
  readonly max: number;
  readonly label: string;
  readonly message: string | null;
}

export interface CappedPasteResult {
  readonly textToInsert: string;
  readonly truncated: boolean;
}

const numberFormatter = new Intl.NumberFormat("en-US");

export function countCodePoints(text: string): number {
  return Array.from(text).length;
}

export function sliceCodePoints(text: string, maxCodePoints: number): string {
  if (maxCodePoints <= 0) {
    return "";
  }
  const codePoints: string[] = [];
  for (const char of text) {
    if (codePoints.length >= maxCodePoints) {
      break;
    }
    codePoints.push(char);
  }
  return codePoints.join("");
}

export function capPastedText(currentTextWithoutSelection: string, pastedText: string): CappedPasteResult {
  const existingCount = countCodePoints(currentTextWithoutSelection);
  const remaining = Math.max(0, MAX_MESSAGE_LENGTH - existingCount);
  const pastedCount = countCodePoints(pastedText);

  if (pastedCount <= remaining) {
    return { textToInsert: pastedText, truncated: false };
  }

  return {
    textToInsert: sliceCodePoints(pastedText, remaining),
    truncated: true,
  };
}

export function isMessageBlank(text: string): boolean {
  return text.trim().length === 0;
}

export function getCounterState(count: number): CounterState {
  if (count < COUNTER_SHOW_THRESHOLD) {
    return {
      visible: false,
      level: "hidden",
      count,
      max: MAX_MESSAGE_LENGTH,
      label: "",
      message: null,
    };
  }

  const label = `${numberFormatter.format(count)} / ${numberFormatter.format(MAX_MESSAGE_LENGTH)}`;

  if (count >= MAX_MESSAGE_LENGTH) {
    return {
      visible: true,
      level: "limit",
      count,
      max: MAX_MESSAGE_LENGTH,
      label,
      message: MAX_LENGTH_WARNING_MESSAGE,
    };
  }

  if (count >= COUNTER_WARN_THRESHOLD) {
    return {
      visible: true,
      level: "warning",
      count,
      max: MAX_MESSAGE_LENGTH,
      label,
      message: null,
    };
  }

  return {
    visible: true,
    level: "subtle",
    count,
    max: MAX_MESSAGE_LENGTH,
    label,
    message: null,
  };
}
