import { create } from "zustand";
import type { AuthSessionResponse, UserProfile } from "@/features/accounts/types";

export const REFRESH_TOKEN_STORAGE_KEY = "rtc_refresh_token";
export const AUTH_BROADCAST_CHANNEL_NAME = "rtc_auth";

export type AuthStatus = "loading" | "authenticated" | "unauthenticated";

type AuthBroadcastMessage =
  | { type: "signed_out" }
  | { type: "token_rotated"; user?: UserProfile };

interface AuthState {
  status: AuthStatus;
  accessToken: string | null;
  user: UserProfile | null;
  setSession: (session: AuthSessionResponse) => void;
  setUser: (user: UserProfile) => void;
  setStatus: (status: AuthStatus) => void;
  reset: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  status: "loading",
  accessToken: null,
  user: null,
  setSession: (session) => {
    persistRefreshToken(session.refresh_token);
    set({
      status: "authenticated",
      accessToken: session.access_token,
      user: session.user,
    });
  },
  setUser: (user) => set({ user }),
  setStatus: (status) => set({ status }),
  reset: () =>
    set({
      status: "loading",
      accessToken: null,
      user: null,
    }),
}));

export function getStoredRefreshToken(): string | null {
  try {
    return localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function persistRefreshToken(token: string): void {
  try {
    localStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, token);
  } catch {
    // Storage may be unavailable in restricted contexts.
  }
}

export function removeStoredRefreshToken(): void {
  try {
    localStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY);
  } catch {
    // Storage may be unavailable in restricted contexts.
  }
}

function postAuthMessage(message: AuthBroadcastMessage): void {
  if (typeof BroadcastChannel === "undefined") {
    return;
  }
  const channel = new BroadcastChannel(AUTH_BROADCAST_CHANNEL_NAME);
  try {
    channel.postMessage(message);
  } finally {
    channel.close();
  }
}

export function broadcastTokenRotated(user?: UserProfile): void {
  postAuthMessage(user ? { type: "token_rotated", user } : { type: "token_rotated" });
}

export function clearAuthSession(options?: { broadcast?: boolean }): void {
  removeStoredRefreshToken();
  useAuthStore.setState({
    status: "unauthenticated",
    accessToken: null,
    user: null,
  });
  if (options?.broadcast) {
    postAuthMessage({ type: "signed_out" });
  }
}

export interface AuthSyncCallbacks {
  onSignedOut?: () => void;
  onTokenRotated?: (user?: UserProfile) => void;
}

export function subscribeAuthSync(callbacks: AuthSyncCallbacks): () => void {
  const handleSignedOut = (): void => {
    clearAuthSession({ broadcast: false });
    callbacks.onSignedOut?.();
  };

  let channel: BroadcastChannel | null = null;
  const onChannelMessage = (event: MessageEvent<unknown>): void => {
    const data = event.data as Partial<AuthBroadcastMessage> | null;
    if (!data || typeof data !== "object") {
      return;
    }
    if (data.type === "signed_out") {
      handleSignedOut();
    } else if (data.type === "token_rotated") {
      if (data.user) {
        useAuthStore.getState().setUser(data.user);
      }
      callbacks.onTokenRotated?.(data.user);
    }
  };

  if (typeof BroadcastChannel !== "undefined") {
    channel = new BroadcastChannel(AUTH_BROADCAST_CHANNEL_NAME);
    channel.addEventListener("message", onChannelMessage);
  }

  const onStorage = (event: StorageEvent): void => {
    if (event.key === REFRESH_TOKEN_STORAGE_KEY && event.newValue === null) {
      handleSignedOut();
    }
  };
  window.addEventListener("storage", onStorage);

  return () => {
    if (channel) {
      channel.removeEventListener("message", onChannelMessage);
      channel.close();
    }
    window.removeEventListener("storage", onStorage);
  };
}
