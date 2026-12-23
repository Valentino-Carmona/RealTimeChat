import { LogOut, MessageSquare, Settings } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { useLogout } from "@/features/accounts/api";
import { useAuthStore } from "@/lib/auth-store";

export interface HomePageProps {
  onSignOut?: () => void;
  isSigningOut?: boolean;
}

export function HomePage({ onSignOut, isSigningOut = false }: HomePageProps) {
  const user = useAuthStore((state) => state.user);
  const logout = useLogout();

  const handleSignOut = onSignOut ?? (() => logout.mutate());
  const signingOut = isSigningOut || logout.isPending;

  if (!user) {
    return null;
  }

  return (
    <div className="flex min-h-dvh flex-col bg-background text-foreground">
      <header className="border-b border-border bg-card">
        <div className="mx-auto flex w-full max-w-5xl flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <span
              aria-hidden="true"
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground"
            >
              <MessageSquare aria-hidden="true" className="h-4 w-4" />
            </span>
            <div className="min-w-0">
              <p className="truncate whitespace-pre text-sm font-semibold leading-snug text-foreground">
                {user.display_name}
              </p>
              <p className="truncate text-xs leading-snug text-muted-foreground">
                @{user.username}
              </p>
            </div>
          </div>

          <nav aria-label="Account actions" className="flex items-center gap-2">
            <Button variant="outline" size="sm" asChild>
              <Link to="/settings">
                <Settings aria-hidden="true" className="h-4 w-4" />
                <span>Account settings</span>
              </Link>
            </Button>
            <Button
              variant="ghost"
              size="sm"
              type="button"
              disabled={signingOut}
              onClick={handleSignOut}
            >
              <LogOut aria-hidden="true" className="h-4 w-4" />
              <span>{signingOut ? "Signing out..." : "Sign out"}</span>
            </Button>
          </nav>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col items-center justify-center px-4 py-16 text-center sm:px-6">
        <span
          aria-hidden="true"
          className="mb-5 inline-flex h-14 w-14 items-center justify-center rounded-xl border border-border bg-secondary text-primary"
        >
          <MessageSquare aria-hidden="true" className="h-7 w-7" />
        </span>
        <h1 className="max-w-lg text-2xl font-semibold tracking-tight text-foreground sm:text-3xl">
          No conversations yet
        </h1>
        <p className="mt-3 max-w-md text-sm leading-relaxed text-muted-foreground sm:text-base">
          You are signed in and your account is ready. Your direct messages and groups will appear
          here once you start a conversation.
        </p>
        <div className="mt-7">
          <Button variant="secondary" asChild>
            <Link to="/settings">Manage display name</Link>
          </Button>
        </div>
      </main>
    </div>
  );
}
