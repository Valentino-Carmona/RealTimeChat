import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthBootstrap } from "@/app/App";
import { AuthGuard, GuestOnlyGuard } from "@/app/guards";
import { HomePage } from "@/features/accounts/pages/HomePage";
import { LoginPage } from "@/features/accounts/pages/LoginPage";
import { RegisterPage } from "@/features/accounts/pages/RegisterPage";
import type { AuthSessionResponse, UserProfile } from "@/features/accounts/types";
import { REFRESH_TOKEN_STORAGE_KEY, useAuthStore } from "@/lib/auth-store";

const SAMPLE_USER: UserProfile = {
  id: "550e8400-e29b-41d4-a716-446655440000",
  display_name: "Alex Rivera",
  username: "Alex_Rivera",
  email: "Alex@Example.com",
  created_at: "2026-12-23T12:00:00Z",
  updated_at: "2026-12-23T12:00:00Z",
};

const SAMPLE_SESSION: AuthSessionResponse = {
  access_token: "access-jwt-login",
  refresh_token: "refresh-token-login",
  token_type: "bearer",
  expires_in: 900,
  user: SAMPLE_USER,
};

function renderAppRoutes(initialEntry: string | { pathname: string; state?: unknown }) {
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
          <Route element={<GuestOnlyGuard />}>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
          </Route>
          <Route path="/forgot-password" element={<h1>Forgot password destination</h1>} />
          <Route element={<AuthGuard />}>
            <Route path="/" element={<HomePage />} />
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
  useAuthStore.getState().setStatus("unauthenticated");
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("LoginPage", () => {
  it("submits trimmed identifier and untrimmed password, persists session, and navigates to /", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(SAMPLE_SESSION), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    renderAppRoutes("/login");

    await user.type(screen.getByLabelText("Username or email"), "  aLeX_rIvErA  ");
    await user.type(screen.getByLabelText("Password"), " Strong!Pass1 ");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "No conversations yet" })).toBeInTheDocument();
    });

    const requestInit = fetchMock.mock.calls[0]?.[1] as RequestInit | undefined;
    expect(JSON.parse(String(requestInit?.body))).toEqual({
      identifier: "aLeX_rIvErA",
      password: " Strong!Pass1 ",
    });

    expect(useAuthStore.getState().status).toBe("authenticated");
    expect(useAuthStore.getState().accessToken).toBe("access-jwt-login");
    expect(localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)).toBe("refresh-token-login");
  });

  it("prevents submission and shows accessible prompt when identifier or password is blank", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    renderAppRoutes("/login");

    const identifierInput = screen.getByLabelText("Username or email");
    const passwordInput = screen.getByLabelText("Password");

    await user.type(identifierInput, "   ");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(fetchMock).not.toHaveBeenCalled();
    expect(identifierInput).toHaveAttribute("aria-invalid", "true");
    expect(passwordInput).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Please enter your username or email address.")).toBeInTheDocument();
    expect(screen.getByText("Please enter your password.")).toBeInTheDocument();
    expect(
      screen.getByText("Please enter both your username or email address and your password."),
    ).toBeInTheDocument();

    for (const input of [identifierInput, passwordInput]) {
      const describedBy = input.getAttribute("aria-describedby");
      expect(describedBy).toBeTruthy();
      expect(document.getElementById(describedBy as string)).toBeInTheDocument();
    }
  });

  it("shows neutral invalid-credentials banner on 401 and allows whitespace-only password submission", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          error: {
            code: "invalid_credentials",
            message: "Invalid username, email, or password.",
            field_errors: {},
          },
        }),
        { status: 401, headers: { "Content-Type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    renderAppRoutes("/login");

    await user.type(screen.getByLabelText("Username or email"), "alex_rivera");
    await user.type(screen.getByLabelText("Password"), "   ");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Invalid username, email, or password.",
      );
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("shows post-reset confirmation banner when arriving from completed password reset", () => {
    renderAppRoutes({
      pathname: "/login",
      state: { passwordResetSuccess: true },
    });

    expect(
      screen.getByText("Your password has been updated. Please sign in with your new password."),
    ).toBeInTheDocument();
  });

  it("toggles password visibility and renders links to /forgot-password and /register", async () => {
    const user = userEvent.setup();
    renderAppRoutes("/login");

    const passwordInput = screen.getByLabelText("Password");
    expect(passwordInput).toHaveAttribute("type", "password");

    await user.click(screen.getByRole("button", { name: "Show password" }));
    expect(passwordInput).toHaveAttribute("type", "text");

    await user.click(screen.getByRole("button", { name: "Hide password" }));
    expect(passwordInput).toHaveAttribute("type", "password");

    expect(screen.getByRole("link", { name: "Forgot password?" })).toHaveAttribute(
      "href",
      "/forgot-password",
    );
    expect(screen.getByRole("link", { name: "Create an account" })).toHaveAttribute(
      "href",
      "/register",
    );
  });
});

describe("GuestOnlyGuard and AuthGuard", () => {
  it("redirects signed-in users from /login and /register to /", () => {
    useAuthStore.getState().setSession(SAMPLE_SESSION);

    renderAppRoutes("/login");
    expect(screen.getByRole("heading", { name: "No conversations yet" })).toBeInTheDocument();
    cleanup();

    renderAppRoutes("/register");
    expect(screen.getByRole("heading", { name: "No conversations yet" })).toBeInTheDocument();
  });

  it("redirects unauthenticated users from / to /login without rendering private data", () => {
    useAuthStore.getState().setStatus("unauthenticated");
    renderAppRoutes("/");

    expect(screen.getByRole("heading", { name: "Sign in to RealTimeChat" })).toBeInTheDocument();
    expect(screen.queryByText("No conversations yet")).not.toBeInTheDocument();
    expect(screen.queryByText("Alex Rivera")).not.toBeInTheDocument();
  });
});

describe("AuthBootstrap", () => {
  it("marks unauthenticated immediately without calling fetch when no refresh token is stored", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    useAuthStore.getState().reset();

    render(
      <AuthBootstrap>
        <p>App ready</p>
      </AuthBootstrap>,
    );

    await waitFor(() => {
      expect(useAuthStore.getState().status).toBe("unauthenticated");
    });
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.getByText("App ready")).toBeInTheDocument();
  });

  it("hydrates session via refresh endpoint when refresh token exists in localStorage", async () => {
    localStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, "stored-refresh-token");
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(SAMPLE_SESSION), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    useAuthStore.getState().reset();

    render(
      <AuthBootstrap>
        <p>App ready</p>
      </AuthBootstrap>,
    );

    await waitFor(() => {
      expect(useAuthStore.getState().status).toBe("authenticated");
    });

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(useAuthStore.getState().accessToken).toBe("access-jwt-login");
    expect(useAuthStore.getState().user).toEqual(SAMPLE_USER);
    expect(localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)).toBe("refresh-token-login");
  });

  it("clears stored refresh token and marks unauthenticated when refresh returns 401", async () => {
    localStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, "expired-refresh-token");
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          error: {
            code: "session_invalid",
            message: "Your session has ended. Please sign in again.",
            field_errors: {},
          },
        }),
        { status: 401, headers: { "Content-Type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    useAuthStore.getState().reset();

    render(
      <AuthBootstrap>
        <p>App ready</p>
      </AuthBootstrap>,
    );

    await waitFor(() => {
      expect(useAuthStore.getState().status).toBe("unauthenticated");
    });

    expect(localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)).toBeNull();
    expect(useAuthStore.getState().accessToken).toBeNull();
    expect(useAuthStore.getState().user).toBeNull();
  });

  it("fails closed to unauthenticated on network error without wiping stored refresh token", async () => {
    localStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, "persisted-refresh-token");
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    vi.stubGlobal("fetch", fetchMock);
    useAuthStore.getState().reset();

    render(
      <AuthBootstrap>
        <p>App ready</p>
      </AuthBootstrap>,
    );

    await waitFor(() => {
      expect(useAuthStore.getState().status).toBe("unauthenticated");
    });

    expect(localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)).toBe("persisted-refresh-token");
    expect(useAuthStore.getState().accessToken).toBeNull();
    expect(useAuthStore.getState().user).toBeNull();
  });
});
