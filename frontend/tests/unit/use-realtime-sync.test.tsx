import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook } from "@testing-library/react";
import * as React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useRealtimeSync } from "@/features/realtime/use-realtime-sync";
import * as apiClient from "@/lib/api-client";
import { useAuthStore } from "@/lib/auth-store";

class FakeWebSocket {
  static instances: FakeWebSocket[] = [];
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static readonly CLOSING = 2;
  static readonly CLOSED = 3;

  readonly url: string;
  readyState = FakeWebSocket.CONNECTING;
  sent: string[] = [];
  closeCalls: Array<{ code?: number; reason?: string }> = [];
  onopen: ((event: Event) => void) | null = null;
  onmessage: ((event: MessageEvent<string>) => void) | null = null;
  onclose: ((event: CloseEvent) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;

  constructor(url: string) {
    this.url = url;
    FakeWebSocket.instances.push(this);
  }

  send(data: string): void {
    this.sent.push(data);
  }

  close(code?: number, reason?: string): void {
    this.closeCalls.push({ code, reason });
    this.readyState = FakeWebSocket.CLOSED;
  }

  simulateOpen(): void {
    this.readyState = FakeWebSocket.OPEN;
    this.onopen?.(new Event("open"));
  }

  simulateMessage(payload: unknown): void {
    this.onmessage?.(new MessageEvent("message", { data: JSON.stringify(payload) }));
  }

  simulateClose(code: number): void {
    this.readyState = FakeWebSocket.CLOSED;
    this.onclose?.({ code } as CloseEvent);
  }
}

async function flushMicrotasks(): Promise<void> {
  await Promise.resolve();
  await Promise.resolve();
  await Promise.resolve();
}

describe("useRealtimeSync", () => {
  const originalWebSocket = globalThis.WebSocket;

  beforeEach(() => {
    vi.useFakeTimers();
    FakeWebSocket.instances = [];
    vi.stubGlobal("WebSocket", FakeWebSocket);
    vi.spyOn(Math, "random").mockReturnValue(0.5);
    useAuthStore.setState({
      status: "authenticated",
      accessToken: "super-secret-access-jwt",
      user: {
        id: "user-1",
        display_name: "Alice",
        username: "alice",
        email: "alice@example.com",
        created_at: "2026-12-26T00:00:00Z",
        updated_at: "2026-12-26T00:00:00Z",
      },
    });
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
    vi.stubGlobal("WebSocket", originalWebSocket);
    useAuthStore.getState().reset();
  });

  function createWrapper(queryClient: QueryClient) {
    return function Wrapper({ children }: { children: React.ReactNode }) {
      return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
    };
  }

  it("fetches a ws-ticket without leaking JWT in URL, sends 30s ping, and closes 1000 on unmount", async () => {
    const apiSpy = vi.spyOn(apiClient, "apiRequest").mockResolvedValue({
      ticket: "opaque-ticket-123",
      expires_in: 30,
    });
    const queryClient = new QueryClient();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { unmount } = renderHook(
      () => useRealtimeSync({ activeConversationId: "conv-1" }),
      { wrapper: createWrapper(queryClient) },
    );

    await flushMicrotasks();
    expect(apiSpy).toHaveBeenCalledWith("/api/v1/auth/ws-ticket", {
      method: "POST",
      skipRefresh: true,
    });
    expect(FakeWebSocket.instances).toHaveLength(1);
    const ws = FakeWebSocket.instances[0]!;
    expect(ws.url).toContain("/api/v1/ws?ticket=opaque-ticket-123");
    expect(ws.url).not.toContain("super-secret-access-jwt");

    ws.simulateOpen();
    ws.simulateMessage({
      v: 1,
      type: "connected",
      event_id: "e1",
      occurred_at: "2026-12-26T12:00:00Z",
      payload: { server_time: "2026-12-26T12:00:00Z" },
    });
    // Initial connect must not trigger redundant refetch.
    expect(invalidateSpy).not.toHaveBeenCalled();

    // Heartbeat every 30s.
    await vi.advanceTimersByTimeAsync(30_000);
    expect(ws.sent).toEqual([JSON.stringify({ v: 1, type: "ping" })]);

    unmount();
    expect(ws.closeCalls[0]?.code).toBe(1000);
  });

  it("reconnects with bounded backoff and quietly refetches conversations and active messages", async () => {
    vi.spyOn(apiClient, "apiRequest")
      .mockResolvedValueOnce({ ticket: "t1", expires_in: 30 })
      .mockResolvedValueOnce({ ticket: "t2", expires_in: 30 });
    const queryClient = new QueryClient();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    renderHook(() => useRealtimeSync({ activeConversationId: "conv-42" }), {
      wrapper: createWrapper(queryClient),
    });

    await flushMicrotasks();
    const ws1 = FakeWebSocket.instances[0]!;
    ws1.simulateOpen();
    ws1.simulateMessage({
      v: 1,
      type: "connected",
      event_id: "e1",
      occurred_at: "2026-12-26T12:00:00Z",
      payload: { server_time: "2026-12-26T12:00:00Z" },
    });

    ws1.simulateClose(1006);
    await vi.advanceTimersByTimeAsync(500);
    await flushMicrotasks();

    expect(FakeWebSocket.instances).toHaveLength(2);
    const ws2 = FakeWebSocket.instances[1]!;
    expect(ws2.url).toContain("ticket=t2");
    ws2.simulateOpen();
    ws2.simulateMessage({
      v: 1,
      type: "connected",
      event_id: "e2",
      occurred_at: "2026-12-26T12:00:02Z",
      payload: { server_time: "2026-12-26T12:00:02Z" },
    });

    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["conversations"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["messages", "conv-42"] });
  });

  it("handles 4401 with single-flight refresh and stops reconnecting when refresh fails or origin rejected (4403)", async () => {
    const refreshSpy = vi
      .spyOn(apiClient, "refreshSessionSingleFlight")
      .mockResolvedValueOnce(false);
    vi.spyOn(apiClient, "apiRequest").mockResolvedValue({ ticket: "t1", expires_in: 30 });
    const queryClient = new QueryClient();

    const { unmount } = renderHook(() => useRealtimeSync({ activeConversationId: null }), {
      wrapper: createWrapper(queryClient),
    });

    await flushMicrotasks();
    const ws1 = FakeWebSocket.instances[0]!;
    ws1.simulateClose(4401);
    await flushMicrotasks();

    expect(refreshSpy).toHaveBeenCalledTimes(1);
    expect(useAuthStore.getState().status).toBe("unauthenticated");
    await vi.advanceTimersByTimeAsync(30_000);
    expect(FakeWebSocket.instances).toHaveLength(1);
    unmount();

    // 4403 stops reconnecting immediately without refreshing.
    FakeWebSocket.instances = [];
    refreshSpy.mockClear();
    useAuthStore.setState({ status: "authenticated", accessToken: "tok2" });
    renderHook(() => useRealtimeSync({ activeConversationId: null }), {
      wrapper: createWrapper(queryClient),
    });
    await flushMicrotasks();
    const ws2 = FakeWebSocket.instances[0]!;
    ws2.simulateClose(4403);
    await vi.advanceTimersByTimeAsync(30_000);
    expect(refreshSpy).not.toHaveBeenCalled();
    expect(FakeWebSocket.instances).toHaveLength(1);
  });
});
