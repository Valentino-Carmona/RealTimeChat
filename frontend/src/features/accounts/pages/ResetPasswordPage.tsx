import { useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Loader2 } from "lucide-react";
import * as React from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  useConfirmPasswordRecovery,
  useValidatePasswordRecoveryToken,
} from "@/features/accounts/api";
import { AuthLayout } from "@/features/accounts/components/AuthLayout";
import { InlineFieldError } from "@/features/accounts/components/InlineFieldError";
import { PasswordInput } from "@/features/accounts/components/PasswordInput";
import { validatePasswordReset } from "@/features/accounts/validation";
import { ApiError } from "@/lib/api-client";
import { clearAuthSession, useAuthStore } from "@/lib/auth-store";

type ResetField = "new_password" | "confirm_password";
type FieldErrors = Partial<Record<ResetField, string[]>>;
type TokenViewState = "validating" | "valid" | "invalid";

const FIELD_ORDER: readonly ResetField[] = ["new_password", "confirm_password"];

const FIELD_IDS: Record<ResetField, string> = {
  new_password: "reset-new-password",
  confirm_password: "reset-confirm-password",
};

const INVALID_LINK_MESSAGE =
  "This password recovery link is invalid or has expired. Please request a new link.";

function clearFieldError(prev: FieldErrors, field: ResetField): FieldErrors {
  if (!prev[field]) {
    return prev;
  }
  const next = { ...prev };
  delete next[field];
  return next;
}

export function ResetPasswordPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const isAuthenticated = useAuthStore((state) => state.status === "authenticated");

  // Capture ?token= synchronously before replaceState strips it from the address bar,
  // preserving the token across React 19 StrictMode double-mounts.
  const [token] = React.useState<string>(() => {
    const search = location.search || window.location.search;
    return new URLSearchParams(search).get("token")?.trim() ?? "";
  });

  const [viewState, setViewState] = React.useState<TokenViewState>(() =>
    token ? "validating" : "invalid",
  );
  const [invalidMessage, setInvalidMessage] = React.useState<string>(INVALID_LINK_MESSAGE);

  const [newPassword, setNewPassword] = React.useState("");
  const [confirmPassword, setConfirmPassword] = React.useState("");
  const [fieldErrors, setFieldErrors] = React.useState<FieldErrors>({});
  const [formError, setFormError] = React.useState<string | null>(null);

  const validateMutation = useValidatePasswordRecoveryToken();
  const confirmMutation = useConfirmPasswordRecovery();
  const hasRequestedValidationRef = React.useRef(false);
  const { mutate: validateToken } = validateMutation;

  React.useEffect(() => {
    if (new URLSearchParams(window.location.search).has("token")) {
      window.history.replaceState(null, "", "/reset-password");
    }

    if (!token || hasRequestedValidationRef.current) {
      return;
    }

    hasRequestedValidationRef.current = true;
    validateToken(token, {
      onSuccess: () => {
        setViewState("valid");
      },
      onError: (error) => {
        if (error instanceof ApiError && error.message) {
          setInvalidMessage(error.message);
        } else {
          setInvalidMessage(INVALID_LINK_MESSAGE);
        }
        setViewState("invalid");
      },
    });
  }, [token, validateToken]);

  const isSubmitting = confirmMutation.isPending;

  const focusFirstError = (errors: FieldErrors): void => {
    const firstField = FIELD_ORDER.find((field) => (errors[field]?.length ?? 0) > 0);
    if (!firstField) {
      return;
    }
    document.getElementById(FIELD_IDS[firstField])?.focus();
  };

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>): void => {
    event.preventDefault();
    setFormError(null);

    const validationErrors = validatePasswordReset(newPassword, confirmPassword);
    const nextErrors: FieldErrors = {};
    for (const field of FIELD_ORDER) {
      const messages = validationErrors[field];
      if (messages && messages.length > 0) {
        nextErrors[field] = messages;
      }
    }

    if (Object.keys(nextErrors).length > 0) {
      setFieldErrors(nextErrors);
      focusFirstError(nextErrors);
      return;
    }

    setFieldErrors({});
    confirmMutation.mutate(
      {
        token,
        new_password: newPassword,
        confirm_password: confirmPassword,
      },
      {
        onSuccess: () => {
          clearAuthSession({ broadcast: true });
          queryClient.clear();
          navigate("/login", {
            replace: true,
            state: { passwordResetSuccess: true },
          });
        },
        onError: (error) => {
          if (error instanceof ApiError) {
            if (error.code === "invalid_or_expired_token" || error.status === 400) {
              setInvalidMessage(error.message || INVALID_LINK_MESSAGE);
              setViewState("invalid");
              return;
            }
            const serverFieldErrors: FieldErrors = {};
            for (const field of FIELD_ORDER) {
              const messages = error.fieldErrors[field];
              if (messages && messages.length > 0) {
                serverFieldErrors[field] = messages;
              }
            }
            if (Object.keys(serverFieldErrors).length > 0) {
              setFieldErrors(serverFieldErrors);
              focusFirstError(serverFieldErrors);
            }
            setFormError(error.message);
            return;
          }
          setFormError("Unable to update your password right now. Please try again.");
        },
      },
    );
  };

  const footerLink = (
    <Link
      to={isAuthenticated ? "/" : "/login"}
      className="inline-flex min-h-11 items-center font-medium text-primary underline underline-offset-4 transition-colors duration-150 hover:text-primary-hover"
    >
      {isAuthenticated ? "Back to app" : "Back to sign in"}
    </Link>
  );

  if (viewState === "validating") {
    return (
      <AuthLayout title="Checking recovery link" footer={footerLink}>
        <div
          role="status"
          aria-live="polite"
          className="flex items-center justify-center gap-3 py-6 text-sm text-muted-foreground"
        >
          <Loader2 aria-hidden="true" className="h-5 w-5 animate-spin text-primary" />
          <span>Checking your recovery link...</span>
        </div>
      </AuthLayout>
    );
  }

  if (viewState === "invalid") {
    return (
      <AuthLayout title="Recovery link unavailable" footer={footerLink}>
        <div className="flex flex-col gap-5">
          <Alert variant="destructive">
            <AlertDescription className="flex items-start gap-2">
              <AlertCircle aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{invalidMessage}</span>
            </AlertDescription>
          </Alert>

          <Button asChild className="w-full">
            <Link to="/forgot-password">Request a new recovery link</Link>
          </Button>
        </div>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout
      title="Choose a new password"
      description="Create a strong password with at least 8 characters, including uppercase, lowercase, a number, and a visible symbol."
      footer={footerLink}
    >
      <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-5">
        {formError ? (
          <Alert variant="destructive">
            <AlertDescription className="flex items-start gap-2">
              <AlertCircle aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{formError}</span>
            </AlertDescription>
          </Alert>
        ) : null}

        <div className="flex flex-col gap-1.5">
          <Label htmlFor="reset-new-password">New password</Label>
          <PasswordInput
            id="reset-new-password"
            name="new_password"
            autoComplete="new-password"
            value={newPassword}
            disabled={isSubmitting}
            aria-invalid={Boolean(fieldErrors.new_password?.length)}
            aria-describedby={
              fieldErrors.new_password?.length ? "reset-new-password-error" : undefined
            }
            onChange={(e) => {
              setNewPassword(e.target.value);
              setFieldErrors((prev) => clearFieldError(prev, "new_password"));
            }}
          />
          <InlineFieldError id="reset-new-password-error" errors={fieldErrors.new_password} />
        </div>

        <div className="flex flex-col gap-1.5">
          <Label htmlFor="reset-confirm-password">Confirm new password</Label>
          <PasswordInput
            id="reset-confirm-password"
            name="confirm_password"
            autoComplete="new-password"
            value={confirmPassword}
            disabled={isSubmitting}
            aria-invalid={Boolean(fieldErrors.confirm_password?.length)}
            aria-describedby={
              fieldErrors.confirm_password?.length ? "reset-confirm-password-error" : undefined
            }
            onChange={(e) => {
              setConfirmPassword(e.target.value);
              setFieldErrors((prev) => clearFieldError(prev, "confirm_password"));
            }}
          />
          <InlineFieldError
            id="reset-confirm-password-error"
            errors={fieldErrors.confirm_password}
          />
        </div>

        <Button type="submit" disabled={isSubmitting} className="w-full">
          {isSubmitting ? "Updating password..." : "Update password"}
        </Button>
      </form>
    </AuthLayout>
  );
}
