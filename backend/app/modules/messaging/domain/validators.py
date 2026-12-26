from __future__ import annotations

from app.modules.messaging.domain.errors import MessageValidationError

MAX_MESSAGE_LENGTH = 2000


def validate_message_body(raw_body: str) -> str:
    if "\x00" in raw_body:
        raise MessageValidationError({"body": ["Message contains invalid characters."]})
    body = raw_body.strip()
    if len(body) == 0:
        raise MessageValidationError({"body": ["Message cannot be empty."]})
    if len(body) > MAX_MESSAGE_LENGTH:
        raise MessageValidationError({"body": ["Message cannot exceed 2,000 characters."]})
    return body
