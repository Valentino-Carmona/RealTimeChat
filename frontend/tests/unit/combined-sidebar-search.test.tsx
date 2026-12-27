import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CombinedSidebarSearch } from "@/features/conversations/components/CombinedSidebarSearch";
import type {
  CombinedSearchResponse,
  ConversationSummaryResponse,
  DirectoryUserEntry,
} from "@/features/conversations/types";
import { ApiError } from "@/lib/api-client";

const apiRequestMock = vi.fn();

vi.mock("@/lib/api-client", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api-client")>("@/lib/api-client");
  return {
    ...actual,
    apiRequest: (...args: unknown[]) => apiRequestMock(...args),
  };
});

function renderCombinedSearch(options?: {
  onSelectConversation?: (conversationId: string) => void | Promise<void>;
  onSelectUser?: (user: DirectoryUserEntry) => void | Promise<void>;
  onActiveChange?: (isActive: boolean) => void;
  disabled?: boolean;
}) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });

  const onSelectConversation = options?.onSelectConversation ?? vi.fn();
  const onSelectUser = options?.onSelectUser ?? vi.fn();
  const onActiveChange = options?.onActiveChange ?? vi.fn();

  const view = render(
    <QueryClientProvider client={queryClient}>
      <CombinedSidebarSearch
        onSelectConversation={onSelectConversation}
        onSelectUser={onSelectUser}
        onActiveChange={onActiveChange}
        disabled={options?.disabled}
      />
    </QueryClientProvider>,
  );

  return { ...view, onSelectConversation, onSelectUser, onActiveChange, queryClient };
}

async function advanceDebounce(ms = 250) {
  await act(async () => {
    vi.advanceTimersByTime(ms);
  });
}

describe("CombinedSidebarSearch", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    apiRequestMock.mockReset();
  });

  afterEach(() => {
    cleanup();
    vi.useRealTimers();
  });

  it("skips API calls for empty, whitespace-only, and lone '@' queries and reports idle", async () => {
    const onActiveChange = vi.fn();
    renderCombinedSearch({ onActiveChange });

    const input = screen.getByRole("searchbox", { name: "Search conversations and users" });
    expect(input).toHaveAttribute("maxLength", "100");
    expect(input).toHaveAttribute("placeholder", "Search conversations or @username");
    expect(input).toHaveAttribute("autocomplete", "off");
    expect(input).toHaveAttribute("spellcheck", "false");
    expect(onActiveChange).toHaveBeenLastCalledWith(false);
    expect(screen.queryByRole("button", { name: "Clear search" })).not.toBeInTheDocument();

    for (const value of ["   ", "@", "  @  ", ""]) {
      fireEvent.change(input, { target: { value } });
      await advanceDebounce(300);
      expect(apiRequestMock).not.toHaveBeenCalled();
      expect(onActiveChange).toHaveBeenLastCalledWith(false);
    }
  });

  it("debounces query dispatch by 250ms and renders labeled Conversations and People sections with space-preserved names and original-casing @username", async () => {
    let resolveSearch: ((value: CombinedSearchResponse) => void) | undefined;
    apiRequestMock.mockImplementation(
      () =>
        new Promise<CombinedSearchResponse>((resolve) => {
          resolveSearch = resolve;
        }),
    );

    const onActiveChange = vi.fn();
    renderCombinedSearch({ onActiveChange });

    const input = screen.getByRole("searchbox", { name: "Search conversations and users" });
    fireEvent.change(input, { target: { value: "d" } });
    expect(onActiveChange).toHaveBeenLastCalledWith(true);

    await advanceDebounce(249);
    expect(apiRequestMock).not.toHaveBeenCalled();

    await advanceDebounce(1);
    expect(apiRequestMock).toHaveBeenCalledTimes(1);
    expect(apiRequestMock).toHaveBeenCalledWith(
      "/api/v1/search?q=d",
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    );
    expect(screen.getByRole("status")).toHaveTextContent("Searching...");

    const dianaConv: ConversationSummaryResponse = {
      id: "conv-diana",
      type: "dm",
      title: "Diana  Prince",
      partner: { id: "u-diana", display_name: "Diana  Prince", username: "Diana_P" },
      created_at: "2026-12-26T10:00:00Z",
      last_message_at: "2026-12-26T12:00:00Z",
      effective_activity_at: "2026-12-26T12:00:00Z",
      last_message_preview: "See you soon",
      last_message_sender_id: "u-diana",
      unread_count: 1,
      first_unread_seq: 12,
      last_read_seq: 11,
    };
    const derekUser: DirectoryUserEntry = {
      id: "u-derek",
      display_name: "Derek  Hale",
      username: "Derek_H",
    };

    await act(async () => {
      resolveSearch?.({
        conversations: [dianaConv],
        users: [derekUser],
      });
      await vi.runAllTimersAsync();
    });

    const convRegion = screen.getByRole("region", { name: "Conversations" });
    const peopleRegion = screen.getByRole("region", { name: "People" });

    expect(within(convRegion).getByRole("heading", { name: "Conversations" })).toBeInTheDocument();
    expect(within(peopleRegion).getByRole("heading", { name: "People" })).toBeInTheDocument();

    const dianaButton = within(convRegion).getByRole("button", { name: /Diana\s+Prince/i });
    expect(dianaButton.className).toContain("min-h-11");
    expect(within(convRegion).getByText("@Diana_P")).toBeInTheDocument();

    const dianaTitleEl = within(convRegion).getByText((_content, element) => {
      return element?.tagName === "SPAN" && element.textContent === "Diana  Prince";
    });
    expect(dianaTitleEl.className).toContain("truncate");
    expect(dianaTitleEl.className).toContain("whitespace-pre");

    const derekButton = within(peopleRegion).getByRole("button", { name: /Derek\s+Hale/i });
    expect(derekButton.className).toContain("min-h-11");
    expect(within(peopleRegion).getByText("@Derek_H")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /friend|request|add/i })).not.toBeInTheDocument();
  });

  it("omits empty sections when only Conversations or only People match (including group-title search seam)", async () => {
    const groupConv: ConversationSummaryResponse = {
      id: "grp-design",
      type: "group",
      title: "Design Team",
      partner: { id: "u-placeholder", display_name: "Design Team", username: "design_team" },
      created_at: "2026-12-26T09:00:00Z",
      last_message_at: "2026-12-26T11:30:00Z",
      effective_activity_at: "2026-12-26T11:30:00Z",
      last_message_preview: "Updated mockups",
      last_message_sender_id: "u-placeholder",
      unread_count: 0,
      first_unread_seq: null,
      last_read_seq: 5,
    };

    apiRequestMock.mockResolvedValueOnce({
      conversations: [groupConv],
      users: [],
    });

    renderCombinedSearch();

    const input = screen.getByRole("searchbox", { name: "Search conversations and users" });
    fireEvent.change(input, { target: { value: "Design" } });
    await advanceDebounce(250);
    await act(async () => {
      await vi.runAllTimersAsync();
    });

    const convRegion = screen.getByRole("region", { name: "Conversations" });
    expect(within(convRegion).getByRole("button", { name: /Design Team/i })).toBeInTheDocument();
    expect(within(convRegion).queryByText("@design_team")).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "People" })).not.toBeInTheDocument();

    apiRequestMock.mockResolvedValueOnce({
      conversations: [],
      users: [{ id: "u-nora", display_name: "Nora Lee", username: "nora_l" }],
    });

    fireEvent.change(input, { target: { value: "nora" } });
    await advanceDebounce(250);
    await act(async () => {
      await vi.runAllTimersAsync();
    });

    expect(screen.queryByRole("region", { name: "Conversations" })).not.toBeInTheDocument();
    const peopleRegion = screen.getByRole("region", { name: "People" });
    expect(within(peopleRegion).getByRole("button", { name: /Nora Lee/i })).toBeInTheDocument();
  });

  it("renders friendly empty state when neither conversations nor people match", async () => {
    apiRequestMock.mockResolvedValue({ conversations: [], users: [] });
    renderCombinedSearch();

    const input = screen.getByRole("searchbox", { name: "Search conversations and users" });
    fireEvent.change(input, { target: { value: "zzzzzz" } });
    await advanceDebounce(250);
    await act(async () => {
      await vi.runAllTimersAsync();
    });

    expect(screen.getByRole("status")).toHaveTextContent(
      "No conversations or people matched your search.",
    );
  });

  it("shows neutral retry-later alert on 429 rate limit and preserves input", async () => {
    apiRequestMock.mockRejectedValue(
      new ApiError({
        status: 429,
        code: "rate_limited",
        message: "Too many attempts. Please wait a moment and try again.",
        retryAfterSeconds: 60,
      }),
    );
    renderCombinedSearch();

    const input = screen.getByRole("searchbox", { name: "Search conversations and users" });
    fireEvent.change(input, { target: { value: "mar" } });
    await advanceDebounce(250);
    await act(async () => {
      await vi.runAllTimersAsync();
    });

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Too many attempts. Please wait a moment and try again.",
    );
    expect(input).toHaveValue("mar");
  });

  it("shows transient neutral error notice on non-429 failures", async () => {
    apiRequestMock.mockRejectedValue(
      new ApiError({
        status: 500,
        code: "internal_error",
        message: "Server error",
      }),
    );
    renderCombinedSearch();

    const input = screen.getByRole("searchbox", { name: "Search conversations and users" });
    fireEvent.change(input, { target: { value: "mar" } });
    await advanceDebounce(250);
    await act(async () => {
      await vi.runAllTimersAsync();
    });

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Could not search right now. Please try again.",
    );
  });

  it("provides a 44x44px clear button that exits search mode and calls preventDefault and stopPropagation on Escape", async () => {
    const onActiveChange = vi.fn();
    const outerEscapeHandler = vi.fn();
    apiRequestMock.mockResolvedValue({ conversations: [], users: [] });

    render(
      <div onKeyDown={outerEscapeHandler}>
        <QueryClientProvider
          client={
            new QueryClient({
              defaultOptions: { queries: { retry: false } },
            })
          }
        >
          <CombinedSidebarSearch
            onSelectConversation={vi.fn()}
            onSelectUser={vi.fn()}
            onActiveChange={onActiveChange}
          />
        </QueryClientProvider>
      </div>,
    );

    const input = screen.getByRole("searchbox", { name: "Search conversations and users" });
    fireEvent.change(input, { target: { value: "@sofia" } });
    await advanceDebounce(250);
    await act(async () => {
      await vi.runAllTimersAsync();
    });

    const escapeEvent = new KeyboardEvent("keydown", {
      key: "Escape",
      bubbles: true,
      cancelable: true,
    });
    const dispatched = input.dispatchEvent(escapeEvent);
    expect(dispatched).toBe(false);
    expect(escapeEvent.defaultPrevented).toBe(true);
    expect(outerEscapeHandler).not.toHaveBeenCalled();
    expect(input).toHaveValue("@sofia");

    const clearButton = screen.getByRole("button", { name: "Clear search" });
    expect(clearButton.className).toContain("min-h-11");
    expect(clearButton.className).toContain("min-w-11");
    fireEvent.click(clearButton);

    expect(input).toHaveValue("");
    expect(onActiveChange).toHaveBeenLastCalledWith(false);
    expect(screen.queryByRole("button", { name: "Clear search" })).not.toBeInTheDocument();
  });

  it("clears the search input and exits search mode after selecting a conversation or user", async () => {
    const conv: ConversationSummaryResponse = {
      id: "conv-sofia",
      type: "dm",
      title: "Sofia",
      partner: { id: "u-sofia", display_name: "Sofia", username: "Sofia_2026" },
      created_at: "2026-12-26T10:00:00Z",
      last_message_at: null,
    };
    const user: DirectoryUserEntry = {
      id: "u-sam",
      display_name: "Sam",
      username: "Sam_2026",
    };
    apiRequestMock.mockResolvedValue({ conversations: [conv], users: [user] });

    const onSelectConversation = vi.fn();
    const onSelectUser = vi.fn();
    const onActiveChange = vi.fn();
    renderCombinedSearch({ onSelectConversation, onSelectUser, onActiveChange });

    const input = screen.getByRole("searchbox", { name: "Search conversations and users" });
    fireEvent.change(input, { target: { value: "s" } });
    await advanceDebounce(250);
    await act(async () => {
      await vi.runAllTimersAsync();
    });

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /Sofia/i }));
    });
    expect(onSelectConversation).toHaveBeenCalledWith("conv-sofia");
    expect(input).toHaveValue("");
    expect(onActiveChange).toHaveBeenLastCalledWith(false);

    fireEvent.change(input, { target: { value: "s" } });
    await advanceDebounce(250);
    await act(async () => {
      await vi.runAllTimersAsync();
    });

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /Sam/i }));
    });
    expect(onSelectUser).toHaveBeenCalledWith(user);
    expect(input).toHaveValue("");
    expect(onActiveChange).toHaveBeenLastCalledWith(false);
  });
});
