import { describe, expect, it } from "vitest";

import {
  countCodePoints,
  GROUP_DESCRIPTION_MAX_LENGTH,
  GROUP_NAME_MAX_LENGTH,
  validateGroupDescription,
  validateGroupName,
} from "../../src/features/conversations/group-validation";

describe("group-validation", () => {
  it("counts Unicode code points accurately for surrogate-pair emojis", () => {
    expect(countCodePoints("abc")).toBe(3);
    expect(countCodePoints("😀")).toBe(1);
    expect(countCodePoints("😀".repeat(100))).toBe(100);
  });

  it("validates single-line group names preserving consecutive internal spaces", () => {
    expect(validateGroupName("  A  ")).toEqual({
      value: "A",
      error: null,
    });
    expect(validateGroupName("  Study   Group  ")).toEqual({
      value: "Study   Group",
      error: null,
    });
    expect(validateGroupName("😀".repeat(GROUP_NAME_MAX_LENGTH)).error).toBeNull();
  });

  it("rejects empty, overlong, multi-line, control, and invisible group names", () => {
    expect(validateGroupName("").error).not.toBeNull();
    expect(validateGroupName("   ").error).not.toBeNull();
    expect(validateGroupName("\n\t").error).not.toBeNull();
    expect(validateGroupName("a".repeat(GROUP_NAME_MAX_LENGTH + 1)).error).not.toBeNull();
    expect(validateGroupName("Line\nBreak").error).not.toBeNull();
    expect(validateGroupName("Line\rBreak").error).not.toBeNull();
    expect(validateGroupName("Bad\u0000Name").error).not.toBeNull();
    expect(validateGroupName("Bad\u200bName").error).not.toBeNull();
    expect(validateGroupName("\u200d\ufe0f").error).not.toBeNull();
  });

  it("normalizes empty/whitespace descriptions to null and allows multi-line plain text", () => {
    expect(validateGroupDescription(null)).toEqual({ value: null, error: null });
    expect(validateGroupDescription("")).toEqual({ value: null, error: null });
    expect(validateGroupDescription("   \n\t  ")).toEqual({ value: null, error: null });
    expect(validateGroupDescription("  Line 1\r\nLine  2\rLine 3  ")).toEqual({
      value: "Line 1\nLine  2\nLine 3",
      error: null,
    });
    expect(validateGroupDescription("🔥".repeat(GROUP_DESCRIPTION_MAX_LENGTH)).error).toBeNull();
  });

  it("rejects overlong and control-char descriptions", () => {
    expect(
      validateGroupDescription("x".repeat(GROUP_DESCRIPTION_MAX_LENGTH + 1)).error,
    ).not.toBeNull();
    expect(validateGroupDescription("Bad\u0000desc").error).not.toBeNull();
    expect(validateGroupDescription("Bad\u200bdesc").error).not.toBeNull();
    expect(validateGroupDescription("Bad\u202edesc").error).not.toBeNull();
  });
});
