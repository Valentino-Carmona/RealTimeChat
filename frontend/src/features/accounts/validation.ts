export const RESERVED_USERNAMES: ReadonlySet<string> = new Set([
  "admin",
  "administrator",
  "api",
  "app",
  "auth",
  "billing",
  "chat",
  "config",
  "contact",
  "delete",
  "edit",
  "help",
  "home",
  "info",
  "login",
  "logout",
  "me",
  "mod",
  "moderator",
  "new",
  "null",
  "official",
  "owner",
  "profile",
  "realtimechat",
  "register",
  "reset",
  "root",
  "search",
  "security",
  "settings",
  "signin",
  "signout",
  "signup",
  "staff",
  "static",
  "support",
  "sys",
  "system",
  "team",
  "undefined",
  "user",
  "users",
  "web",
  "ws",
]);

export interface NormalizedValidationResult {
  value: string;
  errors: string[];
}

const USERNAME_PATTERN = /^[A-Za-z0-9_-]{3,30}$/;
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const WHITESPACE_PATTERN = /\s/;
const ASCII_ALNUM_PATTERN = /^[A-Za-z0-9]$/;
const DISALLOWED_DISPLAY_NAME_CATEGORY_PATTERN = /[\p{Cc}\p{Zl}\p{Zp}]/u;
const DISALLOWED_INVISIBLE_CHARS = new Set([
  "\r",
  "\n",
  "\v",
  "\f",
  "\u0085",
  "\u2028",
  "\u2029",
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
  ...Array.from({ length: 0x2070 - 0x2060 }, (_, idx) => String.fromCodePoint(0x2060 + idx)),
]);
const EMOJI_JOIN_CHARS = new Set(["\u200d", "\ufe0f"]);
const INVISIBLE_OR_SPACE_CATEGORY_PATTERN = /[\p{Cc}\p{Cf}\p{Zl}\p{Zp}\p{Zs}]/u;

function hasDisallowedDisplayNameChar(chars: string[]): boolean {
  return chars.some(
    (ch) => DISALLOWED_INVISIBLE_CHARS.has(ch) || DISALLOWED_DISPLAY_NAME_CATEGORY_PATTERN.test(ch),
  );
}

function codePoints(value: string): string[] {
  return Array.from(value);
}

export function validateDisplayName(raw: string): NormalizedValidationResult {
  const trimmed = raw.trim();
  const errors: string[] = [];

  if (!trimmed) {
    return {
      value: trimmed,
      errors: ["Display name must be between 1 and 50 characters."],
    };
  }

  const chars = codePoints(trimmed);
  if (chars.length > 50) {
    errors.push("Display name must be between 1 and 50 characters.");
  }

  if (hasDisallowedDisplayNameChar(chars)) {
    errors.push(
      "Display name cannot contain line breaks, control characters, or invisible characters.",
    );
  } else if (chars.every((ch) => EMOJI_JOIN_CHARS.has(ch))) {
    errors.push("Display name must include at least one visible character.");
  }

  return { value: trimmed, errors };
}

export function validateUsername(raw: string): NormalizedValidationResult {
  if (WHITESPACE_PATTERN.test(raw)) {
    return {
      value: raw,
      errors: [
        "Username must be 3 to 30 characters and contain only letters, numbers, underscores, or hyphens, with no spaces.",
      ],
    };
  }

  if (RESERVED_USERNAMES.has(raw.toLowerCase())) {
    return {
      value: raw,
      errors: ["This username is reserved and cannot be used."],
    };
  }

  if (!USERNAME_PATTERN.test(raw)) {
    return {
      value: raw,
      errors: [
        "Username must be 3 to 30 characters and contain only letters, numbers, underscores, or hyphens.",
      ],
    };
  }

  return { value: raw, errors: [] };
}

export function validateEmail(raw: string): NormalizedValidationResult {
  const trimmed = raw.trim();
  if (
    !trimmed ||
    WHITESPACE_PATTERN.test(trimmed) ||
    trimmed.length > 254 ||
    !EMAIL_PATTERN.test(trimmed)
  ) {
    return {
      value: trimmed,
      errors: ["Please enter a valid email address."],
    };
  }

  return { value: trimmed, errors: [] };
}

function isVisibleNonWhitespaceSymbol(ch: string): boolean {
  if (ASCII_ALNUM_PATTERN.test(ch)) {
    return false;
  }
  if (WHITESPACE_PATTERN.test(ch)) {
    return false;
  }
  return !INVISIBLE_OR_SPACE_CATEGORY_PATTERN.test(ch);
}

export function validatePassword(raw: string): string[] {
  const errors: string[] = [];
  const chars = codePoints(raw);

  if (chars.length < 8 || chars.length > 128) {
    errors.push("Password must be between 8 and 128 characters long.");
  }
  if (!/[A-Z]/.test(raw)) {
    errors.push("Password must include at least one uppercase letter (A-Z).");
  }
  if (!/[a-z]/.test(raw)) {
    errors.push("Password must include at least one lowercase letter (a-z).");
  }
  if (!/[0-9]/.test(raw)) {
    errors.push("Password must include at least one digit (0-9).");
  }
  if (!chars.some(isVisibleNonWhitespaceSymbol)) {
    errors.push("Password must include at least one visible symbol.");
  }

  return errors;
}

export function validatePasswordReset(
  newPassword: string,
  confirmPassword: string,
): Record<string, string[]> {
  const fieldErrors: Record<string, string[]> = {};
  const passwordErrors = validatePassword(newPassword);
  if (passwordErrors.length > 0) {
    fieldErrors.new_password = passwordErrors;
  }
  if (confirmPassword !== newPassword) {
    fieldErrors.confirm_password = ["Passwords do not match."];
  }
  return fieldErrors;
}
