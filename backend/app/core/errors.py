from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class AppError(Exception):
    def __init__(
        self,
        *,
        status_code: int,
        code: str,
        message: str,
        field_errors: Mapping[str, Sequence[str]] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.field_errors: dict[str, list[str]] = {
            key: list(values) for key, values in (field_errors or {}).items()
        }
        self.headers = dict(headers) if headers else None


class RateLimitedError(AppError):
    def __init__(self, retry_after_seconds: int) -> None:
        safe_retry = max(1, retry_after_seconds)
        super().__init__(
            status_code=429,
            code="rate_limited",
            message="Too many attempts. Please wait a moment and try again.",
            headers={"Retry-After": str(safe_retry)},
        )


def build_error_payload(
    *,
    code: str,
    message: str,
    field_errors: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "field_errors": {key: list(values) for key, values in (field_errors or {}).items()},
        }
    }


def _http_status_code_name(status_code: int) -> str:
    if status_code == status.HTTP_401_UNAUTHORIZED:
        return "session_invalid"
    if status_code == status.HTTP_403_FORBIDDEN:
        return "forbidden"
    if status_code == status.HTTP_404_NOT_FOUND:
        return "not_found"
    if status_code == status.HTTP_429_TOO_MANY_REQUESTS:
        return "rate_limited"
    return f"http_{status_code}"


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_payload(
                code=exc.code,
                message=exc.message,
                field_errors=exc.field_errors,
            ),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_request_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        field_errors: dict[str, list[str]] = {}
        for err in exc.errors():
            loc = [str(part) for part in err.get("loc", ()) if part != "body"]
            field_name = loc[-1] if loc else "_request"
            err_type = str(err.get("type", ""))
            msg = str(err.get("msg", "Invalid value."))
            if err_type == "missing":
                msg = "This field is required."
            elif err_type == "extra_forbidden":
                msg = "This field cannot be modified."
            field_errors.setdefault(field_name, []).append(msg)

        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=build_error_payload(
                code="validation_error",
                message="Please correct the highlighted fields.",
                field_errors=field_errors,
            ),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_payload(
                code=_http_status_code_name(exc.status_code),
                message=detail,
            ),
            headers=dict(exc.headers) if exc.headers else None,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server error", exc_info=exc, extra={"event": "unhandled_error"})
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=build_error_payload(
                code="internal_error",
                message="An unexpected error occurred. Please try again later.",
            ),
        )
