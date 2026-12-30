import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import * as React from "react";
import { BrowserRouter } from "react-router-dom";
import { AppRouter } from "@/app/router";
import { useDraftStore } from "@/features/messaging/draft-store";
import { usePresenceTypingStore } from "@/features/realtime/presence-typing-store";
import { refreshSessionSingleFlight } from "@/lib/api-client";
import {
  clearAuthSession,
  getStoredRefreshToken,
  subscribeAuthSync,
  useAuthStore,
} from "@/lib/auth-store";

export interface AuthBootstrapProps {
  children: React.ReactNode;
  onSignedOut?: () => void;
}

export function AuthBootstrap({ children, onSignedOut }: AuthBootstrapProps) {
  const onSignedOutRef = React.useRef(onSignedOut);

  React.useEffect(() => {
    onSignedOutRef.current = onSignedOut;
  }, [onSignedOut]);

  React.useEffect(() => {
    let active = true;

    const unsubscribe = subscribeAuthSync({
      onSignedOut: () => {
        useDraftStore.getState().clearAllDrafts();
        usePresenceTypingStore.getState().reset();
        onSignedOutRef.current?.();
      },
    });

    const refreshToken = getStoredRefreshToken();
    if (!refreshToken) {
      clearAuthSession({ broadcast: false });
      return () => {
        active = false;
        unsubscribe();
      };
    }

    useAuthStore.getState().setStatus("loading");
    void refreshSessionSingleFlight()
      .then((succeeded) => {
        if (!active) {
          return;
        }
        if (!succeeded) {
          useAuthStore.getState().setStatus("unauthenticated");
        }
      })
      .catch(() => {
        if (!active) {
          return;
        }
        useAuthStore.getState().setStatus("unauthenticated");
      });

    return () => {
      active = false;
      unsubscribe();
    };
  }, []);

  return <>{children}</>;
}

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: false,
      staleTime: 30_000,
    },
    mutations: {
      retry: false,
    },
  },
});

export function App() {
  const handleSignedOut = React.useCallback(() => {
    usePresenceTypingStore.getState().reset();
    queryClient.clear();
  }, []);

  return (
    <QueryClientProvider client={queryClient}>
      <AuthBootstrap onSignedOut={handleSignedOut}>
        <BrowserRouter>
          <AppRouter />
        </BrowserRouter>
      </AuthBootstrap>
    </QueryClientProvider>
  );
}
