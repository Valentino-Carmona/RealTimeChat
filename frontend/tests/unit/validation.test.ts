import { describe, expect, it } from "vitest";
import {
  RESERVED_USERNAMES,
  validateDisplayName,
  validateEmail,
  validatePassword,
  validatePasswordReset,
  validateUsername,
} from "@/features/accounts/validation";

const EXPECTED_RESERVED = [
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
];

describe("RESERVED_USERNAMES parity", () => {
  it("contains all 45 authoritative reserved usernames", () => {
    expect(EXPECTED_RESERVED).toHaveLength(45);
    expect(RESERVED_USERNAMES.size).toBe(45);
    for (const name of EXPECTED_RESERVED) {
      expect(RESERVED_USERNAMES.has(name)).toBe(true);
    }
  });
});

describe("validateDisplayName (INV-1)", () => {
  it("trims outer whitespace while preserving internal spaces", () => {
    const result = validateDisplayName("  Alex  Rivera  ");
    expect(result.value).toBe("Alex  Rivera");
    expect(result.errors).toEqual([]);
  });

  it("counts Unicode code points for astral emojis instead of UTF-16 code units", () => {
    const fiftyEmojis = "🙂".repeat(50);
    expect(fiftyEmojis.length).toBe(100); // UTF-16 trap
    expect(validateDisplayName(fiftyEmojis).errors).toEqual([]);

    const fiftyOneEmojis = "🙂".repeat(51);
    expect(validateDisplayName(fiftyOneEmojis).errors.length).toBeGreaterThan(0);
  });

  it("accepts Unicode letters, compound emojis, and exact boundaries", () => {
    expect(validateDisplayName("A").errors).toEqual([]);
    expect(validateDisplayName("Sofía Méndez").errors).toEqual([]);
    expect(validateDisplayName("Dev 👩‍💻").errors).toEqual([]);
    expect(validateDisplayName("Heart ❤️").errors).toEqual([]);
    expect(validateDisplayName("  " + "x".repeat(50) + "  ").value).toBe("x".repeat(50));
  });

  it.each([
    "",
    "   ",
    "\t  ",
    "x".repeat(51),
    "Alex\nRivera",
    "Alex\rRivera",
    "Alex\tRivera",
    "Alex\u2028Rivera",
    "Alex\u200bRivera",
    "Alex\u200cRivera",
    "Alex\u202eRivera",
    "Alex\ufeffRivera",
    "Alex\u00adRivera",
    "\u200d",
    "\ufe0f",
    "\u200d\ufe0f",
  ])("rejects invalid display name %j", (raw) => {
    expect(validateDisplayName(raw).errors.length).toBeGreaterThan(0);
  });
});

describe("validateUsername (INV-2)", () => {
  it("preserves casing and accepts valid handles", () => {
    for (const raw of ["abc", "Alex_Rivera-9", "a".repeat(30)]) {
      const result = validateUsername(raw);
      expect(result.value).toBe(raw);
      expect(result.errors).toEqual([]);
    }
  });

  it.each(["", "ab", "a".repeat(31), " alex", "alex ", "al ex", "alex.r", "álvaro"])(
    "rejects invalid username %j",
    (raw) => {
      expect(validateUsername(raw).errors.length).toBeGreaterThan(0);
    },
  );

  it("rejects all 45 reserved usernames case-insensitively", () => {
    for (const name of EXPECTED_RESERVED) {
      expect(validateUsername(name).errors).toEqual([
        "This username is reserved and cannot be used.",
      ]);
      expect(validateUsername(name.toUpperCase()).errors).toEqual([
        "This username is reserved and cannot be used.",
      ]);
    }
  });
});

describe("validateEmail (INV-3)", () => {
  it("trims outer whitespace and preserves original casing", () => {
    const result = validateEmail("  Alex@Example.com  ");
    expect(result.value).toBe("Alex@Example.com");
    expect(result.errors).toEqual([]);
  });

  it.each(["", "   ", "not-an-email", "alex@ example.com", "a@b", "a".repeat(245) + "@example.com"])(
    "rejects invalid email %j",
    (raw) => {
      expect(validateEmail(raw).errors.length).toBeGreaterThan(0);
    },
  );
});

describe("validatePassword (INV-4)", () => {
  it("accepts valid untrimmed passwords using Unicode code points", () => {
    expect(validatePassword("Ab1!wxyz")).toEqual([]);
    expect(validatePassword("Ab1!wxyz ")).toEqual([]);
    expect(validatePassword(" Str0ng!a")).toEqual([]);
    expect(validatePassword("Ab1!🙂" + "x".repeat(123))).toEqual([]); // 128 code points
    expect(validatePassword("Ab1€wxyz")).toEqual([]);
  });

  it("rejects length boundaries, whitespace-only symbol, and invisible chars", () => {
    expect(validatePassword("Ab1!xyz").length).toBeGreaterThan(0); // 7 code points
    expect(validatePassword("Ab1!🙂" + "x".repeat(124)).length).toBeGreaterThan(0); // 129 code points
    expect(validatePassword("Abcdefg1 ").length).toBeGreaterThan(0); // whitespace != symbol
    expect(validatePassword("Ab1\u200bwxyz").length).toBeGreaterThan(0); // invisible != symbol
  });

  it("returns all failing rule messages simultaneously", () => {
    expect(validatePassword("abc").length).toBeGreaterThanOrEqual(4);
  });

  it("checks confirmation equality verbatim without trimming", () => {
    expect(validatePasswordReset("Ab1!wxyz", "Ab1!wxyz")).toEqual({});
    expect(validatePasswordReset("Ab1!wxyz ", "Ab1!wxyz")).toHaveProperty("confirm_password");
    const both = validatePasswordReset("abc", "xyz");
    expect(both).toHaveProperty("new_password");
    expect(both).toHaveProperty("confirm_password");
  });
});
