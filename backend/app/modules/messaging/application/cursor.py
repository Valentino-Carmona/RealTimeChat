from __future__ import annotations

import base64
import binascii
import json
from datetime import UTC, datetime

from app.modules.messaging.domain.errors import MessageValidationError

MAX_BIGINT_SEQ = (1 << 63) - 1
MAX_CURSOR_LENGTH = 256


def encode_message_cursor(created_at: datetime, seq: int) -> str:
    if created_at.tzinfo is None:
        raise ValueError("created_at must be timezone-aware UTC datetime.")
    utc_dt = created_at.astimezone(UTC)
    payload = {"created_at": utc_dt.isoformat(), "seq": seq}
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_message_cursor(token: str) -> tuple[datetime, int]:
    if not token or not isinstance(token, str) or len(token) > MAX_CURSOR_LENGTH:
        raise MessageValidationError({"before": ["Invalid pagination cursor."]})

    padded = token + "=" * (-len(token) % 4)
    try:
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        parsed = json.loads(raw.decode("utf-8"))
    except (binascii.Error, UnicodeDecodeError, ValueError) as exc:
        raise MessageValidationError({"before": ["Invalid pagination cursor."]}) from exc

    if not isinstance(parsed, dict):
        raise MessageValidationError({"before": ["Invalid pagination cursor."]})

    raw_created_at = parsed.get("created_at")
    raw_seq = parsed.get("seq")

    if not isinstance(raw_created_at, str):
        raise MessageValidationError({"before": ["Invalid pagination cursor."]})
    if (
        not isinstance(raw_seq, int)
        or isinstance(raw_seq, bool)
        or raw_seq < 1
        or raw_seq > MAX_BIGINT_SEQ
    ):
        raise MessageValidationError({"before": ["Invalid pagination cursor."]})

    try:
        created_at = datetime.fromisoformat(raw_created_at)
    except ValueError as exc:
        raise MessageValidationError({"before": ["Invalid pagination cursor."]}) from exc

    if created_at.tzinfo is None:
        raise MessageValidationError({"before": ["Invalid pagination cursor."]})

    return created_at.astimezone(UTC), raw_seq
