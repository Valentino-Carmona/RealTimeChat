from __future__ import annotations

from collections.abc import Mapping, Sequence

from app.core.errors import AppError


class MessageValidationError(AppError):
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


class MessageNotFoundError(AppError):
    def __init__(self, message: str = "That message is not available.") -> None:
        super().__init__(
            status_code=404,
            code="message_not_found",
            message=message,
        )


class MessageModificationForbiddenError(AppError):
    def __init__(self, message: str = "This message cannot be modified.") -> None:
        super().__init__(
            status_code=403,
            code="message_modification_forbidden",
            message=message,
        )


class MessageAlreadyDeletedError(AppError):
    def __init__(self, message: str = "This message was already deleted.") -> None:
        super().__init__(
            status_code=409,
            code="message_already_deleted",
            message=message,
        )


class MessageWindowExpiredError(AppError):
    def __init__(
        self,
        message: str = "The 15-minute window to edit or delete this message has passed.",
    ) -> None:
        super().__init__(
            status_code=409,
            code="message_window_expired",
            message=message,
        )


class InvalidQuotedMessageError(AppError):
    def __init__(self, message: str = "The quoted message is no longer available.") -> None:
        super().__init__(
            status_code=400,
            code="invalid_quoted_message",
            message=message,
        )


class MessageDetailsForbiddenError(AppError):
    def __init__(
        self,
        message: str = "Only the message sender can view message details.",
    ) -> None:
        super().__init__(
            status_code=403,
            code="message_details_forbidden",
            message=message,
        )
