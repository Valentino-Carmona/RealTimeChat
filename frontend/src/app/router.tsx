import { Navigate, Route, Routes } from "react-router-dom";
import { AuthGuard, AuthLoadingScreen, GuestOnlyGuard } from "@/app/guards";
import { HomePage } from "@/features/accounts/pages/HomePage";
import { LoginPage } from "@/features/accounts/pages/LoginPage";
import { RegisterPage } from "@/features/accounts/pages/RegisterPage";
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
      <Route element={<AuthGuard />}>
        <Route path="/" element={<HomePage />} />
      </Route>
      <Route path="*" element={<FallbackRedirect />} />
    </Routes>
  );
}
