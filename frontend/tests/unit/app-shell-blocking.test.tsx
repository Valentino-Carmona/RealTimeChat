import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BLOCKS_QUERY_KEY } from "@/features/blocking/api";
import {
  flattenConversationPages,
  getConversationsFilterKey,
  toConversationSummary,
  useConversationsInfiniteQuery,
} from "@/features/conversations/api";
import type { ConversationListResponse } from "@/features/conversations/types";
import { useDraftStore } from "@/features/messaging/draft-store";
import {
  applyRealtimeServerEvent,
  parseRealtimeServerEvent,
} from "@/features/realtime/event-handlers";
import { AppShell } from "@/features/shell/AppShell";
import { ConversationDataProvider } from "@/features/shell/conversation-data";
import { useAuthStore } from "@/lib/auth-store";
import { ApiError } from "@/lib/api-client";

const apiRequestMock = vi.fn();

vi.mock("@/lib/api-client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...actual,
    apiRequest: (...args: unknown[]) => apiRequestMock(...args),
  };
});

function seedAuthenticatedUser() {
  useAuthStore.setState({
    status: "authenticated",
    accessToken: "test-token",
    user: {
      id: "user-alice",
      display_name: "Alice",
      username: "alice",
      email: "alice@example.com",
      created_at: "2026-12-27T00:00:00Z",
      updated_at: "2026-12-27T00:00:00Z",
    },
  });
}

function makeInitialList(isBlockedByMe = false): ConversationListResponse {
  return {
    items: [
      {
        id: "conv-bob",
        type: "dm",
        partner: {
          id: "user-bob",
          display_name: "Bob",
          username: "Bob_Two",
        },
        created_at: "2026-12-27T10:00:00Z",
        last_message_at: "2026-12-27T11:00:00Z",
        effective_activity_at: "2026-12-27T11:00:00Z",
        last_message_preview: "Hello before block",
        last_message_sender_id: "user-bob",
        unread_count: 2,
        first_unread_seq: 1,
        last_read_seq: 0,
        is_hidden: false,
        is_blocked_by_me: isBlockedByMe,
      },
    ],
    has_more: false,
    next_cursor: null,
  };
}

function ShellHarness() {
  const query = useConversationsInfiniteQuery("all");
  const summaries = flattenConversationPages(query.data).map(toConversationSummary);
  return (
    <ConversationDataProvider value={summaries}>
      <AppShell />
    </ConversationDataProvider>
  );
}

function renderShell(isBlockedByMe = false) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: Number.POSITIVE_INFINITY },
      mutations: { retry: false },
    },
  });

  queryClient.setQueryData(getConversationsFilterKey("all"), {
    pages: [makeInitialList(isBlockedByMe)],
    pageParams: [undefined],
  });
  queryClient.setQueryData(BLOCKS_QUERY_KEY, { items: [] });

  const view = render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/conversations/conv-bob"]}>
        <Routes>
          <Route path="/" element={<ShellHarness />} />
          <Route path="/conversations/:conversationId" element={<ShellHarness />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

  return { queryClient, ...view };
}

describe("AppShell blocking integration (US1)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    seedAuthenticatedUser();
    useDraftStore.getState().clearAllDrafts();
    Object.defineProperty(window, "innerWidth", { writable: true, configurable: true, value: 1280 });
    apiRequestMock.mockImplementation((path: string, options?: { method?: string }) => {
      if (path.includes("/messages")) {
        return Promise.resolve({ items: [], has_more: false, next_cursor: null });
      }
      if (path.startsWith("/api/v1/conversations")) {
        return Promise.resolve(makeInitialList(false));
      }
      if (path.startsWith("/api/v1/blocks/user-bob") && options?.method === "PUT") {
        return Promise.resolve({
          blocked_user: {
            id: "user-bob",
            display_name: "Bob",
            username: "Bob_Two",
            blocked_at: "2026-12-27T12:00:00Z",
          },
        });
      }
      return Promise.resolve({});
    });
  });

  afterEach(() => {
    cleanup();
    useDraftStore.getState().clearAllDrafts();
  });

  it("exposes partner identity trigger inside h1 and View profile + Block in DM header menu", async () => {
    renderShell(false);

    const heading = screen.getByRole("heading", { level: 1 });
    expect(heading.getAttribute("tabindex")).toBe("-1");

    const identityBtn = within(heading).getByRole("button", { name: "View profile for Bob" });
    expect(identityBtn.getAttribute("aria-haspopup")).toBe("dialog");
    expect(identityBtn.className).toContain("min-h-11");

    // Open partner profile popover from identity trigger
    fireEvent.click(identityBtn);
    const popover = screen.getByRole("dialog", { name: "Bob profile" });
    expect(popover).toBeTruthy();
    expect(within(popover).getByText("@Bob_Two")).toBeTruthy();

    // Pressing Escape inside popover closes only popover, keeping DM open
    act(() => {
      popover.dispatchEvent(
        new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }),
      );
    });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByRole("main", { name: "Active conversation" })).toBeTruthy();

    // Open DM header menu and check View profile + Block
    fireEvent.click(screen.getByRole("button", { name: "Conversation options" }));
    expect(screen.getByRole("menuitem", { name: "View profile" })).toBeTruthy();
    expect(screen.getByRole("menuitem", { name: "Block" })).toBeTruthy();
  });

  it("canceling BlockUserDialog is a no-op preserving composer and draft", () => {
    useDraftStore.getState().setDraft("conv-bob", "Keep my draft");
    renderShell(false);

    fireEvent.click(screen.getByRole("button", { name: "Conversation options" }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Block" }));

    const dialog = screen.getByRole("alertdialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));

    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(apiRequestMock).not.toHaveBeenCalledWith(
      expect.stringContaining("/api/v1/blocks/"),
      expect.anything(),
    );
    expect(useDraftStore.getState().getDraft("conv-bob")).toBe("Keep my draft");
    expect(screen.getByRole("textbox")).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Blocked contact notice" })).toBeNull();
  });

  it("confirming Block discards draft, replaces composer with BlockedComposerNotice, and keeps sidebar row unchanged", async () => {
    useDraftStore.getState().setDraft("conv-bob", "Unsent secret");
    renderShell(false);

    fireEvent.click(screen.getByRole("button", { name: "Conversation options" }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Block" }));

    const dialog = screen.getByRole("alertdialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Block" }));

    await waitFor(() => {
      expect(screen.getByRole("region", { name: "Blocked contact notice" })).toBeTruthy();
    });

    expect(apiRequestMock).toHaveBeenCalledWith("/api/v1/blocks/user-bob", { method: "PUT" });
    expect(useDraftStore.getState().getDraft("conv-bob")).toBe("");
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.queryByRole("button", { name: "Send" })).toBeNull();

    // Sidebar row stays visually unchanged (no "Blocked" badge, unread count preserved)
    const sidebar = screen.getByRole("complementary");
    expect(within(sidebar).getByText("Hello before block")).toBeTruthy();
    expect(within(sidebar).getByText("2")).toBeTruthy();
    expect(within(sidebar).queryByText(/blocked/i)).toBeNull();
  });

  it("closes dialog and shows honest alert without mutating state or draft on block failure", async () => {
    useDraftStore.getState().setDraft("conv-bob", "Still here");
    apiRequestMock.mockImplementation((path: string, options?: { method?: string }) => {
      if (path.includes("/messages")) {
        return Promise.resolve({ items: [], has_more: false, next_cursor: null });
      }
      if (path.startsWith("/api/v1/blocks/user-bob") && options?.method === "PUT") {
        return Promise.reject(
          new ApiError({
            status: 429,
            code: "rate_limited",
            message: "Too many attempts. Please wait a moment and try again.",
          }),
        );
      }
      return Promise.resolve({});
    });

    renderShell(false);

    fireEvent.click(screen.getByRole("button", { name: "Conversation options" }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Block" }));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Block" }));

    await waitFor(() => {
      expect(screen.getByRole("alert").textContent).toContain(
        "Too many attempts. Please wait a moment and try again.",
      );
    });

    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(screen.getByRole("textbox")).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Blocked contact notice" })).toBeNull();
    expect(useDraftStore.getState().getDraft("conv-bob")).toBe("Still here");
  });

  it("converges live and discards draft when receiving user_blocked WS event", async () => {
    useDraftStore.getState().setDraft("conv-bob", "Unsent WS draft");
    const { queryClient } = renderShell(false);
    expect(screen.getByRole("textbox")).toBeTruthy();

    const event = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "user_blocked",
        event_id: "evt-ws-blk",
        occurred_at: "2026-12-27T12:20:00Z",
        payload: {
          blocked_user: {
            id: "user-bob",
            display_name: "Bob",
            username: "Bob_Two",
            blocked_at: "2026-12-27T12:20:00Z",
          },
        },
      }),
    );
    expect(event).not.toBeNull();
    act(() => {
      applyRealtimeServerEvent(queryClient, event!);
    });

    await waitFor(() => {
      expect(screen.getByRole("region", { name: "Blocked contact notice" })).toBeTruthy();
    });
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(useDraftStore.getState().getDraft("conv-bob")).toBe("");
  });
});

describe("AppShell unblocking integration (US2)", () => {
  let serverBlocked = true;

  beforeEach(() => {
    vi.clearAllMocks();
    serverBlocked = true;
    seedAuthenticatedUser();
    useDraftStore.getState().clearAllDrafts();
    Object.defineProperty(window, "innerWidth", { writable: true, configurable: true, value: 1280 });
    apiRequestMock.mockImplementation((path: string, options?: { method?: string }) => {
      if (path.includes("/messages")) {
        return Promise.resolve({ items: [], has_more: false, next_cursor: null });
      }
      if (path.startsWith("/api/v1/conversations")) {
        return Promise.resolve(makeInitialList(serverBlocked));
      }
      if (path.startsWith("/api/v1/blocks/user-bob") && options?.method === "DELETE") {
        serverBlocked = false;
        return Promise.resolve({ unblocked_user_id: "user-bob" });
      }
      return Promise.resolve({});
    });
  });

  afterEach(() => {
    cleanup();
    useDraftStore.getState().clearAllDrafts();
  });

  it("unblocks directly from BlockedComposerNotice with zero confirmation modal", async () => {
    renderShell(true);

    const notice = screen.getByRole("region", { name: "Blocked contact notice" });
    fireEvent.click(within(notice).getByRole("button", { name: "Unblock" }));

    expect(screen.queryByRole("alertdialog")).toBeNull();
    await waitFor(() => {
      expect(screen.getByRole("textbox")).toBeTruthy();
    });
    expect(apiRequestMock).toHaveBeenCalledWith("/api/v1/blocks/user-bob", { method: "DELETE" });
    expect(screen.queryByRole("region", { name: "Blocked contact notice" })).toBeNull();
  });

  it("unblocks directly from DM header menu with zero confirmation modal", async () => {
    renderShell(true);

    fireEvent.click(screen.getByRole("button", { name: "Conversation options" }));
    expect(screen.queryByRole("menuitem", { name: "Block" })).toBeNull();
    fireEvent.click(screen.getByRole("menuitem", { name: "Unblock" }));

    expect(screen.queryByRole("alertdialog")).toBeNull();
    await waitFor(() => {
      expect(screen.getByRole("textbox")).toBeTruthy();
    });
    expect(apiRequestMock).toHaveBeenCalledWith("/api/v1/blocks/user-bob", { method: "DELETE" });
    expect(screen.queryByRole("region", { name: "Blocked contact notice" })).toBeNull();
  });

  it("unblocks directly from PartnerProfilePopover and closes popover on success", async () => {
    renderShell(true);

    fireEvent.click(screen.getByRole("button", { name: "View profile for Bob" }));
    const popover = screen.getByRole("dialog", { name: "Bob profile" });
    fireEvent.click(within(popover).getByRole("button", { name: "Unblock" }));

    expect(screen.queryByRole("alertdialog")).toBeNull();
    await waitFor(() => {
      expect(screen.getByRole("textbox")).toBeTruthy();
    });
    expect(apiRequestMock).toHaveBeenCalledWith("/api/v1/blocks/user-bob", { method: "DELETE" });
    expect(screen.queryByRole("dialog", { name: "Bob profile" })).toBeNull();
    expect(screen.queryByRole("region", { name: "Blocked contact notice" })).toBeNull();
  });

  it("converges live when receiving user_unblocked WS event", async () => {
    const { queryClient } = renderShell(true);
    expect(screen.getByRole("region", { name: "Blocked contact notice" })).toBeTruthy();

    serverBlocked = false;
    const event = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "user_unblocked",
        event_id: "evt-ws-unblk",
        occurred_at: "2026-12-27T12:20:00Z",
        payload: { unblocked_user_id: "user-bob" },
      }),
    );
    expect(event).not.toBeNull();
    act(() => {
      applyRealtimeServerEvent(queryClient, event!);
    });

    await waitFor(() => {
      expect(screen.getByRole("textbox")).toBeTruthy();
    });
    expect(screen.queryByRole("region", { name: "Blocked contact notice" })).toBeNull();
  });

  it("shows honest alert and keeps blocked notice on unblock failure", async () => {
    apiRequestMock.mockImplementation((path: string, options?: { method?: string }) => {
      if (path.includes("/messages")) {
        return Promise.resolve({ items: [], has_more: false, next_cursor: null });
      }
      if (path.startsWith("/api/v1/blocks/user-bob") && options?.method === "DELETE") {
        return Promise.reject(
          new ApiError({
            status: 429,
            code: "rate_limited",
            message: "Too many attempts. Please wait a moment and try again.",
          }),
        );
      }
      return Promise.resolve({});
    });

    renderShell(true);

    const notice = screen.getByRole("region", { name: "Blocked contact notice" });
    fireEvent.click(within(notice).getByRole("button", { name: "Unblock" }));

    await waitFor(() => {
      expect(screen.getByRole("alert").textContent).toContain(
        "Too many attempts. Please wait a moment and try again.",
      );
    });

    expect(screen.getByRole("region", { name: "Blocked contact notice" })).toBeTruthy();
    expect(screen.queryByRole("textbox")).toBeNull();
  });
});
