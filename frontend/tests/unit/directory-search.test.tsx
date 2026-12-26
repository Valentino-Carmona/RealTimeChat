import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DirectorySearch } from "@/features/conversations/components/DirectorySearch";
import type { DirectoryUserEntry } from "@/features/conversations/types";
import { ApiError } from "@/lib/api-client";

const apiRequestMock = vi.fn();

vi.mock("@/lib/api-client", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api-client")>("@/lib/api-client");
  return {
    ...actual,
    apiRequest: (...args: unknown[]) => apiRequestMock(...args),
  };
});

function renderDirectorySearch(options?: {
  onSelectUser?: (user: DirectoryUserEntry) => void | Promise<void>;
  onActiveChange?: (isActive: boolean) => void;
}) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });

  const onSelectUser = options?.onSelectUser ?? vi.fn();
  const onActiveChange = options?.onActiveChange ?? vi.fn();

  const view = render(
    <QueryClientProvider client={queryClient}>
      <DirectorySearch onSelectUser={onSelectUser} onActiveChange={onActiveChange} />
    </QueryClientProvider>,
  );

  return { ...view, onSelectUser, onActiveChange, queryClient };
}

async function advanceDebounce(ms = 250) {
  await act(async () => {
    vi.advanceTimersByTime(ms);
  });
}

describe("DirectorySearch", () => {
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
    renderDirectorySearch({ onActiveChange });

    const input = screen.getByRole("searchbox", { name: "Search users" });
    expect(input).toHaveAttribute("maxLength", "100");
    expect(input).toHaveAttribute("placeholder", "Search users by name or @username");
    expect(onActiveChange).toHaveBeenLastCalledWith(false);

    for (const value of ["   ", "@", "  @  ", ""]) {
      fireEvent.change(input, { target: { value } });
      await advanceDebounce(300);
      expect(apiRequestMock).not.toHaveBeenCalled();
      expect(onActiveChange).toHaveBeenLastCalledWith(false);
    }
  });

  it("debounces query dispatch by 250ms and renders space-preserved names and original-casing @username", async () => {
    let resolveSearch: ((value: { items: DirectoryUserEntry[] }) => void) | undefined;
    apiRequestMock.mockImplementation(
      () =>
        new Promise<{ items: DirectoryUserEntry[] }>((resolve) => {
          resolveSearch = resolve;
        }),
    );

    const onActiveChange = vi.fn();
    renderDirectorySearch({ onActiveChange });

    const input = screen.getByRole("searchbox", { name: "Search users" });
    fireEvent.change(input, { target: { value: "mar" } });
    expect(onActiveChange).toHaveBeenLastCalledWith(true);

    await advanceDebounce(249);
    expect(apiRequestMock).not.toHaveBeenCalled();

    await advanceDebounce(1);
    expect(apiRequestMock).toHaveBeenCalledTimes(1);
    expect(apiRequestMock).toHaveBeenCalledWith(
      "/api/v1/users/search?q=mar",
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    );
    expect(screen.getByRole("status")).toHaveTextContent("Searching...");

    await act(async () => {
      resolveSearch?.({
        items: [
          { id: "u1", display_name: "Marco  Diaz", username: "Marco_D" },
          { id: "u2", display_name: "Maria Lopez", username: "mlopez" },
        ],
      });
      await vi.runAllTimersAsync();
    });

    const marcoButton = screen.getByRole("button", { name: /Marco\s+Diaz/i });
    expect(marcoButton.className).toContain("min-h-11");

    const displayNameEl = screen.getByText((_content, element) => {
      return element?.tagName === "SPAN" && element.textContent === "Marco  Diaz";
    });
    expect(displayNameEl.className).toContain("truncate");
    expect(displayNameEl.className).toContain("whitespace-pre");
    expect(screen.getByText("@Marco_D")).toBeInTheDocument();
    expect(screen.getByText("@mlopez")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /friend|request|add/i })).not.toBeInTheDocument();
  });

  it("renders friendly empty state when zero users match", async () => {
    apiRequestMock.mockResolvedValue({ items: [] });
    renderDirectorySearch();

    const input = screen.getByRole("searchbox", { name: "Search users" });
    fireEvent.change(input, { target: { value: "zzzzzz" } });
    await advanceDebounce(250);
    await act(async () => {
      await vi.runAllTimersAsync();
    });

    expect(screen.getByRole("status")).toHaveTextContent("No users found.");
  });

  it("shows neutral retry-later alert on 429 rate limit", async () => {
    apiRequestMock.mockRejectedValue(
      new ApiError({
        status: 429,
        code: "rate_limited",
        message: "Too many attempts. Please wait a moment and try again.",
        retryAfterSeconds: 60,
      }),
    );
    renderDirectorySearch();

    const input = screen.getByRole("searchbox", { name: "Search users" });
    fireEvent.change(input, { target: { value: "mar" } });
    await advanceDebounce(250);
    await act(async () => {
      await vi.runAllTimersAsync();
    });

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Too many attempts. Please wait a moment and try again.",
    );
  });

  it("shows transient neutral error notice on non-429 failures", async () => {
    apiRequestMock.mockRejectedValue(
      new ApiError({
        status: 500,
        code: "internal_error",
        message: "Server error",
      }),
    );
    renderDirectorySearch();

    const input = screen.getByRole("searchbox", { name: "Search users" });
    fireEvent.change(input, { target: { value: "mar" } });
    await advanceDebounce(250);
    await act(async () => {
      await vi.runAllTimersAsync();
    });

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Could not search users right now. Please try again.",
    );
  });

  it("clears the search input after selecting a result and leaves active conversation alone on Escape", async () => {
    const user: DirectoryUserEntry = {
      id: "u-sofia",
      display_name: "Sofia",
      username: "Sofia_2026",
    };
    apiRequestMock.mockResolvedValue({ items: [user] });
    const onSelectUser = vi.fn();
    const onActiveChange = vi.fn();
    const outerEscapeHandler = vi.fn();

    render(
      <div onKeyDown={outerEscapeHandler}>
        <QueryClientProvider
          client={
            new QueryClient({
              defaultOptions: { queries: { retry: false } },
            })
          }
        >
          <DirectorySearch onSelectUser={onSelectUser} onActiveChange={onActiveChange} />
        </QueryClientProvider>
      </div>,
    );

    const input = screen.getByRole("searchbox", { name: "Search users" });
    fireEvent.change(input, { target: { value: "@sofia" } });
    await advanceDebounce(250);
    await act(async () => {
      await vi.runAllTimersAsync();
    });

    fireEvent.keyDown(input, { key: "Escape" });
    expect(input).toHaveValue("@sofia");

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /Sofia/i }));
    });

    expect(onSelectUser).toHaveBeenCalledWith(user);
    expect(input).toHaveValue("");
    expect(onActiveChange).toHaveBeenLastCalledWith(false);
  });
});
