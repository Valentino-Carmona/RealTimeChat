from __future__ import annotations

import base64
import binascii
import json
from datetime import UTC, datetime
from uuid import UUID

from app.modules.conversations.domain.errors import ConversationValidationError

MAX_CURSOR_LENGTH = 256


def encode_sidebar_cursor(effective_activity_at: datetime, conversation_id: UUID) -> str:
    if effective_activity_at.tzinfo is None:
        raise ValueError("effective_activity_at must be timezone-aware UTC datetime.")
    utc_dt = effective_activity_at.astimezone(UTC)
    payload = [utc_dt.isoformat(), str(conversation_id)]
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_sidebar_cursor(token: str) -> tuple[datetime, UUID]:
    if not token or not isinstance(token, str) or len(token) > MAX_CURSOR_LENGTH:
        raise ConversationValidationError({"cursor": ["Invalid pagination cursor."]})

    padded = token + "=" * (-len(token) % 4)
    try:
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        parsed = json.loads(raw.decode("utf-8"))
    except (binascii.Error, UnicodeDecodeError, ValueError) as exc:
        raise ConversationValidationError({"cursor": ["Invalid pagination cursor."]}) from exc

    if not isinstance(parsed, list) or len(parsed) != 2:
        raise ConversationValidationError({"cursor": ["Invalid pagination cursor."]})

    raw_ts, raw_id = parsed
    if not isinstance(raw_ts, str) or not isinstance(raw_id, str):
        raise ConversationValidationError({"cursor": ["Invalid pagination cursor."]})

    try:
        activity_dt = datetime.fromisoformat(raw_ts)
        conversation_id = UUID(raw_id)
    except ValueError as exc:
        raise ConversationValidationError({"cursor": ["Invalid pagination cursor."]}) from exc

    if activity_dt.tzinfo is None:
        raise ConversationValidationError({"cursor": ["Invalid pagination cursor."]})

    return activity_dt.astimezone(UTC), conversation_id
