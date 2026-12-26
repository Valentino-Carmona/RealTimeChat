import { act, cleanup, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ConversationDataProvider,
  useConversations,
  type ConversationSummary,
} from "@/features/shell/conversation-data";

const SEAM_EVENT_NAME = "rtc:test-conversations-change";

function setTestSeamConversations(value: unknown) {
  (window as { __RTC_SHELL_TEST_CONVERSATIONS__?: unknown }).__RTC_SHELL_TEST_CONVERSATIONS__ =
    value;
}

function clearTestSeamConversations() {
  delete (window as { __RTC_SHELL_TEST_CONVERSATIONS__?: unknown })
    .__RTC_SHELL_TEST_CONVERSATIONS__;
}

function dispatchSeamChange() {
  window.dispatchEvent(new CustomEvent(SEAM_EVENT_NAME));
}

afterEach(() => {
  cleanup();
  clearTestSeamConversations();
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
});

describe("ConversationDataProvider and useConversations", () => {
  it("returns a frozen empty array when unprovided and test seam flag is unset", () => {
    vi.stubEnv("VITE_ENABLE_SHELL_TEST_SEAM", "");
    setTestSeamConversations([{ id: "conv-1", title: "Should be ignored" }]);

    const { result } = renderHook(() => useConversations());

    expect(result.current).toEqual([]);
    expect(Object.isFrozen(result.current)).toBe(true);

    act(() => {
      dispatchSeamChange();
    });

    expect(result.current).toEqual([]);
    expect(Object.isFrozen(result.current)).toBe(true);
  });

  it("ignores window test seam when VITE_ENABLE_SHELL_TEST_SEAM is not literally 'true'", () => {
    vi.stubEnv("VITE_ENABLE_SHELL_TEST_SEAM", "1");
    setTestSeamConversations([{ id: "conv-1", title: "Should be ignored" }]);

    const { result } = renderHook(() => useConversations());

    expect(result.current).toEqual([]);
    expect(Object.isFrozen(result.current)).toBe(true);
  });

  it("returns ConversationDataProvider context value over default and window seam", () => {
    vi.stubEnv("VITE_ENABLE_SHELL_TEST_SEAM", "true");
    setTestSeamConversations([{ id: "seam-1", title: "Seam Chat" }]);

    const provided: readonly ConversationSummary[] = [
      { id: "ctx-1", title: "Alice" },
      { id: "ctx-2", title: "Project Team" },
    ];
    const wrapper = ({ children }: { children: ReactNode }) => (
      <ConversationDataProvider value={provided}>{children}</ConversationDataProvider>
    );

    const { result } = renderHook(() => useConversations(), { wrapper });

    expect(result.current).toBe(provided);
  });

  it("returns empty array when test seam is enabled but window property is unset", () => {
    vi.stubEnv("VITE_ENABLE_SHELL_TEST_SEAM", "true");

    const { result } = renderHook(() => useConversations());

    expect(result.current).toEqual([]);
  });

  it("normalizes non-array window seam values to an empty array without throwing", () => {
    vi.stubEnv("VITE_ENABLE_SHELL_TEST_SEAM", "true");

    for (const invalidValue of [null, undefined, "not-an-array", 42, { id: "a", title: "A" }]) {
      setTestSeamConversations(invalidValue);
      const { result, unmount } = renderHook(() => useConversations());
      expect(result.current).toEqual([]);
      unmount();
    }
  });

  it("filters invalid items and deduplicates duplicate ids keeping the first entry", () => {
    vi.stubEnv("VITE_ENABLE_SHELL_TEST_SEAM", "true");
    setTestSeamConversations([
      null,
      undefined,
      "primitive",
      123,
      {},
      { id: "missing-title" },
      { title: "missing-id" },
      { id: 1, title: "Numeric id" },
      { id: "num-title", title: 99 },
      { id: "   ", title: "Blank id" },
      { id: "blank-title", title: "   " },
      { id: "conv-1", title: "First Entry" },
      { id: "conv-2", title: "Second Entry" },
      { id: "conv-1", title: "Duplicate Entry" },
    ]);

    const { result } = renderHook(() => useConversations());

    expect(result.current).toEqual([
      { id: "conv-1", title: "First Entry" },
      { id: "conv-2", title: "Second Entry" },
    ]);
  });

  it("updates live on rtc:test-conversations-change events and removes the listener on unmount", () => {
    vi.stubEnv("VITE_ENABLE_SHELL_TEST_SEAM", "true");
    const addEventListenerSpy = vi.spyOn(window, "addEventListener");
    const removeEventListenerSpy = vi.spyOn(window, "removeEventListener");

    setTestSeamConversations([{ id: "conv-1", title: "Initial Chat" }]);
    const { result, unmount } = renderHook(() => useConversations());

    expect(result.current).toEqual([{ id: "conv-1", title: "Initial Chat" }]);
    expect(addEventListenerSpy).toHaveBeenCalledWith(SEAM_EVENT_NAME, expect.any(Function));

    act(() => {
      setTestSeamConversations([
        { id: "conv-1", title: "Initial Chat" },
        { id: "conv-2", title: "Added Chat" },
      ]);
      dispatchSeamChange();
    });
    expect(result.current).toEqual([
      { id: "conv-1", title: "Initial Chat" },
      { id: "conv-2", title: "Added Chat" },
    ]);

    act(() => {
      setTestSeamConversations([]);
      dispatchSeamChange();
    });
    expect(result.current).toEqual([]);

    unmount();
    expect(removeEventListenerSpy).toHaveBeenCalledWith(SEAM_EVENT_NAME, expect.any(Function));
  });

  it("rejects URL-unsafe ids, non-plain objects, throwing getters, and freezes normalized output", () => {
    vi.stubEnv("VITE_ENABLE_SHELL_TEST_SEAM", "true");
    const throwingItem = {};
    Object.defineProperty(throwingItem, "id", {
      enumerable: true,
      get() {
        throw new Error("hostile getter");
      },
    });
    const dateLike = new Date();
    Object.assign(dateLike, { id: "date-id", title: "Date Chat" });
    const mapLike = new Map();
    Object.assign(mapLike, { id: "map-id", title: "Map Chat" });
    const nullProto = Object.create(null) as Record<string, unknown>;
    nullProto.id = "null-proto-id";
    nullProto.title = "Null Proto Chat";

    setTestSeamConversations([
      { id: ".", title: "Dot" },
      { id: "..", title: "DotDot" },
      { id: "a/b", title: "Slash" },
      { id: "\uD800", title: "Lone Surrogate" },
      dateLike,
      mapLike,
      throwingItem,
      nullProto,
      { id: "safe-id", title: "Safe Chat" },
    ]);

    const { result } = renderHook(() => useConversations());

    expect(result.current).toEqual([
      { id: "null-proto-id", title: "Null Proto Chat" },
      { id: "safe-id", title: "Safe Chat" },
    ]);
    expect(Object.isFrozen(result.current)).toBe(true);
    expect(Object.isFrozen(result.current[0])).toBe(true);
    expect(Object.isFrozen(result.current[1])).toBe(true);
  });
});
