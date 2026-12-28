import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthGuard } from "@/app/guards";
import { CURRENT_USER_QUERY_KEY } from "@/features/accounts/api";
import { HomePage } from "@/features/accounts/pages/HomePage";
import { LoginPage } from "@/features/accounts/pages/LoginPage";
import { SettingsPage } from "@/features/accounts/pages/SettingsPage";
import type { AuthSessionResponse, UserProfile } from "@/features/accounts/types";
import {
  REFRESH_TOKEN_STORAGE_KEY,
  useAuthStore,
} from "@/lib/auth-store";

const SAMPLE_USER: UserProfile = {
  id: "550e8400-e29b-41d4-a716-446655440000",
  display_name: "Alex R.",
  username: "Alex_Rivera",
  email: "Alex@Example.com",
  created_at: "2026-12-23T12:00:00Z",
  updated_at: "2026-12-23T12:00:00Z",
};

const SAMPLE_SESSION: AuthSessionResponse = {
  access_token: "access-jwt-settings",
  refresh_token: "refresh-token-settings",
  token_type: "bearer",
  expires_in: 900,
  user: SAMPLE_USER,
};

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="current-path">{location.pathname}</div>;
}

function renderSettingsApp(initialEntry = "/settings") {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  if (useAuthStore.getState().status === "authenticated") {
    queryClient.setQueryData(CURRENT_USER_QUERY_KEY, useAuthStore.getState().user);
  }

  const view = render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <LocationProbe />
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route element={<AuthGuard />}>
            <Route path="/" element={<HomePage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

  return { queryClient, ...view };
}

beforeEach(() => {
  localStorage.clear();
  useAuthStore.getState().reset();
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("SettingsPage", () => {
  it("renders editable display name and read-only username and email preserving original casing", () => {
    useAuthStore.getState().setSession(SAMPLE_SESSION);
    renderSettingsApp("/settings");

    expect(screen.getByRole("heading", { level: 1, name: "Account settings" })).toBeInTheDocument();

    const displayNameInput = screen.getByLabelText("Display name") as HTMLInputElement;
    expect(displayNameInput).toHaveValue("Alex R.");
    expect(displayNameInput).not.toHaveAttribute("readonly");
    expect(displayNameInput).toHaveAttribute("autocomplete", "name");

    const usernameInput = screen.getByLabelText("Username") as HTMLInputElement;
    expect(usernameInput).toHaveValue("Alex_Rivera");
    expect(usernameInput).toHaveAttribute("readonly");
    expect(screen.getByText("Your unique username cannot be changed.")).toBeInTheDocument();

    const emailInput = screen.getByLabelText("Email address") as HTMLInputElement;
    expect(emailInput).toHaveValue("Alex@Example.com");
    expect(emailInput).toHaveAttribute("readonly");

    expect(screen.getByRole("link", { name: "Back to app" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("button", { name: "Save changes" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign out" })).toBeInTheDocument();
  });

  it("auto-trims display name on save, preserves internal spaces, updates cache, announces status, and reflects on /", async () => {
    const user = userEvent.setup();
    const updatedUser: UserProfile = {
      ...SAMPLE_USER,
      display_name: "Alex  Rivera",
      updated_at: "2026-12-23T12:05:00Z",
    };
    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/blocks")) {
        return Promise.resolve(
          new Response(JSON.stringify({ items: [] }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return Promise.resolve(
        new Response(JSON.stringify(updatedUser), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    useAuthStore.getState().setSession(SAMPLE_SESSION);
    const { queryClient } = renderSettingsApp("/settings");

    const displayNameInput = screen.getByLabelText("Display name");
    await user.clear(displayNameInput);
    await user.type(displayNameInput, "  Alex  Rivera  ");
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/saved|updated/i);
    });

    const patchCalls = fetchMock.mock.calls.filter(([u]) => String(u).includes("/api/v1/users/me"));
    expect(patchCalls).toHaveLength(1);
    const [url, init] = patchCalls[0] as [string, RequestInit];
    expect(url).toContain("/api/v1/users/me");
    expect(init.method).toBe("PATCH");
    const headers = new Headers(init.headers);
    expect(headers.get("Authorization")).toBe("Bearer access-jwt-settings");
    expect(JSON.parse(String(init.body))).toEqual({ display_name: "Alex  Rivera" });

    expect(displayNameInput).toHaveValue("Alex  Rivera");
    expect(useAuthStore.getState().user?.display_name).toBe("Alex  Rivera");
    expect(queryClient.getQueryData<UserProfile>(CURRENT_USER_QUERY_KEY)?.display_name).toBe(
      "Alex  Rivera",
    );

    await user.click(screen.getByRole("link", { name: "Back to app" }));
    await waitFor(() => {
      expect(screen.getByTestId("current-path")).toHaveTextContent("/");
    });
    expect(
      screen.getByText("Alex  Rivera", { normalizer: (text) => text }),
    ).toBeInTheDocument();
  });

  it("rejects empty, whitespace-only, and over-50-char display names inline without calling API or mutating persisted user", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      if (String(input).endsWith("/api/v1/blocks")) {
        return Promise.resolve(
          new Response(JSON.stringify({ items: [] }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return Promise.reject(new Error(`Unexpected request: ${String(input)}`));
    });
    vi.stubGlobal("fetch", fetchMock);

    useAuthStore.getState().setSession(SAMPLE_SESSION);
    const { queryClient } = renderSettingsApp("/settings");

    const displayNameInput = screen.getByLabelText("Display name");

    await user.clear(displayNameInput);
    await user.type(displayNameInput, "   ");
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    expect(displayNameInput).toHaveAttribute("aria-invalid", "true");
    const errorId = displayNameInput.getAttribute("aria-describedby");
    expect(errorId).toBeTruthy();
    expect(screen.getByText("Display name must be between 1 and 50 characters.")).toBeInTheDocument();

    await user.clear(displayNameInput);
    await user.type(displayNameInput, "a".repeat(51));
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    expect(displayNameInput).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Display name must be between 1 and 50 characters.")).toBeInTheDocument();
    const profileCalls = fetchMock.mock.calls.filter(([u]) => String(u).includes("/api/v1/users/me"));
    expect(profileCalls).toHaveLength(0);

    expect(useAuthStore.getState().user?.display_name).toBe("Alex R.");
    expect(queryClient.getQueryData<UserProfile>(CURRENT_USER_QUERY_KEY)?.display_name).toBe(
      "Alex R.",
    );
    expect(screen.getByText("Alex R.")).toBeInTheDocument();
  });

  it("surfaces server-side validation errors inline without changing the persisted display name", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      if (String(input).endsWith("/api/v1/blocks")) {
        return Promise.resolve(
          new Response(JSON.stringify({ items: [] }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return Promise.resolve(
        new Response(
          JSON.stringify({
            error: {
              code: "validation_error",
              message: "Please correct the highlighted fields.",
              field_errors: {
                display_name: [
                  "Display name cannot contain line breaks, control characters, or invisible characters.",
                ],
              },
            },
          }),
          { status: 422, headers: { "Content-Type": "application/json" } },
        ),
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    useAuthStore.getState().setSession(SAMPLE_SESSION);
    renderSettingsApp("/settings");

    const displayNameInput = screen.getByLabelText("Display name");
    await user.clear(displayNameInput);
    await user.type(displayNameInput, "Alex Rivera");
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() => {
      expect(
        screen.getByText(
          "Display name cannot contain line breaks, control characters, or invisible characters.",
        ),
      ).toBeInTheDocument();
    });

    expect(displayNameInput).toHaveAttribute("aria-invalid", "true");
    expect(useAuthStore.getState().user?.display_name).toBe("Alex R.");
    expect(screen.getByText("Alex R.")).toBeInTheDocument();
  });

  it("supports sign out from SettingsPage and wipes auth state", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      if (String(input).endsWith("/api/v1/blocks")) {
        return Promise.resolve(
          new Response(JSON.stringify({ items: [] }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return Promise.resolve(new Response(null, { status: 204 }));
    });
    vi.stubGlobal("fetch", fetchMock);

    useAuthStore.getState().setSession(SAMPLE_SESSION);
    renderSettingsApp("/settings");

    await user.click(screen.getByRole("button", { name: "Sign out" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Sign in to RealTimeChat" })).toBeInTheDocument();
    });

    expect(localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)).toBeNull();
    expect(useAuthStore.getState().status).toBe("unauthenticated");
    expect(screen.getByTestId("current-path")).toHaveTextContent("/login");
  });

  it("redirects unauthenticated visitors away from /settings with zero private data", () => {
    useAuthStore.getState().setStatus("unauthenticated");
    renderSettingsApp("/settings");

    expect(screen.getByRole("heading", { name: "Sign in to RealTimeChat" })).toBeInTheDocument();
    expect(screen.queryByText("Account settings")).not.toBeInTheDocument();
    expect(screen.queryByText("Alex R.")).not.toBeInTheDocument();
  });
});
