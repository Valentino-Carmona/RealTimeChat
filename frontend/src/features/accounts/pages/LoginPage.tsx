import { AlertCircle, CheckCircle2 } from "lucide-react";
import * as React from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useLogin } from "@/features/accounts/api";
import { AuthLayout } from "@/features/accounts/components/AuthLayout";
import { InlineFieldError } from "@/features/accounts/components/InlineFieldError";
import { PasswordInput } from "@/features/accounts/components/PasswordInput";
import { ApiError } from "@/lib/api-client";

type LoginField = "identifier" | "password";
type FieldErrors = Partial<Record<LoginField, string[]>>;

interface LoginLocationState {
  passwordResetSuccess?: boolean;
}

const FIELD_ORDER: readonly LoginField[] = ["identifier", "password"];

const FIELD_IDS: Record<LoginField, string> = {
  identifier: "login-identifier",
  password: "login-password",
};

const PASSWORD_RESET_SUCCESS_MESSAGE =
  "Your password has been updated. Please sign in with your new password.";

function clearFieldError(prev: FieldErrors, field: LoginField): FieldErrors {
  if (!prev[field]) {
    return prev;
  }
  const next = { ...prev };
  delete next[field];
  return next;
}

export function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const loginMutation = useLogin();

  const locationState = location.state as LoginLocationState | null;
  const showPasswordResetBanner = Boolean(locationState?.passwordResetSuccess);

  const [identifier, setIdentifier] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [fieldErrors, setFieldErrors] = React.useState<FieldErrors>({});
  const [formError, setFormError] = React.useState<string | null>(null);

  const isSubmitting = loginMutation.isPending;

  const focusFirstError = (errors: FieldErrors): void => {
    const firstField = FIELD_ORDER.find((field) => (errors[field]?.length ?? 0) > 0);
    if (!firstField) {
      return;
    }
    const element = document.getElementById(FIELD_IDS[firstField]);
    element?.focus();
  };

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>): void => {
    event.preventDefault();
    setFormError(null);

    const trimmedIdentifier = identifier.trim();
    const nextErrors: FieldErrors = {};

    if (!trimmedIdentifier) {
      nextErrors.identifier = ["Please enter your username or email address."];
    }
    if (password.length === 0) {
      nextErrors.password = ["Please enter your password."];
    }

    if (Object.keys(nextErrors).length > 0) {
      setFieldErrors(nextErrors);
      setFormError("Please enter both your username or email address and your password.");
      focusFirstError(nextErrors);
      return;
    }

    setFieldErrors({});
    loginMutation.mutate(
      {
        identifier: trimmedIdentifier,
        password,
      },
      {
        onSuccess: () => {
          navigate("/", { replace: true });
        },
        onError: (error) => {
          if (error instanceof ApiError) {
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
          setFormError("Unable to sign in right now. Please try again.");
        },
      },
    );
  };

  return (
    <AuthLayout
      title="Sign in to RealTimeChat"
      description="Enter your username or email address and your password to continue."
      footer={
        <p className="flex flex-wrap items-center justify-center gap-x-1">
          <span>New to RealTimeChat?</span>
          <Link
            to="/register"
            className="inline-flex min-h-11 items-center font-medium text-primary underline underline-offset-4 transition-colors duration-150 hover:text-primary-hover"
          >
            Create an account
          </Link>
        </p>
      }
    >
      <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-5">
        {showPasswordResetBanner && !formError ? (
          <Alert variant="success" role="status">
            <AlertDescription className="flex items-start gap-2">
              <CheckCircle2 aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{PASSWORD_RESET_SUCCESS_MESSAGE}</span>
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
          <Label htmlFor="login-identifier">Username or email</Label>
          <Input
            id="login-identifier"
            name="identifier"
            type="text"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            value={identifier}
            disabled={isSubmitting}
            aria-invalid={Boolean(fieldErrors.identifier?.length)}
            aria-describedby={fieldErrors.identifier?.length ? "login-identifier-error" : undefined}
            onChange={(e) => {
              setIdentifier(e.target.value);
              setFieldErrors((prev) => clearFieldError(prev, "identifier"));
            }}
          />
          <InlineFieldError id="login-identifier-error" errors={fieldErrors.identifier} />
        </div>

        <div className="flex flex-col gap-1.5">
          <Label htmlFor="login-password">Password</Label>
          <PasswordInput
            id="login-password"
            name="password"
            autoComplete="current-password"
            value={password}
            disabled={isSubmitting}
            aria-invalid={Boolean(fieldErrors.password?.length)}
            aria-describedby={fieldErrors.password?.length ? "login-password-error" : undefined}
            onChange={(e) => {
              setPassword(e.target.value);
              setFieldErrors((prev) => clearFieldError(prev, "password"));
            }}
          />
          <InlineFieldError id="login-password-error" errors={fieldErrors.password} />
        </div>

        <div className="-mt-2 flex justify-end">
          <Link
            to="/forgot-password"
            className="inline-flex min-h-11 items-center text-sm font-medium text-primary underline underline-offset-4 transition-colors duration-150 hover:text-primary-hover"
          >
            Forgot password?
          </Link>
        </div>

        <Button type="submit" disabled={isSubmitting} className="w-full">
          {isSubmitting ? "Signing in..." : "Sign in"}
        </Button>
      </form>
    </AuthLayout>
  );
}
