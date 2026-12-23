import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AuthSessionResponse, UserProfile } from "@/features/accounts/types";
import { HomePage } from "@/features/accounts/pages/HomePage";
import { RegisterPage } from "@/features/accounts/pages/RegisterPage";
import { REFRESH_TOKEN_STORAGE_KEY, useAuthStore } from "@/lib/auth-store";

const SAMPLE_USER: UserProfile = {
  id: "550e8400-e29b-41d4-a716-446655440000",
  display_name: "Alex  Rivera",
  username: "Alex_Rivera",
  email: "Alex@Example.com",
  created_at: "2026-12-23T12:00:00Z",
  updated_at: "2026-12-23T12:00:00Z",
};

const SAMPLE_SESSION: AuthSessionResponse = {
  access_token: "access-jwt-register",
  refresh_token: "refresh-token-register",
  token_type: "bearer",
  expires_in: 900,
  user: SAMPLE_USER,
};

function renderWithProviders(initialEntry = "/register") {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  const view = render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/login" element={<h1>Sign in destination</h1>} />
          <Route path="/settings" element={<h1>Account settings destination</h1>} />
          <Route path="/" element={<HomePage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

  return { queryClient, ...view };
}

beforeEach(() => {
  localStorage.clear();
  useAuthStore.getState().reset();
  useAuthStore.getState().setStatus("unauthenticated");
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("RegisterPage", () => {
  it("submits valid details, persists session, and navigates to the minimal landing view", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(SAMPLE_SESSION), {
        status: 201,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    renderWithProviders("/register");

    await user.type(screen.getByLabelText("Display name"), "  Alex  Rivera  ");
    await user.type(screen.getByLabelText("Username"), "Alex_Rivera");
    await user.type(screen.getByLabelText("Email address"), "Alex@Example.com");
    await user.type(screen.getByLabelText("Password"), " Strong!Pass1 ");
    await user.click(screen.getByRole("button", { name: "Create account" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "No conversations yet" })).toBeInTheDocument();
    });

    const requestInit = fetchMock.mock.calls[0]?.[1] as RequestInit | undefined;
    const sentBody = JSON.parse(String(requestInit?.body));
    expect(sentBody).toEqual({
      display_name: "Alex  Rivera",
      username: "Alex_Rivera",
      email: "Alex@Example.com",
      password: " Strong!Pass1 ",
    });

    expect(useAuthStore.getState().status).toBe("authenticated");
    expect(useAuthStore.getState().accessToken).toBe("access-jwt-register");
    expect(localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)).toBe("refresh-token-register");
    expect(
      screen.getByText("Alex  Rivera", { normalizer: (text) => text }),
    ).toBeInTheDocument();
    expect(screen.getByText("@Alex_Rivera")).toBeInTheDocument();
  });

  it("shows simultaneous accessible inline errors for invalid and reserved fields without calling API", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    renderWithProviders("/register");

    const displayNameInput = screen.getByLabelText("Display name");
    const usernameInput = screen.getByLabelText("Username");
    const emailInput = screen.getByLabelText("Email address");
    const passwordInput = screen.getByLabelText("Password");

    await user.type(displayNameInput, "   ");
    await user.type(usernameInput, "Admin");
    await user.type(emailInput, "not-an-email");
    await user.type(passwordInput, "short ");
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(fetchMock).not.toHaveBeenCalled();

    expect(displayNameInput).toHaveAttribute("aria-invalid", "true");
    expect(usernameInput).toHaveAttribute("aria-invalid", "true");
    expect(emailInput).toHaveAttribute("aria-invalid", "true");
    expect(passwordInput).toHaveAttribute("aria-invalid", "true");

    for (const input of [displayNameInput, usernameInput, emailInput, passwordInput]) {
      const describedBy = input.getAttribute("aria-describedby");
      expect(describedBy).toBeTruthy();
      expect(document.getElementById(describedBy as string)).toBeInTheDocument();
    }

    expect(screen.getByText("Display name must be between 1 and 50 characters.")).toBeInTheDocument();
    expect(screen.getByText("This username is reserved and cannot be used.")).toBeInTheDocument();
    expect(screen.getByText("Please enter a valid email address.")).toBeInTheDocument();
    expect(screen.getByText("Password must be between 8 and 128 characters long.")).toBeInTheDocument();
    expect(screen.getByText("Password must include at least one uppercase letter (A-Z).")).toBeInTheDocument();
    expect(screen.getByText("Password must include at least one digit (0-9).")).toBeInTheDocument();
    expect(screen.getByText("Password must include at least one visible symbol.")).toBeInTheDocument();
  });

  it("displays server duplicate conflict field errors inline (409 account_conflict)", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          error: {
            code: "account_conflict",
            message: "The username and email address are already in use.",
            field_errors: {
              username: ["This username is already taken."],
              email: ["This email address is already registered."],
            },
          },
        }),
        { status: 409, headers: { "Content-Type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    renderWithProviders("/register");

    await user.type(screen.getByLabelText("Display name"), "Alex Rivera");
    await user.type(screen.getByLabelText("Username"), "Alex_Rivera");
    await user.type(screen.getByLabelText("Email address"), "Alex@Example.com");
    await user.type(screen.getByLabelText("Password"), "Strong!Pass1");
    await user.click(screen.getByRole("button", { name: "Create account" }));

    await waitFor(() => {
      expect(screen.getByText("This username is already taken.")).toBeInTheDocument();
      expect(screen.getByText("This email address is already registered.")).toBeInTheDocument();
    });

    expect(screen.getByLabelText("Username")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Email address")).toHaveAttribute("aria-invalid", "true");
  });

  it("toggles password visibility and links to /login", async () => {
    const user = userEvent.setup();
    renderWithProviders("/register");

    const passwordInput = screen.getByLabelText("Password");
    expect(passwordInput).toHaveAttribute("type", "password");

    await user.click(screen.getByRole("button", { name: "Show password" }));
    expect(passwordInput).toHaveAttribute("type", "text");

    await user.click(screen.getByRole("button", { name: "Hide password" }));
    expect(passwordInput).toHaveAttribute("type", "password");

    const loginLink = screen.getByRole("link", { name: "Sign in" });
    expect(loginLink).toHaveAttribute("href", "/login");
  });
});

describe("HomePage", () => {
  it("renders minimal authenticated landing view with identity, empty state, settings link, and sign-out control", () => {
    useAuthStore.getState().setSession(SAMPLE_SESSION);
    renderWithProviders("/");

    expect(
      screen.getByText("Alex  Rivera", { normalizer: (text) => text }),
    ).toBeInTheDocument();
    expect(screen.getByText("@Alex_Rivera")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "No conversations yet" })).toBeInTheDocument();

    const settingsLink = screen.getByRole("link", { name: "Account settings" });
    expect(settingsLink).toHaveAttribute("href", "/settings");

    expect(screen.getByRole("button", { name: "Sign out" })).toBeInTheDocument();
  });
});
