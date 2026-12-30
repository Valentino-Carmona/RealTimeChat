import { useQueryClient } from "@tanstack/react-query";
import * as React from "react";
import { BLOCKS_QUERY_KEY } from "@/features/blocking/api";
import { CONVERSATIONS_QUERY_KEY, GROUP_DETAIL_QUERY_KEY } from "@/features/conversations/api";
import { getMessagesQueryKey } from "@/features/messaging/api";
import {
  applyRealtimeServerEvent,
  parseRealtimeServerEvent,
} from "@/features/realtime/event-handlers";
import { usePresenceTypingStore } from "@/features/realtime/presence-typing-store";
import type { PingClientFrame, RealtimeClientFrame } from "@/features/realtime/types";
import { ApiError, apiRequest, refreshSessionSingleFlight } from "@/lib/api-client";
import { clearAuthSession, useAuthStore } from "@/lib/auth-store";

interface WsTicketResponse {
  ticket: string;
  expires_in: number;
}

const HEARTBEAT_INTERVAL_MS = 30_000;
const BASE_RECONNECT_DELAY_MS = 500;
const MAX_RECONNECT_DELAY_MS = 15_000;
const WS_CLOSE_NORMAL = 1000;
const WS_CLOSE_UNAUTHORIZED = 4401;
const WS_CLOSE_ORIGIN_NOT_ALLOWED = 4403;

function buildWebSocketUrl(ticket: string): string {
  const apiBase = (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000").replace(
    /\/+$/,
    "",
  );
  const wsBase = apiBase.replace(/^https:\/\//i, "wss://").replace(/^http:\/\//i, "ws://");
  return `${wsBase}/api/v1/ws?ticket=${encodeURIComponent(ticket)}`;
}

function computeReconnectDelayMs(attempt: number): number {
  const exponential = Math.min(MAX_RECONNECT_DELAY_MS, BASE_RECONNECT_DELAY_MS * 2 ** attempt);
  const jitterFactor = 0.8 + Math.random() * 0.4;
  return Math.round(exponential * jitterFactor);
}

export interface UseRealtimeSyncOptions {
  activeConversationId: string | null;
  enabled?: boolean;
}

export function useRealtimeSync({
  activeConversationId,
  enabled = true,
}: UseRealtimeSyncOptions): void {
  const queryClient = useQueryClient();
  const authStatus = useAuthStore((state) => state.status);
  const activeConversationIdRef = React.useRef(activeConversationId);

  React.useEffect(() => {
    activeConversationIdRef.current = activeConversationId;
  }, [activeConversationId]);

  React.useEffect(() => {
    if (!enabled || authStatus !== "authenticated") {
      return;
    }

    let stopped = false;
    let currentSocket: WebSocket | null = null;
    let heartbeatTimer: ReturnType<typeof setInterval> | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let reconnectAttempt = 0;
    let hasConnectedOnce = false;
    let handledUnauthorizedOnce = false;

    const clearHeartbeat = (): void => {
      if (heartbeatTimer !== null) {
        clearInterval(heartbeatTimer);
        heartbeatTimer = null;
      }
    };

    const clearReconnectTimer = (): void => {
      if (reconnectTimer !== null) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }
    };

    const scheduleReconnect = (delayMs?: number): void => {
      if (stopped) {
        return;
      }
      clearReconnectTimer();
      const waitMs = delayMs ?? computeReconnectDelayMs(reconnectAttempt);
      reconnectAttempt += 1;
      reconnectTimer = setTimeout(() => {
        reconnectTimer = null;
        void connect();
      }, waitMs);
    };

    const handleUnauthorized = (): void => {
      if (handledUnauthorizedOnce) {
        clearAuthSession({ broadcast: false });
        stopped = true;
        return;
      }
      handledUnauthorizedOnce = true;
      void refreshSessionSingleFlight().then((refreshed) => {
        if (stopped) {
          return;
        }
        if (refreshed) {
          reconnectAttempt = 0;
          void connect();
        } else {
          clearAuthSession({ broadcast: false });
          stopped = true;
        }
      });
    };

    const connect = async (): Promise<void> => {
      if (stopped) {
        return;
      }

      let ticket: string;
      try {
        const response = await apiRequest<WsTicketResponse>("/api/v1/auth/ws-ticket", {
          method: "POST",
          skipRefresh: true,
        });
        ticket = response.ticket;
      } catch (error) {
        if (stopped) {
          return;
        }
        if (error instanceof ApiError && error.status === 401) {
          handleUnauthorized();
          return;
        }
        scheduleReconnect();
        return;
      }

      if (stopped) {
        return;
      }

      const socket = new WebSocket(buildWebSocketUrl(ticket));
      currentSocket = socket;

      socket.onopen = () => {
        if (stopped || currentSocket !== socket) {
          return;
        }
        usePresenceTypingStore.getState().setWsFrameSender((frame: RealtimeClientFrame) => {
          if (currentSocket !== socket || socket.readyState !== WebSocket.OPEN) {
            return false;
          }
          socket.send(JSON.stringify(frame));
          return true;
        });
        clearHeartbeat();
        heartbeatTimer = setInterval(() => {
          if (socket.readyState === WebSocket.OPEN) {
            const ping: PingClientFrame = { v: 1, type: "ping" };
            socket.send(JSON.stringify(ping));
          }
        }, HEARTBEAT_INTERVAL_MS);
      };

      socket.onmessage = (messageEvent: MessageEvent<unknown>) => {
        if (stopped || currentSocket !== socket || typeof messageEvent.data !== "string") {
          return;
        }
        const parsed = parseRealtimeServerEvent(messageEvent.data);
        if (!parsed) {
          return;
        }
        if (parsed.type === "connected") {
          reconnectAttempt = 0;
          handledUnauthorizedOnce = false;
          if (hasConnectedOnce) {
            const presenceStore = usePresenceTypingStore.getState();
            presenceStore.clearAllTyping();
            presenceStore.clearAllPresence();
            void queryClient.invalidateQueries({ queryKey: CONVERSATIONS_QUERY_KEY });
            void queryClient.invalidateQueries({ queryKey: GROUP_DETAIL_QUERY_KEY });
            void queryClient.invalidateQueries({ queryKey: BLOCKS_QUERY_KEY });
            void queryClient.invalidateQueries({ queryKey: ["message-details"] });
            const activeId = activeConversationIdRef.current;
            if (activeId) {
              void queryClient.invalidateQueries({ queryKey: getMessagesQueryKey(activeId) });
            }
          } else {
            hasConnectedOnce = true;
          }
          return;
        }
        try {
          applyRealtimeServerEvent(queryClient, parsed);
        } catch {
          // Malformed or unexpected server events must not break the active WebSocket loop.
        }
      };

      socket.onclose = (closeEvent: CloseEvent) => {
        clearHeartbeat();
        if (currentSocket === socket) {
          currentSocket = null;
          const presenceStore = usePresenceTypingStore.getState();
          presenceStore.setWsFrameSender(null);
          presenceStore.clearAllTyping();
          presenceStore.clearAllPresence();
        }
        if (stopped) {
          return;
        }
        if (closeEvent.code === WS_CLOSE_ORIGIN_NOT_ALLOWED) {
          stopped = true;
          return;
        }
        if (closeEvent.code === WS_CLOSE_UNAUTHORIZED) {
          handleUnauthorized();
          return;
        }
        scheduleReconnect();
      };

      socket.onerror = () => {
        // Browsers follow error events with close events; reconnect runs in onclose.
      };
    };

    void connect();

    return () => {
      stopped = true;
      clearHeartbeat();
      clearReconnectTimer();
      usePresenceTypingStore.getState().setWsFrameSender(null);
      usePresenceTypingStore.getState().clearAllTyping();
      if (currentSocket) {
        const socketToClose = currentSocket;
        currentSocket = null;
        socketToClose.close(WS_CLOSE_NORMAL, "Client disconnect");
      }
    };
  }, [authStatus, enabled, queryClient]);
}
