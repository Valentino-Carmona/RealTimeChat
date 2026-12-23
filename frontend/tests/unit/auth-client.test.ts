import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiRequest, refreshSessionSingleFlight } from "@/lib/api-client";
import {
  REFRESH_TOKEN_STORAGE_KEY,
  clearAuthSession,
  subscribeAuthSync,
  useAuthStore,
} from "@/lib/auth-store";
import type { AuthSessionResponse, UserProfile } from "@/features/accounts/types";

const SAMPLE_USER: UserProfile = {
  id: "550e8400-e29b-41d4-a716-446655440000",
  display_name: "Alex Rivera",
  username: "Alex_Rivera",
  email: "Alex@Example.com",
  created_at: "2026-12-23T12:00:00Z",
  updated_at: "2026-12-23T12:00:00Z",
};

const SAMPLE_SESSION: AuthSessionResponse = {
  access_token: "access-jwt-1",
  refresh_token: "refresh-token-1",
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

beforeEach(() => {
  localStorage.clear();
  MockBroadcastChannel.instances = [];
  vi.stubGlobal("BroadcastChannel", MockBroadcastChannel);
  useAuthStore.getState().reset();
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("auth-store", () => {
  it("stores access token in memory only and persists refresh token in localStorage", () => {
    useAuthStore.getState().setSession(SAMPLE_SESSION);

    expect(useAuthStore.getState().accessToken).toBe("access-jwt-1");
    expect(useAuthStore.getState().user).toEqual(SAMPLE_USER);
    expect(useAuthStore.getState().status).toBe("authenticated");
    expect(localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)).toBe("refresh-token-1");

    // Ensure access JWT is never written to localStorage or sessionStorage
    const allStorageValues = [
      ...Object.values(localStorage),
      ...Object.values(sessionStorage),
    ].join(" ");
    expect(allStorageValues).not.toContain("access-jwt-1");
  });

  it("clears memory and localStorage on sign-out and notifies listeners via BroadcastChannel", () => {
    const onSignedOut = vi.fn();
    const cleanup = subscribeAuthSync({ onSignedOut });

    useAuthStore.getState().setSession(SAMPLE_SESSION);
    clearAuthSession({ broadcast: true });

    expect(useAuthStore.getState().accessToken).toBeNull();
    expect(useAuthStore.getState().user).toBeNull();
    expect(useAuthStore.getState().status).toBe("unauthenticated");
    expect(localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)).toBeNull();
    expect(onSignedOut).toHaveBeenCalledTimes(1);

    // Simulate another tab posting signed_out over BroadcastChannel
    const peerChannel = new MockBroadcastChannel("rtc_auth");
    peerChannel.postMessage({ type: "signed_out" });
    expect(onSignedOut).toHaveBeenCalledTimes(2);

    cleanup();
    peerChannel.close();
  });

  it("syncs sign-out when another tab removes rtc_refresh_token via storage event", () => {
    const onSignedOut = vi.fn();
    const cleanup = subscribeAuthSync({ onSignedOut });
    useAuthStore.getState().setSession(SAMPLE_SESSION);

    window.dispatchEvent(
      new StorageEvent("storage", {
        key: REFRESH_TOKEN_STORAGE_KEY,
        oldValue: "refresh-token-1",
        newValue: null,
      }),
    );

    expect(onSignedOut).toHaveBeenCalledTimes(1);
    expect(useAuthStore.getState().status).toBe("unauthenticated");
    cleanup();
  });
});

describe("api-client", () => {
  it("injects Bearer token on authenticated requests", async () => {
    useAuthStore.getState().setSession(SAMPLE_SESSION);
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(SAMPLE_USER), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const user = await apiRequest<UserProfile>("/api/v1/users/me");
    expect(user).toEqual(SAMPLE_USER);

    const callInit = fetchMock.mock.calls[0]?.[1] as RequestInit | undefined;
    const headers = new Headers(callInit?.headers);
    expect(headers.get("Authorization")).toBe("Bearer access-jwt-1");
  });

  it("serializes refresh via navigator.locks and updates rotated token", async () => {
    localStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, "refresh-token-1");
    const lockRequest = vi.fn(
      async (_name: string, callback: () => Promise<unknown>) => await callback(),
    );
    Object.defineProperty(navigator, "locks", {
      configurable: true,
      value: { request: lockRequest },
    });

    const rotated: AuthSessionResponse = {
      ...SAMPLE_SESSION,
      access_token: "access-jwt-2",
      refresh_token: "refresh-token-2",
    };
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(rotated), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const [r1, r2] = await Promise.all([
      refreshSessionSingleFlight(),
      refreshSessionSingleFlight(),
    ]);

    expect(r1).toBe(true);
    expect(r2).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(lockRequest).toHaveBeenCalled();
    expect(useAuthStore.getState().accessToken).toBe("access-jwt-2");
    expect(localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)).toBe("refresh-token-2");
  });

  it("retries once with latest localStorage token on 409 refresh_in_progress", async () => {
    localStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, "refresh-old");
    const rotated: AuthSessionResponse = {
      ...SAMPLE_SESSION,
      access_token: "access-jwt-fresh",
      refresh_token: "refresh-new",
    };
    const fetchMock = vi
      .fn()
      .mockImplementationOnce(async () => {
        // Simulate winning tab storing the rotated token right before 409 returns
        localStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, "refresh-winner");
        return new Response(
          JSON.stringify({
            error: {
              code: "refresh_in_progress",
              message: "Session refresh already in progress. Please retry.",
              field_errors: {},
            },
          }),
          { status: 409, headers: { "Content-Type": "application/json" } },
        );
      })
      .mockResolvedValueOnce(
        new Response(JSON.stringify(rotated), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );
    vi.stubGlobal("fetch", fetchMock);

    const ok = await refreshSessionSingleFlight();
    expect(ok).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const secondBody = JSON.parse(String(fetchMock.mock.calls[1]?.[1]?.body));
    expect(secondBody.refresh_token).toBe("refresh-winner");
    expect(useAuthStore.getState().accessToken).toBe("access-jwt-fresh");
  });

  it("clears auth state and throws ApiError when refresh returns 401", async () => {
    useAuthStore.getState().setSession(SAMPLE_SESSION);
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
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
      )
      .mockResolvedValueOnce(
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

    await expect(apiRequest<UserProfile>("/api/v1/users/me")).rejects.toBeInstanceOf(ApiError);
    expect(useAuthStore.getState().status).toBe("unauthenticated");
    expect(localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)).toBeNull();
  });
});
