import { AlertCircle, ArrowLeft, CheckCircle2, LogOut, MessageSquare } from "lucide-react";
import * as React from "react";
import { Link } from "react-router-dom";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useLogout, useUpdateDisplayName } from "@/features/accounts/api";
import { InlineFieldError } from "@/features/accounts/components/InlineFieldError";
import { validateDisplayName } from "@/features/accounts/validation";
import { BlockedUsersSection } from "@/features/blocking/components/BlockedUsersSection";
import { ApiError } from "@/lib/api-client";
import { useAuthStore } from "@/lib/auth-store";

const DISPLAY_NAME_INPUT_ID = "settings-display-name";
const DISPLAY_NAME_ERROR_ID = "settings-display-name-error";
const DISPLAY_NAME_HINT_ID = "settings-display-name-hint";

export function SettingsPage() {
  const user = useAuthStore((state) => state.user);
  const updateDisplayName = useUpdateDisplayName();
  const logout = useLogout();

  const [displayName, setDisplayName] = React.useState(user?.display_name ?? "");
  const [displayNameErrors, setDisplayNameErrors] = React.useState<string[]>([]);
  const [formError, setFormError] = React.useState<string | null>(null);
  const [savedMessage, setSavedMessage] = React.useState<string | null>(null);
  const lastPersistedRef = React.useRef(user?.display_name ?? "");

  React.useEffect(() => {
    const persisted = user?.display_name ?? "";
    if (persisted !== lastPersistedRef.current) {
      lastPersistedRef.current = persisted;
      setDisplayName(persisted);
    }
  }, [user?.display_name]);

  if (!user) {
    return null;
  }

  const isSaving = updateDisplayName.isPending;
  const isSigningOut = logout.isPending;
  const trimmedCodePointCount = Array.from(displayName.trim()).length;
  const isOverLimit = trimmedCodePointCount > 50;

  const focusDisplayName = (): void => {
    document.getElementById(DISPLAY_NAME_INPUT_ID)?.focus();
  };

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>): void => {
    event.preventDefault();
    setFormError(null);
    setSavedMessage(null);

    const validation = validateDisplayName(displayName);
    if (validation.errors.length > 0) {
      setDisplayNameErrors(validation.errors);
      focusDisplayName();
      return;
    }

    setDisplayNameErrors([]);
    updateDisplayName.mutate(
      { display_name: validation.value },
      {
        onSuccess: (updatedUser) => {
          lastPersistedRef.current = updatedUser.display_name;
          setDisplayName(updatedUser.display_name);
          setSavedMessage("Display name updated.");
        },
        onError: (error) => {
          if (error instanceof ApiError) {
            const fieldMsgs = error.fieldErrors.display_name;
            if (fieldMsgs && fieldMsgs.length > 0) {
              setDisplayNameErrors(fieldMsgs);
              focusDisplayName();
              return;
            }
            setFormError(error.message);
            return;
          }
          setFormError("Unable to update your display name right now. Please try again.");
        },
      },
    );
  };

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
              <Link to="/">
                <ArrowLeft aria-hidden="true" className="h-4 w-4" />
                <span>Back to app</span>
              </Link>
            </Button>
            <Button
              variant="ghost"
              size="sm"
              type="button"
              disabled={isSigningOut}
              onClick={() => logout.mutate()}
            >
              <LogOut aria-hidden="true" className="h-4 w-4" />
              <span>{isSigningOut ? "Signing out..." : "Sign out"}</span>
            </Button>
          </nav>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-xl flex-1 flex-col px-4 pt-12 pb-16 sm:px-6">
        <div className="mb-6">
          <h1 className="text-2xl font-semibold tracking-tight text-foreground sm:text-3xl">
            Account settings
          </h1>
          <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
            Update how your name appears across RealTimeChat. Your username and email address
            remain permanent.
          </p>
        </div>

        <Card>
          <CardContent className="pt-6">
            <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-6">
              {savedMessage ? (
                <Alert variant="success" role="status" aria-live="polite">
                  <AlertDescription className="flex items-start gap-2">
                    <CheckCircle2 aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
                    <span>{savedMessage}</span>
                  </AlertDescription>
                </Alert>
              ) : null}

              {formError ? (
                <Alert variant="destructive">
                  <AlertDescription className="flex items-start gap-2">
                    <AlertCircle aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
                    <span>{formError}</span>
                  </AlertDescription>
                </Alert>
              ) : null}

              <div className="flex flex-col gap-1.5">
                <div className="flex items-baseline justify-between gap-2">
                  <Label htmlFor={DISPLAY_NAME_INPUT_ID}>Display name</Label>
                  <span
                    aria-hidden="true"
                    className={`text-xs tabular-nums ${
                      isOverLimit ? "font-medium text-destructive-text" : "text-muted-foreground"
                    }`}
                  >
                    {trimmedCodePointCount} / 50
                  </span>
                </div>
                <Input
                  id={DISPLAY_NAME_INPUT_ID}
                  name="display_name"
                  type="text"
                  autoComplete="name"
                  value={displayName}
                  disabled={isSaving}
                  aria-invalid={displayNameErrors.length > 0}
                  aria-describedby={
                    displayNameErrors.length > 0
                      ? `${DISPLAY_NAME_HINT_ID} ${DISPLAY_NAME_ERROR_ID}`
                      : DISPLAY_NAME_HINT_ID
                  }
                  onChange={(event) => {
                    setDisplayName(event.target.value);
                    if (displayNameErrors.length > 0) {
                      setDisplayNameErrors([]);
                    }
                    if (savedMessage) {
                      setSavedMessage(null);
                    }
                    if (formError) {
                      setFormError(null);
                    }
                  }}
                />
                <p id={DISPLAY_NAME_HINT_ID} className="text-xs leading-relaxed text-muted-foreground">
                  1 to 50 characters. Leading and trailing spaces are trimmed when you save.
                </p>
                <InlineFieldError id={DISPLAY_NAME_ERROR_ID} errors={displayNameErrors} />
              </div>

              <div className="flex flex-col gap-5 border-t border-border pt-6">
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="settings-username">Username</Label>
                  <Input
                    id="settings-username"
                    name="username"
                    type="text"
                    value={user.username}
                    readOnly
                    aria-describedby="settings-username-hint"
                  />
                  <p
                    id="settings-username-hint"
                    className="text-xs leading-relaxed text-muted-foreground"
                  >
                    Your unique username cannot be changed.
                  </p>
                </div>

                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="settings-email">Email address</Label>
                  <Input
                    id="settings-email"
                    name="email"
                    type="email"
                    value={user.email}
                    readOnly
                  />
                </div>
              </div>

              <div className="flex items-center justify-end border-t border-border pt-5">
                <Button type="submit" disabled={isSaving} className="w-full sm:w-auto">
                  {isSaving ? "Saving..." : "Save changes"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        <BlockedUsersSection />
      </main>
    </div>
  );
}
