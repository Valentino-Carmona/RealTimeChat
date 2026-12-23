import { Navigate, Outlet } from "react-router-dom";
import { useAuthStore } from "@/lib/auth-store";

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
