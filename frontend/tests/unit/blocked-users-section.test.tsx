import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SettingsPage } from "@/features/accounts/pages/SettingsPage";
import type { AuthSessionResponse, UserProfile } from "@/features/accounts/types";
import { BlockedUsersSection } from "@/features/blocking/components/BlockedUsersSection";
import type { BlockedUsersListResponse } from "@/features/blocking/types";
import { useAuthStore } from "@/lib/auth-store";

const SAMPLE_USER: UserProfile = {
  id: "550e8400-e29b-41d4-a716-446655440000",
  display_name: "Alice",
  username: "Alice_Dev",
  email: "alice@example.com",
  created_at: "2026-12-23T12:00:00Z",
  updated_at: "2026-12-23T12:00:00Z",
};

const SAMPLE_SESSION: AuthSessionResponse = {
  access_token: "access-jwt-blocks",
  refresh_token: "refresh-token-blocks",
  token_type: "bearer",
  expires_in: 900,
  user: SAMPLE_USER,
};

function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
}

function renderWithProviders(ui: React.ReactElement, queryClient = createQueryClient()) {
  return {
    queryClient,
    ...render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>{ui}</MemoryRouter>
      </QueryClientProvider>,
    ),
  };
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

beforeEach(() => {
  localStorage.clear();
  useAuthStore.getState().setSession(SAMPLE_SESSION);
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("BlockedUsersSection", () => {
  it("renders loading status then calm English empty state when zero users are blocked", async () => {
    let resolveFetch: ((res: Response) => void) | undefined;
    const fetchPromise = new Promise<Response>((resolve) => {
      resolveFetch = resolve;
    });
    vi.stubGlobal("fetch", vi.fn().mockReturnValue(fetchPromise));

    renderWithProviders(<BlockedUsersSection />);

    expect(screen.getByRole("heading", { level: 2, name: "Blocked users" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Loading blocked users...");

    resolveFetch?.(jsonResponse({ items: [] } satisfies BlockedUsersListResponse));

    await waitFor(() => {
      expect(screen.getByText("No blocked users")).toBeInTheDocument();
    });
    expect(screen.getByText("You have not blocked anyone.")).toBeInTheDocument();
  });

  it("renders populated list with live display name (whitespace-pre truncate), original-casing @username, and direct Unblock returning to empty state", async () => {
    const user = userEvent.setup();
    const initialList: BlockedUsersListResponse = {
      items: [
        {
          id: "u-sam",
          display_name: "Samantha  Lee",
          username: "Sam_Dev",
          blocked_at: "2026-12-27T12:10:00Z",
        },
        {
          id: "u-charlie",
          display_name: "Charlie",
          username: "Charlie_QA",
          blocked_at: "2026-12-27T12:05:00Z",
        },
      ],
    };

    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/api/v1/blocks") && method === "GET") {
        return Promise.resolve(jsonResponse(initialList));
      }
      if (url.endsWith("/api/v1/blocks/u-sam") && method === "DELETE") {
        return Promise.resolve(jsonResponse({ unblocked_user_id: "u-sam" }));
      }
      if (url.endsWith("/api/v1/blocks/u-charlie") && method === "DELETE") {
        return Promise.resolve(jsonResponse({ unblocked_user_id: "u-charlie" }));
      }
      return Promise.reject(new Error(`Unexpected request: ${method} ${url}`));
    });
    vi.stubGlobal("fetch", fetchMock);

    renderWithProviders(<BlockedUsersSection />);

    const samName = await screen.findByText("Samantha  Lee", {
      normalizer: (text) => text,
    });
    expect(samName.className).toContain("whitespace-pre");
    expect(samName.className).toContain("truncate");
    expect(screen.getByText("@Sam_Dev")).toBeInTheDocument();
    expect(screen.getByText("@Charlie_QA")).toBeInTheDocument();

    const unblockSamBtn = screen.getByRole("button", { name: "Unblock Samantha Lee" });
    expect(unblockSamBtn).toHaveAttribute("aria-label", "Unblock Samantha  Lee");
    expect(unblockSamBtn.className).toContain("min-h-11");

    // Direct unblock with zero confirmation modal
    await user.click(unblockSamBtn);
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();

    await waitFor(() => {
      expect(screen.queryByText("@Sam_Dev")).not.toBeInTheDocument();
    });
    expect(screen.getByText("@Charlie_QA")).toBeInTheDocument();

    // Unblocking last user returns to empty state
    await user.click(screen.getByRole("button", { name: "Unblock Charlie" }));
    await waitFor(() => {
      expect(screen.getByText("No blocked users")).toBeInTheDocument();
    });
    expect(screen.getByText("You have not blocked anyone.")).toBeInTheDocument();
  });

  it("shows honest role=alert error when fetching blocked users fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    renderWithProviders(<BlockedUsersSection />);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent?.trim().length).toBeGreaterThan(0);
    expect(screen.queryByText("No blocked users")).not.toBeInTheDocument();
  });

  it("shows honest role=alert error when unblock fails (including 429) without removing the entry", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/api/v1/blocks") && method === "GET") {
        return Promise.resolve(
          jsonResponse({
            items: [
              {
                id: "u-sam",
                display_name: "Sam",
                username: "Sam_Dev",
                blocked_at: "2026-12-27T12:10:00Z",
              },
            ],
          } satisfies BlockedUsersListResponse),
        );
      }
      if (url.endsWith("/api/v1/blocks/u-sam") && method === "DELETE") {
        return Promise.resolve(
          jsonResponse(
            {
              error: {
                code: "rate_limited",
                message: "Too many attempts. Please wait a moment and try again.",
                field_errors: {},
              },
            },
            429,
          ),
        );
      }
      return Promise.reject(new Error(`Unexpected request: ${method} ${url}`));
    });
    vi.stubGlobal("fetch", fetchMock);

    renderWithProviders(<BlockedUsersSection />);

    const unblockBtn = await screen.findByRole("button", { name: "Unblock Sam" });
    await user.click(unblockBtn);

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Too many attempts. Please wait a moment and try again.");
    expect(screen.getByText("@Sam_Dev")).toBeInTheDocument();
  });

  it("mounts inside SettingsPage preserving h1 Account settings and 001 profile form untouched", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({ items: [] })));

    renderWithProviders(<SettingsPage />);

    expect(screen.getByRole("heading", { level: 1, name: "Account settings" })).toBeInTheDocument();
    expect(screen.getByLabelText("Display name")).toHaveValue("Alice");
    expect(screen.getByLabelText("Username")).toHaveValue("Alice_Dev");
    expect(screen.getByRole("heading", { level: 2, name: "Blocked users" })).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("No blocked users")).toBeInTheDocument();
    });
  });
});
