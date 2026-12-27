from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.modules.conversations.application.cursor import (
    decode_sidebar_cursor,
    encode_sidebar_cursor,
)
from app.modules.conversations.domain.entities import format_message_preview
from app.modules.conversations.domain.errors import ConversationValidationError


def test_sidebar_cursor_round_trip_normalizes_to_utc() -> None:
    conv_id = uuid4()
    tz_plus_2 = timezone(timedelta(hours=2))
    local_dt = datetime(2026, 12, 26, 14, 15, 30, 123456, tzinfo=tz_plus_2)

    token = encode_sidebar_cursor(local_dt, conv_id)
    assert isinstance(token, str)
    assert "=" not in token

    decoded_dt, decoded_id = decode_sidebar_cursor(token)
    assert decoded_dt == local_dt.astimezone(UTC)
    assert decoded_dt.tzinfo == UTC
    assert decoded_id == conv_id


def test_sidebar_cursor_rejects_naive_datetime_on_encode() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        encode_sidebar_cursor(datetime(2026, 12, 26, 12, 0), uuid4())


@pytest.mark.parametrize(
    "bad_token",
    [
        "",
        "not-base64!!!",
        "e30",  # {}
        "W10",  # []
        "WyJub3QtYS1kYXRlIiwiMDEyMzQ1NjctODlhYi1jZGVmLTAxMjMtNDU2Nzg5YWJjZGVmIl0",
        "WyIyMDI2LTEyLTI2VDEyOjAwOjAwIiwiMDEyMzQ1NjctODlhYi1jZGVmLTAxMjMtNDU2Nzg5YWJjZGVmIl0",
        "WyIyMDI2LTEyLTI2VDEyOjAwOjAwWiIsIm5vdC1hLXV1aWQiXQ",
        "a" * 300,
    ],
)
def test_sidebar_cursor_rejects_malformed_tokens_with_422(bad_token: str) -> None:
    with pytest.raises(ConversationValidationError) as exc_info:
        decode_sidebar_cursor(bad_token)
    assert exc_info.value.status_code == 422


def test_format_message_preview_collapses_newlines_and_preserves_internal_spaces() -> None:
    assert format_message_preview(None) is None
    assert format_message_preview("") is None
    assert (
        format_message_preview("Line 1\r\nLine 2\rLine 3\nLine 4") == "Line 1 Line 2 Line 3 Line 4"
    )
    assert format_message_preview("Hello   world  again") == "Hello   world  again"


def test_format_message_preview_truncates_at_200_unicode_code_points() -> None:
    exact_200 = "a" * 200
    assert format_message_preview(exact_200) == exact_200

    over_200 = "😀" * 205
    preview = format_message_preview(over_200)
    assert preview is not None
    assert preview.endswith("…")
    assert len(preview) == 201  # 200 code points + ellipsis
    assert preview[:-1] == "😀" * 200
