export const GROUP_NAME_MIN_LENGTH = 1;
export const GROUP_NAME_MAX_LENGTH = 100;
export const GROUP_DESCRIPTION_MAX_LENGTH = 500;
export const GROUP_MIN_PARTICIPANTS = 2;
export const GROUP_MAX_PARTICIPANTS = 100;

const DISALLOWED_INVISIBLE_CHARS = new Set<string>([
  "\u00ad",
  "\u034f",
  "\u180e",
  "\u200b",
  "\u200c",
  "\u200e",
  "\u200f",
  "\u202a",
  "\u202b",
  "\u202c",
  "\u202d",
  "\u202e",
  "\ufeff",
]);

for (let cp = 0x2060; cp <= 0x206f; cp += 1) {
  DISALLOWED_INVISIBLE_CHARS.add(String.fromCodePoint(cp));
}

const LINE_BREAK_CHARS = new Set<string>(["\r", "\n", "\v", "\f", "\u0085", "\u2028", "\u2029"]);
const EMOJI_JOIN_CHARS = new Set<string>(["\u200d", "\ufe0f"]);

function isControlCodePoint(cp: number): boolean {
  return (cp >= 0x00 && cp <= 0x1f) || (cp >= 0x7f && cp <= 0x9f);
}

function isDisallowedGroupNameChar(ch: string): boolean {
  if (LINE_BREAK_CHARS.has(ch) || DISALLOWED_INVISIBLE_CHARS.has(ch)) {
    return true;
  }
  const cp = ch.codePointAt(0);
  return cp !== undefined && isControlCodePoint(cp);
}

function isDisallowedGroupDescriptionChar(ch: string): boolean {
  if (ch === "\n" || ch === "\t") {
    return false;
  }
  if (LINE_BREAK_CHARS.has(ch) || DISALLOWED_INVISIBLE_CHARS.has(ch)) {
    return true;
  }
  const cp = ch.codePointAt(0);
  return cp !== undefined && isControlCodePoint(cp);
}

export function countCodePoints(value: string): number {
  return Array.from(value).length;
}

export function validateGroupName(raw: string): { value: string; error: string | null } {
  const trimmed = raw.trim();
  if (!trimmed) {
    return {
      value: trimmed,
      error: "Group name must be between 1 and 100 characters.",
    };
  }
  const chars = Array.from(trimmed);
  if (chars.length > GROUP_NAME_MAX_LENGTH) {
    return {
      value: trimmed,
      error: "Group name must be between 1 and 100 characters.",
    };
  }
  if (chars.some(isDisallowedGroupNameChar)) {
    return {
      value: trimmed,
      error: "Group name cannot contain line breaks, control characters, or invisible characters.",
    };
  }
  if (chars.every((ch) => EMOJI_JOIN_CHARS.has(ch))) {
    return {
      value: trimmed,
      error: "Group name must include at least one visible character.",
    };
  }
  return { value: trimmed, error: null };
}

export function validateGroupDescription(raw: string | null | undefined): {
  value: string | null;
  error: string | null;
} {
  if (raw == null) {
    return { value: null, error: null };
  }
  const normalized = raw.replace(/\r\n/g, "\n").replace(/\r/g, "\n");
  const trimmed = normalized.trim();
  if (!trimmed) {
    return { value: null, error: null };
  }
  const chars = Array.from(trimmed);
  if (chars.length > GROUP_DESCRIPTION_MAX_LENGTH) {
    return {
      value: trimmed,
      error: "Group description must be at most 500 characters.",
    };
  }
  if (chars.some(isDisallowedGroupDescriptionChar)) {
    return {
      value: trimmed,
      error: "Group description cannot contain control characters or invisible characters.",
    };
  }
  return { value: trimmed, error: null };
}
