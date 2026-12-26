from __future__ import annotations

import base64
import json
from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.modules.messaging.application.cursor import (
    decode_message_cursor,
    encode_message_cursor,
)
from app.modules.messaging.domain.errors import MessageValidationError
from app.modules.messaging.domain.validators import (
    MAX_MESSAGE_LENGTH,
    validate_message_body,
)


def test_max_message_length_constant() -> None:
    assert MAX_MESSAGE_LENGTH == 2000


def test_validate_message_body_trims_outer_whitespace_and_preserves_internal() -> None:
    raw = "  hello   world\nline 2\tindented  \n"
    assert validate_message_body(raw) == "hello   world\nline 2\tindented"


def test_validate_message_body_preserves_literal_formatting_symbols() -> None:
    raw = "*hello* _italic_ ~strike~ `code` # title https://example.com"
    assert validate_message_body(raw) == raw


@pytest.mark.parametrize("raw", ["", "   ", "\t\t", "\n\r\n", "  \n\t  "])
def test_validate_message_body_rejects_empty_or_whitespace_only(raw: str) -> None:
    with pytest.raises(MessageValidationError) as exc_info:
        validate_message_body(raw)
    err = exc_info.value
    assert err.status_code == 422
    assert err.code == "validation_error"
    assert err.field_errors == {"body": ["Message cannot be empty."]}


def test_validate_message_body_accepts_single_code_point_and_emoji() -> None:
    assert validate_message_body("a") == "a"
    assert validate_message_body("👋") == "👋"


def test_validate_message_body_accepts_exact_2000_code_points_including_emojis() -> None:
    body = "👋" * 2000
    assert len(body) == 2000
    assert validate_message_body(body) == body


def test_validate_message_body_rejects_2001_code_points() -> None:
    body = "👋" * 2001
    with pytest.raises(MessageValidationError) as exc_info:
        validate_message_body(body)
    err = exc_info.value
    assert err.status_code == 422
    assert err.code == "validation_error"
    assert err.field_errors == {"body": ["Message cannot exceed 2,000 characters."]}


def test_validate_message_body_trims_before_length_check() -> None:
    body = "  " + ("a" * 2000) + "\n"
    assert validate_message_body(body) == "a" * 2000


@pytest.mark.parametrize("raw", ["\x00", "hello\x00world", "\x00abc", "abc\x00"])
def test_validate_message_body_rejects_nul_byte(raw: str) -> None:
    with pytest.raises(MessageValidationError) as exc_info:
        validate_message_body(raw)
    err = exc_info.value
    assert err.status_code == 422
    assert err.code == "validation_error"
    assert err.field_errors == {"body": ["Message contains invalid characters."]}


def test_cursor_round_trip_preserves_utc_timestamp_and_seq() -> None:
    ts = datetime(2026, 12, 26, 14, 5, 12, 345678, tzinfo=UTC)
    token = encode_message_cursor(ts, 42)
    assert isinstance(token, str)
    assert token

    decoded_ts, decoded_seq = decode_message_cursor(token)
    assert decoded_ts == ts
    assert decoded_ts.tzinfo == UTC
    assert decoded_seq == 42


def test_cursor_normalizes_non_utc_offset_to_utc() -> None:
    tz_plus_2 = timezone(timedelta(hours=2))
    ts = datetime(2026, 12, 26, 16, 5, 12, tzinfo=tz_plus_2)
    token = encode_message_cursor(ts, 7)
    decoded_ts, decoded_seq = decode_message_cursor(token)
    assert decoded_ts == datetime(2026, 12, 26, 14, 5, 12, tzinfo=UTC)
    assert decoded_seq == 7


@pytest.mark.parametrize(
    "bad_cursor",
    [
        "",
        "not-valid-base64!!!",
        base64.urlsafe_b64encode(b"not-json").decode("ascii").rstrip("="),
        base64.urlsafe_b64encode(json.dumps(["a", 1]).encode()).decode("ascii").rstrip("="),
        base64.urlsafe_b64encode(json.dumps({"seq": 1}).encode()).decode("ascii").rstrip("="),
        base64.urlsafe_b64encode(json.dumps({"created_at": "2026-12-26T14:05:12Z"}).encode())
        .decode("ascii")
        .rstrip("="),
        base64.urlsafe_b64encode(json.dumps({"created_at": "not-an-iso", "seq": 1}).encode())
        .decode("ascii")
        .rstrip("="),
        base64.urlsafe_b64encode(
            json.dumps({"created_at": "2026-12-26T14:05:12Z", "seq": 0}).encode()
        )
        .decode("ascii")
        .rstrip("="),
        base64.urlsafe_b64encode(
            json.dumps({"created_at": "2026-12-26T14:05:12Z", "seq": -5}).encode()
        )
        .decode("ascii")
        .rstrip("="),
        base64.urlsafe_b64encode(
            json.dumps({"created_at": "2026-12-26T14:05:12Z", "seq": "42"}).encode()
        )
        .decode("ascii")
        .rstrip("="),
        base64.urlsafe_b64encode(
            json.dumps({"created_at": "2026-12-26T14:05:12Z", "seq": True}).encode()
        )
        .decode("ascii")
        .rstrip("="),
        base64.urlsafe_b64encode(
            json.dumps({"created_at": "2026-12-26T14:05:12", "seq": 1}).encode()
        )
        .decode("ascii")
        .rstrip("="),
        base64.urlsafe_b64encode(
            json.dumps({"created_at": "2026-12-26T14:05:12Z", "seq": (1 << 63)}).encode()
        )
        .decode("ascii")
        .rstrip("="),
        base64.urlsafe_b64encode(
            json.dumps({"created_at": "2026-12-26T14:05:12Z", "seq": 10**30}).encode()
        )
        .decode("ascii")
        .rstrip("="),
        "A" * 257,
    ],
)
def test_decode_message_cursor_rejects_malformed_values(bad_cursor: str) -> None:
    with pytest.raises(MessageValidationError) as exc_info:
        decode_message_cursor(bad_cursor)
    err = exc_info.value
    assert err.status_code == 422
    assert err.code == "validation_error"
    assert "before" in err.field_errors


def test_decode_message_cursor_accepts_max_bigint_seq() -> None:
    ts = datetime(2026, 12, 26, 14, 5, 12, tzinfo=UTC)
    max_seq = (1 << 63) - 1
    token = encode_message_cursor(ts, max_seq)
    decoded_ts, decoded_seq = decode_message_cursor(token)
    assert decoded_ts == ts
    assert decoded_seq == max_seq
