import { useMemo, useState } from "react";
import { Navigate, Outlet, Route, Routes, useMatch } from "react-router-dom";
import { AuthGuard, AuthLoadingScreen, GuestOnlyGuard } from "@/app/guards";
import { ForgotPasswordPage } from "@/features/accounts/pages/ForgotPasswordPage";
import { LoginPage } from "@/features/accounts/pages/LoginPage";
import { RegisterPage } from "@/features/accounts/pages/RegisterPage";
import { ResetPasswordPage } from "@/features/accounts/pages/ResetPasswordPage";
import { SettingsPage } from "@/features/accounts/pages/SettingsPage";
import {
  flattenConversationPages,
  toConversationSummary,
  useConversationsInfiniteQuery,
} from "@/features/conversations/api";
import type { SidebarFilter } from "@/features/conversations/types";
import { useRealtimeSync } from "@/features/realtime/use-realtime-sync";
import { AppShell, type ShellLocationState } from "@/features/shell/AppShell";
import {
  ConversationDataProvider,
  useHasConversationDataProvider,
} from "@/features/shell/conversation-data";
import { useAuthStore } from "@/lib/auth-store";

function RealConversationsShell() {
  const [activeFilter, setActiveFilter] = useState<SidebarFilter>("all");
  const query = useConversationsInfiniteQuery(activeFilter);
  const conversations = useMemo(
    () => flattenConversationPages(query.data).map(toConversationSummary),
    [query.data],
  );

  const handleLoadMore = () => {
    if (query.hasNextPage && !query.isFetchingNextPage) {
      void query.fetchNextPage();
    }
  };

  return (
    <ConversationDataProvider value={conversations}>
      <AppShell
        isConversationsLoading={query.isLoading}
        enableDetailLookup
        activeFilter={activeFilter}
        onFilterChange={setActiveFilter}
        hasMoreConversations={Boolean(query.hasNextPage)}
        isFetchingNextPage={query.isFetchingNextPage}
        onLoadMoreConversations={handleLoadMore}
      />
    </ConversationDataProvider>
  );
}

function RealtimeProvider() {
  const hasParentProvider = useHasConversationDataProvider();
  const match = useMatch("/conversations/:conversationId");
  useRealtimeSync({
    activeConversationId: match?.params.conversationId ?? null,
    enabled: !hasParentProvider,
  });
  return <Outlet />;
}

function ConversationsShellRoute() {
  const hasParentProvider = useHasConversationDataProvider();
  if (hasParentProvider) {
    return <AppShell />;
  }
  return <RealConversationsShell />;
}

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
        <Route element={<RealtimeProvider />}>
          {/* AppShell stays mounted across conversation routes; Outlet hosts redirect routes only. */}
          <Route element={<ConversationsShellRoute />}>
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
      </Route>
      <Route path="*" element={<FallbackRedirect />} />
    </Routes>
  );
}
