from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.modules.messaging.domain.errors import MessageValidationError

MAX_MESSAGE_LENGTH = 2000
MAX_SEARCH_QUERY_LENGTH = 200
MESSAGE_EDIT_DELETE_WINDOW = timedelta(minutes=15)


def validate_message_body(raw_body: str) -> str:
    if "\x00" in raw_body:
        raise MessageValidationError({"body": ["Message contains invalid characters."]})
    body = raw_body.strip()
    if len(body) == 0:
        raise MessageValidationError({"body": ["Message cannot be empty."]})
    if len(body) > MAX_MESSAGE_LENGTH:
        raise MessageValidationError({"body": ["Message cannot exceed 2,000 characters."]})
    return body


def is_within_edit_delete_window(created_at: datetime, server_now_utc: datetime) -> bool:
    created_utc = (
        created_at.replace(tzinfo=UTC) if created_at.tzinfo is None else created_at.astimezone(UTC)
    )
    now_utc = (
        server_now_utc.replace(tzinfo=UTC)
        if server_now_utc.tzinfo is None
        else server_now_utc.astimezone(UTC)
    )
    return now_utc <= created_utc + MESSAGE_EDIT_DELETE_WINDOW


def escape_like_literal(raw_query: str) -> str:
    return raw_query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
