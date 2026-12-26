import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthGuard } from "@/app/guards";
import { CURRENT_USER_QUERY_KEY } from "@/features/accounts/api";
import { useDraftStore } from "@/features/messaging/draft-store";
import { HomePage } from "@/features/accounts/pages/HomePage";
import { LoginPage } from "@/features/accounts/pages/LoginPage";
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
  access_token: "access-jwt-logout",
  refresh_token: "refresh-token-logout",
  token_type: "bearer",
  expires_in: 900,
  user: SAMPLE_USER,
};

class MockBroadcastChannel {
  static instances: MockBroadcastChannel[] = [];
  readonly name: string;
  onmessage: ((event: MessageEvent) => void) | null = null;
  private listeners = new Set<(event: MessageEvent) => void>();

  constructor(name: string) {
    this.name = name;
    MockBroadcastChannel.instances.push(this);
  }

  postMessage(data: unknown): void {
    for (const instance of MockBroadcastChannel.instances) {
      if (instance !== this && instance.name === this.name) {
        const event = { data } as MessageEvent;
        instance.onmessage?.(event);
        for (const listener of instance.listeners) {
          listener(event);
        }
      }
    }
  }

  addEventListener(type: string, listener: (event: MessageEvent) => void): void {
    if (type === "message") {
      this.listeners.add(listener);
    }
  }

  removeEventListener(type: string, listener: (event: MessageEvent) => void): void {
    if (type === "message") {
      this.listeners.delete(listener);
    }
  }

  close(): void {
    MockBroadcastChannel.instances = MockBroadcastChannel.instances.filter((i) => i !== this);
  }
}

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="current-path">{location.pathname}</div>;
}

function renderProtectedApp(initialEntry = "/") {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  queryClient.setQueryData(CURRENT_USER_QUERY_KEY, SAMPLE_USER);

  const view = render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <LocationProbe />
        <Routes>
          <Route path="/login" element={<LoginPage />} />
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
  MockBroadcastChannel.instances = [];
  vi.stubGlobal("BroadcastChannel", MockBroadcastChannel);
  useAuthStore.getState().reset();
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Sign-out flow", () => {
  it("calls logout endpoint, wipes localStorage and Zustand, clears query cache, broadcasts signed_out, and redirects to /login", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);

    const peerChannel = new MockBroadcastChannel(AUTH_BROADCAST_CHANNEL_NAME);
    const peerListener = vi.fn();
    peerChannel.addEventListener("message", peerListener);

    useAuthStore.getState().setSession(SAMPLE_SESSION);
    useDraftStore.getState().setDraft("conv-1", "Unsent logout draft");
    const { queryClient } = renderProtectedApp("/");
    const clearSpy = vi.spyOn(queryClient, "clear");

    expect(screen.getByText("Alex Rivera")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Sign out" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Sign in to RealTimeChat" })).toBeInTheDocument();
    });

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain("/api/v1/auth/logout");
    expect(init.method).toBe("POST");
    const headers = new Headers(init.headers);
    expect(headers.get("Authorization")).toBe("Bearer access-jwt-logout");
    expect(JSON.parse(String(init.body))).toEqual({ refresh_token: "refresh-token-logout" });

    expect(localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)).toBeNull();
    expect(useAuthStore.getState().status).toBe("unauthenticated");
    expect(useAuthStore.getState().accessToken).toBeNull();
    expect(useAuthStore.getState().user).toBeNull();
    expect(useDraftStore.getState().getDraft("conv-1")).toBe("");
    expect(clearSpy).toHaveBeenCalledTimes(1);
    expect(queryClient.getQueryData(CURRENT_USER_QUERY_KEY)).toBeUndefined();
    expect(peerListener).toHaveBeenCalledWith(
      expect.objectContaining({ data: { type: "signed_out" } }),
    );
    expect(screen.getByTestId("current-path")).toHaveTextContent("/login");
    expect(screen.queryByText("Alex Rivera")).not.toBeInTheDocument();

    peerChannel.close();
  });

  it("completes local cleanup, broadcast, and redirect even if the logout request fails without attempting refresh", async () => {
    const user = userEvent.setup();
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

    const peerChannel = new MockBroadcastChannel(AUTH_BROADCAST_CHANNEL_NAME);
    const peerListener = vi.fn();
    peerChannel.addEventListener("message", peerListener);

    useAuthStore.getState().setSession(SAMPLE_SESSION);
    const { queryClient } = renderProtectedApp("/");
    const clearSpy = vi.spyOn(queryClient, "clear");

    await user.click(screen.getByRole("button", { name: "Sign out" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Sign in to RealTimeChat" })).toBeInTheDocument();
    });

    // Must not call /api/v1/auth/refresh during sign-out.
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)).toBeNull();
    expect(useAuthStore.getState().status).toBe("unauthenticated");
    expect(useAuthStore.getState().accessToken).toBeNull();
    expect(useAuthStore.getState().user).toBeNull();
    expect(clearSpy).toHaveBeenCalledTimes(1);
    expect(peerListener).toHaveBeenCalledWith(
      expect.objectContaining({ data: { type: "signed_out" } }),
    );

    peerChannel.close();
  });
});

describe("AuthGuard and pageshow bfcache protection", () => {
  it("renders zero private data while loading or unauthenticated", () => {
    useAuthStore.getState().reset();
    renderProtectedApp("/");

    expect(screen.getByRole("status")).toHaveTextContent("Checking your session...");
    expect(screen.queryByText("Alex Rivera")).not.toBeInTheDocument();
    expect(screen.queryByText("No conversations yet")).not.toBeInTheDocument();
    cleanup();

    useAuthStore.getState().setStatus("unauthenticated");
    renderProtectedApp("/");

    expect(screen.getByRole("heading", { name: "Sign in to RealTimeChat" })).toBeInTheDocument();
    expect(screen.queryByText("Alex Rivera")).not.toBeInTheDocument();
    expect(screen.queryByText("No conversations yet")).not.toBeInTheDocument();
  });

  it("clears state and redirects to /login on pageshow persisted=true when refresh token is gone", async () => {
    useAuthStore.getState().setSession(SAMPLE_SESSION);
    const { queryClient } = renderProtectedApp("/");
    const clearSpy = vi.spyOn(queryClient, "clear");

    expect(screen.getByText("Alex Rivera")).toBeInTheDocument();

    // Simulate another session removing the refresh token while page sits in bfcache.
    localStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY);
    act(() => {
      const event = new Event("pageshow") as PageTransitionEvent;
      Object.defineProperty(event, "persisted", { value: true });
      window.dispatchEvent(event);
    });

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Sign in to RealTimeChat" })).toBeInTheDocument();
    });

    expect(useAuthStore.getState().status).toBe("unauthenticated");
    expect(useAuthStore.getState().accessToken).toBeNull();
    expect(useAuthStore.getState().user).toBeNull();
    expect(clearSpy).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("Alex Rivera")).not.toBeInTheDocument();
  });

  it("stays on protected route when pageshow persisted=true and session remains valid", () => {
    useAuthStore.getState().setSession(SAMPLE_SESSION);
    renderProtectedApp("/");

    act(() => {
      const event = new Event("pageshow") as PageTransitionEvent;
      Object.defineProperty(event, "persisted", { value: true });
      window.dispatchEvent(event);
    });

    expect(screen.getByRole("heading", { name: "No conversations yet" })).toBeInTheDocument();
    expect(useAuthStore.getState().status).toBe("authenticated");
  });

  it("ignores pageshow when persisted=false", () => {
    useAuthStore.getState().setSession(SAMPLE_SESSION);
    renderProtectedApp("/");

    localStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY);
    act(() => {
      const event = new Event("pageshow") as PageTransitionEvent;
      Object.defineProperty(event, "persisted", { value: false });
      window.dispatchEvent(event);
    });

    expect(screen.getByRole("heading", { name: "No conversations yet" })).toBeInTheDocument();
  });
});
