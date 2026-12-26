import { describe, expect, it } from "vitest";
import { useDraftStore } from "@/features/messaging/draft-store";
import {
  capPastedText,
  COUNTER_SHOW_THRESHOLD,
  COUNTER_WARN_THRESHOLD,
  countCodePoints,
  getCounterState,
  isMessageBlank,
  MAX_MESSAGE_LENGTH,
  sliceCodePoints,
} from "@/features/messaging/validation";

describe("message validation helpers", () => {
  it("exports expected length and threshold constants", () => {
    expect(MAX_MESSAGE_LENGTH).toBe(2000);
    expect(COUNTER_SHOW_THRESHOLD).toBe(1800);
    expect(COUNTER_WARN_THRESHOLD).toBe(1950);
  });

  it("counts Unicode code points accurately for emojis and ZWJ sequences", () => {
    expect(countCodePoints("")).toBe(0);
    expect(countCodePoints("hello")).toBe(5);
    expect(countCodePoints("👋")).toBe(1);
    expect(countCodePoints("👋".repeat(2000))).toBe(2000);
    // Family ZWJ sequence is 7 code points (not UTF-16 length 11).
    const zwjFamily = "👨‍👩‍👧‍👦";
    expect(zwjFamily.length).toBe(11);
    expect(countCodePoints(zwjFamily)).toBe(7);
  });

  it("slices by Unicode code point without splitting surrogate pairs", () => {
    const text = "a👋b🚀c";
    expect(sliceCodePoints(text, 2)).toBe("a👋");
    expect(sliceCodePoints(text, 4)).toBe("a👋b🚀");
    expect(sliceCodePoints(text, 10)).toBe(text);
  });

  it("caps pasted text to remaining capacity and flags truncation", () => {
    const existing = "👋".repeat(1998);
    const fit = capPastedText(existing, "🚀🚀");
    expect(fit).toEqual({
      textToInsert: "🚀🚀",
      truncated: false,
    });

    const over = capPastedText(existing, "🚀🚀🔥");
    expect(over).toEqual({
      textToInsert: "🚀🚀",
      truncated: true,
    });
    expect(countCodePoints(existing + over.textToInsert)).toBe(2000);

    const full = "a".repeat(2000);
    expect(capPastedText(full, "x")).toEqual({
      textToInsert: "",
      truncated: true,
    });
  });

  it("checks blank messages after trimming outer whitespace", () => {
    expect(isMessageBlank("")).toBe(true);
    expect(isMessageBlank("   \t\n  ")).toBe(true);
    expect(isMessageBlank("  hi  ")).toBe(false);
    expect(isMessageBlank("👋")).toBe(false);
  });

  it("returns counter threshold bands correctly", () => {
    expect(getCounterState(0)).toEqual({
      visible: false,
      level: "hidden",
      count: 0,
      max: 2000,
      label: "",
      message: null,
    });
    expect(getCounterState(1799).visible).toBe(false);
    expect(getCounterState(1800)).toEqual({
      visible: true,
      level: "subtle",
      count: 1800,
      max: 2000,
      label: "1,800 / 2,000",
      message: null,
    });
    expect(getCounterState(1949).level).toBe("subtle");
    expect(getCounterState(1950)).toEqual({
      visible: true,
      level: "warning",
      count: 1950,
      max: 2000,
      label: "1,950 / 2,000",
      message: null,
    });
    expect(getCounterState(1999).level).toBe("warning");
    expect(getCounterState(2000)).toEqual({
      visible: true,
      level: "limit",
      count: 2000,
      max: 2000,
      label: "2,000 / 2,000",
      message: "Maximum 2,000 characters reached.",
    });
  });
});

describe("draft-store", () => {
  it("stores drafts per conversation, clears individually and globally, and never writes localStorage", () => {
    window.localStorage.clear();
    const store = useDraftStore.getState();
    store.clearAllDrafts();

    expect(store.getDraft("dm-1")).toBe("");

    store.setDraft("dm-1", "Hello Alice");
    store.setDraft("dm-2", "Hello Bob");
    expect(useDraftStore.getState().getDraft("dm-1")).toBe("Hello Alice");
    expect(useDraftStore.getState().getDraft("dm-2")).toBe("Hello Bob");

    store.clearDraft("dm-1");
    expect(useDraftStore.getState().getDraft("dm-1")).toBe("");
    expect(useDraftStore.getState().getDraft("dm-2")).toBe("Hello Bob");

    store.setDraft("dm-2", "");
    expect(useDraftStore.getState().drafts).toEqual({});

    store.setDraft("dm-3", "Temporary");
    store.clearAllDrafts();
    expect(useDraftStore.getState().drafts).toEqual({});
    expect(window.localStorage.length).toBe(0);
  });
});
