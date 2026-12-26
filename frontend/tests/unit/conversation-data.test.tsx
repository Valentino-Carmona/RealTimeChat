import { cleanup, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it } from "vitest";
import {
  ConversationDataProvider,
  useConversations,
  useHasConversationDataProvider,
  type ConversationSummary,
} from "@/features/shell/conversation-data";

afterEach(() => {
  cleanup();
});

describe("ConversationDataProvider, useConversations, and useHasConversationDataProvider", () => {
  it("returns a frozen empty array when no provider is mounted", () => {
    const { result } = renderHook(() => useConversations());

    expect(result.current).toEqual([]);
    expect(Object.isFrozen(result.current)).toBe(true);
  });

  it("reports false from useHasConversationDataProvider when no provider is mounted", () => {
    const { result } = renderHook(() => useHasConversationDataProvider());

    expect(result.current).toBe(false);
  });

  it("reports true from useHasConversationDataProvider when inside a provider", () => {
    const wrapper = ({ children }: { children: ReactNode }) => (
      <ConversationDataProvider value={[]}>{children}</ConversationDataProvider>
    );

    const { result } = renderHook(() => useHasConversationDataProvider(), { wrapper });

    expect(result.current).toBe(true);
  });

  it("returns the provided ConversationDataProvider value including optional DM fields", () => {
    const provided: readonly ConversationSummary[] = [
      { id: "ctx-1", title: "Alice" },
      { id: "ctx-2", title: "Marco Diaz", partnerUsername: "marco_d", type: "dm" },
    ];
    const wrapper = ({ children }: { children: ReactNode }) => (
      <ConversationDataProvider value={provided}>{children}</ConversationDataProvider>
    );

    const { result } = renderHook(() => useConversations(), { wrapper });

    expect(result.current).toBe(provided);
    expect(result.current[1]?.partnerUsername).toBe("marco_d");
    expect(result.current[1]?.type).toBe("dm");
  });
});
