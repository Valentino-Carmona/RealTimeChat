import { Navigate, Route, Routes } from "react-router-dom";
import { AuthGuard, AuthLoadingScreen, GuestOnlyGuard } from "@/app/guards";
import { ForgotPasswordPage } from "@/features/accounts/pages/ForgotPasswordPage";
import { LoginPage } from "@/features/accounts/pages/LoginPage";
import { RegisterPage } from "@/features/accounts/pages/RegisterPage";
import { ResetPasswordPage } from "@/features/accounts/pages/ResetPasswordPage";
import { SettingsPage } from "@/features/accounts/pages/SettingsPage";
import { AppShell, type ShellLocationState } from "@/features/shell/AppShell";
import { useAuthStore } from "@/lib/auth-store";

function FallbackRedirect() {
  const status = useAuthStore((state) => state.status);
  if (status === "loading") {
    return <AuthLoadingScreen />;
  }
  return <Navigate to={status === "authenticated" ? "/" : "/login"} replace />;
}

export function AppRouter() {
  return (
    <Routes>
      <Route element={<GuestOnlyGuard />}>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
      </Route>
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route element={<AuthGuard />}>
        {/* AppShell stays mounted across conversation routes; Outlet hosts redirect routes only. */}
        <Route element={<AppShell />}>
          <Route path="/" element={null} />
          <Route path="/conversations" element={<Navigate to="/" replace />} />
          <Route path="/conversations/:conversationId" element={null} />
          <Route
            path="/conversations/*"
            element={
              <Navigate
                to="/"
                replace
                state={{ unavailableConversation: true } satisfies ShellLocationState}
              />
            }
          />
        </Route>
        <Route path="/settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<FallbackRedirect />} />
    </Routes>
  );
}
