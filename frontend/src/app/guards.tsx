import { useQueryClient } from "@tanstack/react-query";
import * as React from "react";
import { Navigate, Outlet, useNavigate } from "react-router-dom";
import {
  clearAuthSession,
  getStoredRefreshToken,
  useAuthStore,
} from "@/lib/auth-store";

export function AuthLoadingScreen() {
  return (
    <main
      role="status"
      aria-live="polite"
      className="flex min-h-dvh w-full items-center justify-center bg-background px-4 text-sm text-muted-foreground"
    >
      <div className="flex items-center gap-3">
        <span
          aria-hidden="true"
          className="h-4 w-4 animate-spin rounded-full border-2 border-border border-t-primary"
        />
        <span>Checking your session...</span>
      </div>
    </main>
  );
}

export function AuthGuard() {
  const status = useAuthStore((state) => state.status);
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  React.useEffect(() => {
    const handlePageShow = (event: PageTransitionEvent): void => {
      if (!event.persisted) {
        return;
      }
      const currentStatus = useAuthStore.getState().status;
      const refreshToken = getStoredRefreshToken();
      if (currentStatus !== "authenticated" || !refreshToken) {
        clearAuthSession({ broadcast: false });
        queryClient.clear();
        navigate("/login", { replace: true });
      }
    };

    window.addEventListener("pageshow", handlePageShow);
    return () => {
      window.removeEventListener("pageshow", handlePageShow);
    };
  }, [navigate, queryClient]);

  if (status === "loading") {
    return <AuthLoadingScreen />;
  }

  if (status !== "authenticated") {
    return <Navigate to="/login" replace />;
  }

  return <Outlet />;
}

export function GuestOnlyGuard() {
  const status = useAuthStore((state) => state.status);

  if (status === "loading") {
    return <AuthLoadingScreen />;
  }

  if (status === "authenticated") {
    return <Navigate to="/" replace />;
  }

  return <Outlet />;
}
