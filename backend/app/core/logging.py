from __future__ import annotations

import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any

REDACTED = "[REDACTED]"

_SENSITIVE_KEY_PARTS = (
    "password",
    "secret",
    "token",
    "api_key",
    "apikey",
    "authorization",
    "reset_url",
    "recovery_url",
    "recovery_link",
    "html_content",
    "text_content",
    "message_body",
    "cookie",
    "ticket",
)

_STANDARD_LOG_ATTRS = frozenset(
    {
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "module",
        "msecs",
        "message",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "thread",
        "threadName",
        "taskName",
    }
)

_URL_TOKEN_PATTERN = re.compile(r"([?&](?:token|ticket)=)[^&\s\"']+", re.IGNORECASE)
_BEARER_PATTERN = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)
_JWT_PATTERN = re.compile(r"\beyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\b")


def _is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    return any(part in lowered for part in _SENSITIVE_KEY_PARTS)


def _redact_string(value: str) -> str:
    redacted = _URL_TOKEN_PATTERN.sub(rf"\1{REDACTED}", value)
    redacted = _BEARER_PATTERN.sub(rf"\1{REDACTED}", redacted)
    redacted = _JWT_PATTERN.sub(REDACTED, redacted)
    return redacted


def redact_sensitive_data(value: Any) -> Any:
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            if _is_sensitive_key(key_str):
                result[key_str] = REDACTED
            else:
                result[key_str] = redact_sensitive_data(v)
        return result
    if isinstance(value, list):
        return [redact_sensitive_data(item) for item in value]
    if isinstance(value, tuple):
        return [redact_sensitive_data(item) for item in value]
    if isinstance(value, str):
        return _redact_string(value)
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": _redact_string(record.getMessage()),
        }

        for key, value in record.__dict__.items():
            if key in _STANDARD_LOG_ATTRS:
                continue
            if _is_sensitive_key(key):
                payload[key] = REDACTED
            else:
                payload[key] = redact_sensitive_data(value)

        if record.exc_info:
            payload["exception"] = _redact_string(self.formatException(record.exc_info))

        return json.dumps(payload, default=str, ensure_ascii=False)


class QuerySecretRedactionFilter(logging.Filter):
    """Redact sensitive query parameters (e.g. ?ticket=, ?token=) in uvicorn.access logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = _redact_string(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(
                _redact_string(arg) if isinstance(arg, str) else arg for arg in record.args
            )
        elif isinstance(record.args, dict):
            record.args = {
                k: _redact_string(v) if isinstance(v, str) else v for k, v in record.args.items()
            }
        return True


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(level.upper())

    uvicorn_access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, QuerySecretRedactionFilter) for f in uvicorn_access.filters):
        uvicorn_access.addFilter(QuerySecretRedactionFilter())
