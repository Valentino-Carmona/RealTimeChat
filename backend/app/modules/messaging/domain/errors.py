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
