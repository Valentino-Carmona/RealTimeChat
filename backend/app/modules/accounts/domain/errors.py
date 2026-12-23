from __future__ import annotations

from collections.abc import Mapping, Sequence

from app.core.errors import AppError


class AccountValidationError(AppError):
    def __init__(
        self,
        field_errors: Mapping[str, Sequence[str]],
        message: str = "Please correct the highlighted fields.",
    ) -> None:
        super().__init__(
            status_code=422,
            code="validation_error",
            message=message,
            field_errors=field_errors,
        )


class UsernameTakenError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=409,
            code="username_taken",
            message="This username is already taken.",
            field_errors={"username": ["This username is already taken."]},
        )


class EmailTakenError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=409,
            code="email_taken",
            message="This email address is already registered.",
            field_errors={"email": ["This email address is already registered."]},
        )


class AccountConflictError(AppError):
    def __init__(self, field_errors: Mapping[str, Sequence[str]]) -> None:
        super().__init__(
            status_code=409,
            code="account_conflict",
            message="The username and email address are already in use.",
            field_errors=field_errors,
        )


class InvalidCredentialsError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=401,
            code="invalid_credentials",
            message="Invalid username, email, or password.",
        )


class SessionInvalidError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=401,
            code="session_invalid",
            message="Your session has ended. Please sign in again.",
        )


class RefreshInProgressError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=409,
            code="refresh_in_progress",
            message="Session refresh already in progress. Please retry.",
        )


class InvalidOrExpiredResetTokenError(AppError):
    def __init__(self) -> None:
        super().__init__(
            status_code=400,
            code="invalid_or_expired_token",
            message=(
                "This password recovery link is invalid or has expired. "
                "Please request a new link."
            ),
        )


class RateLimitedError(AppError):
    def __init__(self, retry_after_seconds: int) -> None:
        safe_retry = max(1, retry_after_seconds)
        super().__init__(
            status_code=429,
            code="rate_limited",
            message="Too many attempts. Please wait a moment and try again.",
            headers={"Retry-After": str(safe_retry)},
        )


class EmailDeliveryError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable
