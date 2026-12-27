import "@testing-library/jest-dom/vitest";
import { type InfiniteData, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { UserProfile } from "@/features/accounts/types";
import { getConversationsFilterKey, toConversationSummary } from "@/features/conversations/api";
import type {
  ConversationListResponse,
  ConversationSummaryResponse,
} from "@/features/conversations/types";
import { getMessagesQueryKey } from "@/features/messaging/api";
import { useDraftStore } from "@/features/messaging/draft-store";
import type { MessagePageResponse } from "@/features/messaging/types";
import { useRealtimeControlStore } from "@/features/realtime/control-store";
import { AppShell } from "@/features/shell/AppShell";
import { ConversationDataProvider } from "@/features/shell/conversation-data";
import { useAuthStore } from "@/lib/auth-store";

const ALICE: UserProfile = {
  id: "user-alice",
  display_name: "Alice Rivera",
  username: "alice_r",
  email: "alice@example.com",
  created_at: "2026-12-27T10:00:00Z",
  updated_at: "2026-12-27T10:00:00Z",
};

const CONV_OLDER: ConversationSummaryResponse = {
  id: "conv-1",
  type: "dm",
  title: "Bob Chen",
  partner: {
    id: "user-bob",
    display_name: "Bob Chen",
    username: "bob_c",
  },
  created_at: "2026-12-27T10:00:00Z",
  last_message_at: "2026-12-27T11:00:00Z",
  effective_activity_at: "2026-12-27T11:00:00Z",
  last_message_preview: "Message 2 from Bob",
  last_message_sender_id: "user-bob",
  unread_count: 2,
  first_unread_seq: 1,
  last_read_seq: 0,
  is_hidden: false,
};

const CONV_NEWER: ConversationSummaryResponse = {
  id: "conv-2",
  type: "dm",
  title: "Carol Diaz",
  partner: {
    id: "user-carol",
    display_name: "Carol Diaz",
    username: "carol_d",
  },
  created_at: "2026-12-27T10:00:00Z",
  last_message_at: "2026-12-27T11:30:00Z",
  effective_activity_at: "2026-12-27T11:30:00Z",
  last_message_preview: "Hi from Carol",
  last_message_sender_id: "user-carol",
  unread_count: 0,
  first_unread_seq: null,
  last_read_seq: 1,
  is_hidden: false,
};

function setViewportWidth(width: number) {
  Object.defineProperty(window, "innerWidth", {
    configurable: true,
    writable: true,
    value: width,
  });
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: query === "(min-width: 768px)" ? width >= 768 : false,
    media: query,
    onchange: null,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(() => true),
  }));
}

function makeMessagesPage(): InfiniteData<MessagePageResponse, string | undefined> {
  return {
    pages: [
      {
        items: [
          {
            id: "m-1",
            seq: 1,
            conversation_id: "conv-1",
            sender_id: "user-bob",
            sender_display_name: "Bob Chen",
            body: "Message 1 from Bob",
            created_at: "2026-12-27T10:59:00Z",
          },
          {
            id: "m-2",
            seq: 2,
            conversation_id: "conv-1",
            sender_id: "user-bob",
            sender_display_name: "Bob Chen",
            body: "Message 2 from Bob",
            created_at: "2026-12-27T11:00:00Z",
          },
        ],
        has_more: false,
        next_cursor: null,
      },
    ],
    pageParams: [undefined],
  };
}

function renderShellWithCache({
  initialPath = "/conversations/conv-1",
  width = 1280,
}: {
  initialPath?: string;
  width?: number;
} = {}) {
  setViewportWidth(width);
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  const listData: InfiniteData<ConversationListResponse, string | undefined> = {
    pages: [{ items: [CONV_NEWER, CONV_OLDER], has_more: false, next_cursor: null }],
    pageParams: [undefined],
  };
  queryClient.setQueryData(getConversationsFilterKey("all"), listData);
  queryClient.setQueryData(getMessagesQueryKey("conv-1"), makeMessagesPage());

  const Wrapper = () => {
    const cached = queryClient.getQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      getConversationsFilterKey("all"),
    );
    const items = cached?.pages[0]?.items ?? [CONV_NEWER, CONV_OLDER];
    return (
      <QueryClientProvider client={queryClient}>
        <ConversationDataProvider value={items.map(toConversationSummary)}>
          <MemoryRouter initialEntries={[initialPath]}>
            <Routes>
              <Route path="/" element={<AppShell enableDetailLookup />} />
              <Route path="/conversations/:conversationId" element={<AppShell enableDetailLookup />} />
            </Routes>
          </MemoryRouter>
        </ConversationDataProvider>
      </QueryClientProvider>
    );
  };

  const view = render(<Wrapper />);
  return { ...view, queryClient };
}

describe("AppShell clear conversation (US-13)", () => {
  beforeEach(() => {
    useAuthStore.getState().setSession({
      access_token: "test-access-token",
      refresh_token: "test-refresh-token",
      token_type: "bearer",
      expires_in: 900,
      user: ALICE,
    });
    useDraftStore.getState().clearAllDrafts();
    useRealtimeControlStore.getState().reset();
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    useAuthStore.getState().reset();
    useDraftStore.getState().clearAllDrafts();
    useRealtimeControlStore.getState().reset();
  });

  it("canceling Clear dialog via Cancel, Escape, or backdrop leaves messages, draft, and API untouched", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.mocked(fetch);
    fetchMock.mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
      if (url.includes("/messages")) {
        return new Response(JSON.stringify(makeMessagesPage().pages[0]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.includes("/read")) {
        return new Response(
          JSON.stringify({
            conversation_id: "conv-1",
            last_read_seq: 2,
            unread_count: 0,
            first_unread_seq: null,
            last_read_at: "2026-12-27T11:05:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });

    useDraftStore.getState().setDraft("conv-1", "my unsent draft");
    renderShellWithCache();

    expect(await screen.findByText("Message 1 from Bob")).toBeInTheDocument();

    // Open header menu -> Clear chat -> Cancel
    await user.click(screen.getByRole("button", { name: "Conversation options" }));
    await user.click(screen.getByRole("menuitem", { name: "Clear chat" }));
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();

    // Open again -> Escape (must not close active conversation!)
    await user.click(screen.getByRole("button", { name: "Conversation options" }));
    await user.click(screen.getByRole("menuitem", { name: "Clear chat" }));
    fireEvent.keyDown(screen.getByRole("alertdialog"), { key: "Escape" });
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Bob Chen" })).toBeInTheDocument();

    // Open again -> backdrop click
    await user.click(screen.getByRole("button", { name: "Conversation options" }));
    await user.click(screen.getByRole("menuitem", { name: "Clear chat" }));
    fireEvent.click(screen.getByTestId("clear-dialog-backdrop"));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();

    expect(screen.getByText("Message 1 from Bob")).toBeInTheDocument();
    expect(useDraftStore.getState().getDraft("conv-1")).toBe("my unsent draft");
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes("/clear"))).toBe(false);
  });

  it("confirming Clear empties feed immediately, discards draft, bumps clearGeneration, and preserves sidebar state", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.mocked(fetch);
    fetchMock.mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
      if (url.includes("/clear")) {
        return new Response(
          JSON.stringify({
            conversation_id: "conv-1",
            cleared_at: "2026-12-27T12:00:00Z",
            cleared_before_seq: 2,
            last_read_seq: 2,
            unread_count: 0,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.includes("/messages")) {
        return new Response(JSON.stringify(makeMessagesPage().pages[0]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });

    useDraftStore.getState().setDraft("conv-1", "discard me");
    const { queryClient } = renderShellWithCache();

    expect(await screen.findByText("Message 1 from Bob")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Conversation options" }));
    await user.click(screen.getByRole("menuitem", { name: "Clear chat" }));
    await user.click(screen.getByRole("button", { name: "Clear chat" }));

    await waitFor(() => {
      expect(screen.getByText("No messages yet. Say hello to start the conversation.")).toBeInTheDocument();
    });
    expect(screen.queryByText("Message 1 from Bob")).not.toBeInTheDocument();
    expect(screen.queryByText("Unread messages")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Jump to latest" })).not.toBeInTheDocument();
    expect(useDraftStore.getState().getDraft("conv-1")).toBe("");
    expect(useRealtimeControlStore.getState().clearGenerationById["conv-1"]).toBe(1);

    const listAfter = queryClient.getQueryData<InfiniteData<ConversationListResponse, string | undefined>>(
      getConversationsFilterKey("all"),
    );
    expect(listAfter?.pages[0]?.items.map((i) => i.id)).toEqual(["conv-2", "conv-1"]);
    expect(listAfter?.pages[0]?.items[1]?.last_message_preview).toBeNull();
    expect(listAfter?.pages[0]?.items[1]?.unread_count).toBe(0);
  });

  it("shows honest English role=alert error on Clear failure across both desktop and mobile without corrupting local state", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.mocked(fetch);
    fetchMock.mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
      if (url.includes("/clear")) {
        return new Response(
          JSON.stringify({
            error: {
              code: "rate_limited",
              message: "Too many requests. Please try again later.",
              field_errors: {},
            },
          }),
          { status: 429, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.includes("/messages")) {
        return new Response(JSON.stringify(makeMessagesPage().pages[0]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });

    useDraftStore.getState().setDraft("conv-1", "keep me");
    renderShellWithCache({ width: 390 });

    expect(await screen.findByText("Message 1 from Bob")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Conversation options" }));
    await user.click(screen.getByRole("menuitem", { name: "Clear chat" }));
    await user.click(screen.getByRole("button", { name: "Clear chat" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Too many requests. Please try again later.");
    expect(screen.getByText("Message 1 from Bob")).toBeInTheDocument();
    expect(useDraftStore.getState().getDraft("conv-1")).toBe("keep me");

    // Network failure fallback message on offline.
    fetchMock.mockImplementationOnce(async () => {
      throw new TypeError("Failed to fetch");
    });
    await act(async () => {
      await user.click(screen.getByRole("button", { name: "Conversation options" }));
      await user.click(screen.getByRole("menuitem", { name: "Clear chat" }));
      await user.click(screen.getByRole("button", { name: "Clear chat" }));
    });
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not clear this chat. Please check your connection and try again.",
    );
  });
});
