import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import React from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ForgotPasswordPage } from "@/features/accounts/pages/ForgotPasswordPage";
import { LoginPage } from "@/features/accounts/pages/LoginPage";
import { ResetPasswordPage } from "@/features/accounts/pages/ResetPasswordPage";
import type { AuthSessionResponse, UserProfile } from "@/features/accounts/types";
import {
  AUTH_BROADCAST_CHANNEL_NAME,
  REFRESH_TOKEN_STORAGE_KEY,
  useAuthStore,
} from "@/lib/auth-store";

const SAMPLE_USER: UserProfile = {
  id: "550e8400-e29b-41d4-a716-446655440000",
  display_name: "Alex Rivera",
  username: "Alex_Rivera",
  email: "Alex@Example.com",
  created_at: "2026-12-23T12:00:00Z",
  updated_at: "2026-12-23T12:00:00Z",
};

const SAMPLE_SESSION: AuthSessionResponse = {
  access_token: "access-jwt-active",
  refresh_token: "refresh-token-active",
  token_type: "bearer",
  expires_in: 900,
  user: SAMPLE_USER,
};

const NEUTRAL_REQUEST_MESSAGE =
  "If an account exists for that email address, we have sent a password recovery link. Please check your inbox.";

const INVALID_LINK_MESSAGE =
  "This password recovery link is invalid or has expired. Please request a new link.";

function renderRecoveryRoutes(
  initialEntry: string,
  options?: { strictMode?: boolean; queryClient?: QueryClient },
) {
  const queryClient =
    options?.queryClient ??
    new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });

  const tree = (
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/" element={<h1>Authenticated app home</h1>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );

  const view = render(options?.strictMode ? <React.StrictMode>{tree}</React.StrictMode> : tree);
  return { queryClient, ...view };
}

beforeEach(() => {
  localStorage.clear();
  window.history.replaceState(null, "", "/");
  useAuthStore.getState().reset();
  useAuthStore.getState().setStatus("unauthenticated");
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("ForgotPasswordPage", () => {
  it("shows inline email format error for empty or malformed email without calling fetch", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    renderRecoveryRoutes("/forgot-password");

    const emailInput = screen.getByLabelText("Email address");
    await user.click(screen.getByRole("button", { name: "Send recovery link" }));

    expect(fetchMock).not.toHaveBeenCalled();
    expect(emailInput).toHaveAttribute("aria-invalid", "true");
    const describedBy = emailInput.getAttribute("aria-describedby");
    expect(describedBy).toBeTruthy();
    expect(document.getElementById(describedBy as string)).toHaveTextContent(
      "Please enter a valid email address.",
    );

    await user.type(emailInput, "not-an-email");
    await user.click(screen.getByRole("button", { name: "Send recovery link" }));

    expect(fetchMock).not.toHaveBeenCalled();
    expect(emailInput).toHaveAttribute("aria-invalid", "true");
  });

  it("displays identical neutral confirmation after submitting a well-formed email", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ message: NEUTRAL_REQUEST_MESSAGE }), {
        status: 202,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    renderRecoveryRoutes("/forgot-password");

    await user.type(screen.getByLabelText("Email address"), "  Alex@Example.com  ");
    await user.click(screen.getByRole("button", { name: "Send recovery link" }));

    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(NEUTRAL_REQUEST_MESSAGE);
    });

    const requestInit = fetchMock.mock.calls[0]?.[1] as RequestInit | undefined;
    expect(JSON.parse(String(requestInit?.body))).toEqual({ email: "Alex@Example.com" });
    expect(screen.getByRole("link", { name: "Back to sign in" })).toHaveAttribute("href", "/login");
  });

  it("remains accessible while signed in and renders Back to app link", () => {
    useAuthStore.getState().setSession(SAMPLE_SESSION);

    renderRecoveryRoutes("/forgot-password");

    expect(screen.getByRole("heading", { name: /reset your password/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to app" })).toHaveAttribute("href", "/");
  });

  it("displays neutral rate-limit error when request returns 429", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          error: {
            code: "rate_limited",
            message: "Too many attempts. Please wait a moment and try again.",
            field_errors: {},
          },
        }),
        { status: 429, headers: { "Content-Type": "application/json", "Retry-After": "60" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    renderRecoveryRoutes("/forgot-password");

    await user.type(screen.getByLabelText("Email address"), "alex@example.com");
    await user.click(screen.getByRole("button", { name: "Send recovery link" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Too many attempts. Please wait a moment and try again.",
      );
    });
  });
});

describe("ResetPasswordPage", () => {
  it("captures ?token= synchronously before replaceState so React 19 StrictMode preserves it", async () => {
    const replaceStateSpy = vi.spyOn(window.history, "replaceState");
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ valid: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    window.history.replaceState(null, "", "/reset-password?token=strict-token-123");
    replaceStateSpy.mockClear();

    renderRecoveryRoutes("/reset-password?token=strict-token-123", { strictMode: true });

    await waitFor(() => {
      expect(screen.getByLabelText("New password")).toBeInTheDocument();
    });

    expect(replaceStateSpy).toHaveBeenCalledWith(null, "", "/reset-password");
    expect(window.location.search).toBe("");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain("/api/v1/auth/password-recovery/validate");
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({ token: "strict-token-123" });
  });

  it("renders invalid/expired screen with Request a new recovery link CTA when token is missing (simulated reload after strip)", () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    renderRecoveryRoutes("/reset-password");

    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.getByText(INVALID_LINK_MESSAGE)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Request a new recovery link" })).toHaveAttribute(
      "href",
      "/forgot-password",
    );
  });

  it("renders invalid/expired screen when validate returns 400", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          error: {
            code: "invalid_or_expired_token",
            message: INVALID_LINK_MESSAGE,
            field_errors: {},
          },
        }),
        { status: 400, headers: { "Content-Type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    renderRecoveryRoutes("/reset-password?token=expired-token");

    await waitFor(() => {
      expect(screen.getByText(INVALID_LINK_MESSAGE)).toBeInTheDocument();
    });
    expect(screen.getByRole("link", { name: "Request a new recovery link" })).toHaveAttribute(
      "href",
      "/forgot-password",
    );
  });

  it("rejects weak or mismatched passwords inline without losing token state", async () => {
    const user = userEvent.setup();
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ valid: true }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            message: "Your password has been updated. Please sign in with your new password.",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    vi.stubGlobal("fetch", fetchMock);

    renderRecoveryRoutes("/reset-password?token=valid-token-456");

    await waitFor(() => {
      expect(screen.getByLabelText("New password")).toBeInTheDocument();
    });

    const newPasswordInput = screen.getByLabelText("New password");
    const confirmPasswordInput = screen.getByLabelText("Confirm new password");

    await user.type(newPasswordInput, "weak ");
    await user.type(confirmPasswordInput, "different");
    await user.click(screen.getByRole("button", { name: "Update password" }));

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(newPasswordInput).toHaveAttribute("aria-invalid", "true");
    expect(confirmPasswordInput).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Passwords do not match.")).toBeInTheDocument();

    // Token state is preserved so a subsequent valid submission succeeds.
    await user.clear(newPasswordInput);
    await user.clear(confirmPasswordInput);
    await user.type(newPasswordInput, "Strong!Pass2");
    await user.type(confirmPasswordInput, "Strong!Pass2");
    await user.click(screen.getByRole("button", { name: "Update password" }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(2);
    });
    const confirmInit = fetchMock.mock.calls[1]?.[1] as RequestInit;
    expect(JSON.parse(String(confirmInit.body))).toEqual({
      token: "valid-token-456",
      new_password: "Strong!Pass2",
      confirm_password: "Strong!Pass2",
    });
  });

  it("clears local auth/cache, broadcasts signed_out, and navigates to /login with success banner on reset success", async () => {
    const user = userEvent.setup();
    const postedMessages: unknown[] = [];

    class FakeBroadcastChannel {
      name: string;
      constructor(name: string) {
        this.name = name;
      }
      postMessage(message: unknown) {
        postedMessages.push({ channel: this.name, message });
      }
      addEventListener() {}
      removeEventListener() {}
      close() {}
    }
    vi.stubGlobal("BroadcastChannel", FakeBroadcastChannel);

    const queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });
    queryClient.setQueryData(["currentUser"], SAMPLE_USER);
    useAuthStore.getState().setSession(SAMPLE_SESSION);

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ valid: true }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            message: "Your password has been updated. Please sign in with your new password.",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    vi.stubGlobal("fetch", fetchMock);

    renderRecoveryRoutes("/reset-password?token=reset-token-789", { queryClient });

    await waitFor(() => {
      expect(screen.getByLabelText("New password")).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText("New password"), " New!Password2 ");
    await user.type(screen.getByLabelText("Confirm new password"), " New!Password2 ");
    await user.click(screen.getByRole("button", { name: "Update password" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Sign in to RealTimeChat" })).toBeInTheDocument();
    });

    expect(
      screen.getByText("Your password has been updated. Please sign in with your new password."),
    ).toBeInTheDocument();
    expect(useAuthStore.getState().status).toBe("unauthenticated");
    expect(useAuthStore.getState().accessToken).toBeNull();
    expect(useAuthStore.getState().user).toBeNull();
    expect(localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)).toBeNull();
    expect(queryClient.getQueryData(["currentUser"])).toBeUndefined();
    expect(postedMessages).toEqual([
      { channel: AUTH_BROADCAST_CHANNEL_NAME, message: { type: "signed_out" } },
    ]);
  });

  it("shows invalid/expired screen when confirm returns 400 invalid_or_expired_token", async () => {
    const user = userEvent.setup();
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ valid: true }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            error: {
              code: "invalid_or_expired_token",
              message: INVALID_LINK_MESSAGE,
              field_errors: {},
            },
          }),
          { status: 400, headers: { "Content-Type": "application/json" } },
        ),
      );
    vi.stubGlobal("fetch", fetchMock);

    renderRecoveryRoutes("/reset-password?token=raced-token");

    await waitFor(() => {
      expect(screen.getByLabelText("New password")).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText("New password"), "Strong!Pass2");
    await user.type(screen.getByLabelText("Confirm new password"), "Strong!Pass2");
    await user.click(screen.getByRole("button", { name: "Update password" }));

    await waitFor(() => {
      expect(screen.getByText(INVALID_LINK_MESSAGE)).toBeInTheDocument();
    });
    expect(screen.getByRole("link", { name: "Request a new recovery link" })).toHaveAttribute(
      "href",
      "/forgot-password",
    );
  });
});
