import { AlertCircle } from "lucide-react";
import * as React from "react";
import { Link, useNavigate } from "react-router-dom";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useRegister } from "@/features/accounts/api";
import { AuthLayout } from "@/features/accounts/components/AuthLayout";
import { InlineFieldError } from "@/features/accounts/components/InlineFieldError";
import { PasswordInput } from "@/features/accounts/components/PasswordInput";
import {
  validateDisplayName,
  validateEmail,
  validatePassword,
  validateUsername,
} from "@/features/accounts/validation";
import { ApiError } from "@/lib/api-client";

type RegisterField = "display_name" | "username" | "email" | "password";
type FieldErrors = Partial<Record<RegisterField, string[]>>;

const FIELD_ORDER: readonly RegisterField[] = ["display_name", "username", "email", "password"];

const FIELD_IDS: Record<RegisterField, string> = {
  display_name: "register-display-name",
  username: "register-username",
  email: "register-email",
  password: "register-password",
};

function clearFieldError(prev: FieldErrors, field: RegisterField): FieldErrors {
  if (!prev[field]) {
    return prev;
  }
  const next = { ...prev };
  delete next[field];
  return next;
}

export function RegisterPage() {
  const navigate = useNavigate();
  const registerMutation = useRegister();

  const [displayName, setDisplayName] = React.useState("");
  const [username, setUsername] = React.useState("");
  const [email, setEmail] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [fieldErrors, setFieldErrors] = React.useState<FieldErrors>({});
  const [formError, setFormError] = React.useState<string | null>(null);

  const isSubmitting = registerMutation.isPending;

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

    const displayNameResult = validateDisplayName(displayName);
    const usernameResult = validateUsername(username);
    const emailResult = validateEmail(email);
    const passwordErrors = validatePassword(password);

    const nextErrors: FieldErrors = {};
    if (displayNameResult.errors.length > 0) {
      nextErrors.display_name = displayNameResult.errors;
    }
    if (usernameResult.errors.length > 0) {
      nextErrors.username = usernameResult.errors;
    }
    if (emailResult.errors.length > 0) {
      nextErrors.email = emailResult.errors;
    }
    if (passwordErrors.length > 0) {
      nextErrors.password = passwordErrors;
    }

    if (Object.keys(nextErrors).length > 0) {
      setFieldErrors(nextErrors);
      focusFirstError(nextErrors);
      return;
    }

    setFieldErrors({});
    registerMutation.mutate(
      {
        display_name: displayNameResult.value,
        username: usernameResult.value,
        email: emailResult.value,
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
              return;
            }
            setFormError(error.message);
            return;
          }
          setFormError("Unable to create your account right now. Please try again.");
        },
      },
    );
  };

  return (
    <AuthLayout
      title="Create your account"
      description="Choose a display name, unique username, and password to start using RealTimeChat."
      footer={
        <p className="flex flex-wrap items-center justify-center gap-x-1">
          <span>Already have an account?</span>
          <Link
            to="/login"
            className="inline-flex min-h-11 items-center font-medium text-primary underline underline-offset-4 transition-colors duration-150 hover:text-primary-hover"
          >
            Sign in
          </Link>
        </p>
      }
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
          <Label htmlFor="register-display-name">Display name</Label>
          <Input
            id="register-display-name"
            name="display_name"
            type="text"
            autoComplete="name"
            value={displayName}
            disabled={isSubmitting}
            aria-invalid={Boolean(fieldErrors.display_name?.length)}
            aria-describedby={
              fieldErrors.display_name?.length ? "register-display-name-error" : undefined
            }
            onChange={(e) => {
              setDisplayName(e.target.value);
              setFieldErrors((prev) => clearFieldError(prev, "display_name"));
            }}
          />
          <p className="text-xs leading-snug text-muted-foreground">
            1 to 50 characters. Visible to others across RealTimeChat.
          </p>
          <InlineFieldError id="register-display-name-error" errors={fieldErrors.display_name} />
        </div>

        <div className="flex flex-col gap-1.5">
          <Label htmlFor="register-username">Username</Label>
          <Input
            id="register-username"
            name="username"
            type="text"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            value={username}
            disabled={isSubmitting}
            aria-invalid={Boolean(fieldErrors.username?.length)}
            aria-describedby={fieldErrors.username?.length ? "register-username-error" : undefined}
            onChange={(e) => {
              setUsername(e.target.value);
              setFieldErrors((prev) => clearFieldError(prev, "username"));
            }}
          />
          <p className="text-xs leading-snug text-muted-foreground">
            3 to 30 letters, numbers, underscores, or hyphens. Cannot be changed later.
          </p>
          <InlineFieldError id="register-username-error" errors={fieldErrors.username} />
        </div>

        <div className="flex flex-col gap-1.5">
          <Label htmlFor="register-email">Email address</Label>
          <Input
            id="register-email"
            name="email"
            type="email"
            autoComplete="email"
            value={email}
            disabled={isSubmitting}
            aria-invalid={Boolean(fieldErrors.email?.length)}
            aria-describedby={fieldErrors.email?.length ? "register-email-error" : undefined}
            onChange={(e) => {
              setEmail(e.target.value);
              setFieldErrors((prev) => clearFieldError(prev, "email"));
            }}
          />
          <InlineFieldError id="register-email-error" errors={fieldErrors.email} />
        </div>

        <div className="flex flex-col gap-1.5">
          <Label htmlFor="register-password">Password</Label>
          <PasswordInput
            id="register-password"
            name="password"
            autoComplete="new-password"
            value={password}
            disabled={isSubmitting}
            aria-invalid={Boolean(fieldErrors.password?.length)}
            aria-describedby={fieldErrors.password?.length ? "register-password-error" : undefined}
            onChange={(e) => {
              setPassword(e.target.value);
              setFieldErrors((prev) => clearFieldError(prev, "password"));
            }}
          />
          <p className="text-xs leading-snug text-muted-foreground">
            8 to 128 characters with uppercase, lowercase, a number, and a visible symbol.
          </p>
          <InlineFieldError id="register-password-error" errors={fieldErrors.password} />
        </div>

        <Button type="submit" disabled={isSubmitting} className="mt-1 w-full">
          {isSubmitting ? "Creating account..." : "Create account"}
        </Button>
      </form>
    </AuthLayout>
  );
}
