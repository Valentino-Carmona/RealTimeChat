import { AlertCircle, CheckCircle2 } from "lucide-react";
import * as React from "react";
import { Link } from "react-router-dom";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useRequestPasswordRecovery } from "@/features/accounts/api";
import { AuthLayout } from "@/features/accounts/components/AuthLayout";
import { InlineFieldError } from "@/features/accounts/components/InlineFieldError";
import { validateEmail } from "@/features/accounts/validation";
import { ApiError } from "@/lib/api-client";
import { useAuthStore } from "@/lib/auth-store";

const EMAIL_INPUT_ID = "forgot-password-email";
const EMAIL_ERROR_ID = "forgot-password-email-error";

export function ForgotPasswordPage() {
  const isAuthenticated = useAuthStore((state) => state.status === "authenticated");
  const requestMutation = useRequestPasswordRecovery();

  const [email, setEmail] = React.useState("");
  const [emailErrors, setEmailErrors] = React.useState<string[]>([]);
  const [formError, setFormError] = React.useState<string | null>(null);
  const [confirmationMessage, setConfirmationMessage] = React.useState<string | null>(null);

  const isSubmitting = requestMutation.isPending;

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>): void => {
    event.preventDefault();
    setFormError(null);
    setConfirmationMessage(null);

    const result = validateEmail(email);
    if (result.errors.length > 0) {
      setEmailErrors(result.errors);
      document.getElementById(EMAIL_INPUT_ID)?.focus();
      return;
    }

    setEmailErrors([]);
    requestMutation.mutate(result.value, {
      onSuccess: (data) => {
        setConfirmationMessage(data.message);
      },
      onError: (error) => {
        if (error instanceof ApiError) {
          const serverEmailErrors = error.fieldErrors.email;
          if (serverEmailErrors && serverEmailErrors.length > 0) {
            setEmailErrors(serverEmailErrors);
            document.getElementById(EMAIL_INPUT_ID)?.focus();
            return;
          }
          setFormError(error.message);
          return;
        }
        setFormError("Unable to send a recovery link right now. Please try again.");
      },
    });
  };

  return (
    <AuthLayout
      title="Reset your password"
      description="Enter your registered email address and we will send you a single-use recovery link."
      footer={
        <Link
          to={isAuthenticated ? "/" : "/login"}
          className="inline-flex min-h-11 items-center font-medium text-primary underline underline-offset-4 transition-colors duration-150 hover:text-primary-hover"
        >
          {isAuthenticated ? "Back to app" : "Back to sign in"}
        </Link>
      }
    >
      <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-5">
        {confirmationMessage ? (
          <Alert variant="success" role="status">
            <AlertDescription className="flex items-start gap-2">
              <CheckCircle2 aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{confirmationMessage}</span>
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
          <Label htmlFor={EMAIL_INPUT_ID}>Email address</Label>
          <Input
            id={EMAIL_INPUT_ID}
            name="email"
            type="email"
            autoComplete="email"
            autoCapitalize="none"
            spellCheck={false}
            value={email}
            disabled={isSubmitting}
            aria-invalid={emailErrors.length > 0}
            aria-describedby={emailErrors.length > 0 ? EMAIL_ERROR_ID : undefined}
            onChange={(e) => {
              setEmail(e.target.value);
              if (emailErrors.length > 0) {
                setEmailErrors([]);
              }
            }}
          />
          <InlineFieldError id={EMAIL_ERROR_ID} errors={emailErrors} />
        </div>

        <Button type="submit" disabled={isSubmitting} className="w-full">
          {isSubmitting ? "Sending recovery link..." : "Send recovery link"}
        </Button>
      </form>
    </AuthLayout>
  );
}
