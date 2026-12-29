from __future__ import annotations

from app.core import rate_limit
from app.modules.conversations.domain import validators


def test_group_rate_limit_rules_configured() -> None:
    assert rate_limit.GROUP_CREATE_USER_RULE.max_attempts == 10
    assert rate_limit.GROUP_CREATE_USER_RULE.window_seconds == 60

    assert rate_limit.GROUP_UPDATE_USER_RULE.max_attempts == 20
    assert rate_limit.GROUP_UPDATE_USER_RULE.window_seconds == 60

    assert rate_limit.GROUP_MEMBERS_ADD_USER_RULE.max_attempts == 20
    assert rate_limit.GROUP_MEMBERS_ADD_USER_RULE.window_seconds == 60


def test_validate_group_name_valid_boundaries_and_spaces() -> None:
    trimmed, errors = validators.validate_group_name("  A  ")
    assert trimmed == "A"
    assert errors == []

    # Preserves consecutive internal spaces verbatim
    trimmed, errors = validators.validate_group_name("  Study   Group  ")
    assert trimmed == "Study   Group"
    assert errors == []

    # Exact 100 Unicode code points including surrogate-pair emoji
    name_100 = "😀" * 100
    trimmed, errors = validators.validate_group_name(name_100)
    assert len(trimmed) == 100
    assert errors == []


def test_validate_group_name_rejects_invalid() -> None:
    for blank in ("", "   ", "\n\t"):
        _, errors = validators.validate_group_name(blank)
        assert errors

    # 101 Unicode code points
    _, errors = validators.validate_group_name("a" * 101)
    assert errors

    # Line breaks
    for bad in ("Line\nBreak", "Line\rBreak", "Line\u2028Break", "Line\u2029Break"):
        _, errors = validators.validate_group_name(bad)
        assert errors

    # Control / invisible / joiner-only characters
    for bad in ("Bad\x00Name", "Bad\u200bName", "\u200d\ufe0f"):
        _, errors = validators.validate_group_name(bad)
        assert errors


def test_validate_group_description_valid_and_clearing() -> None:
    for empty in (None, "", "   ", "\n\t"):
        normalized, errors = validators.validate_group_description(empty)
        assert normalized is None
        assert errors == []

    # Multi-line preserved; CRLF/CR normalized to LF; outer whitespace trimmed
    normalized, errors = validators.validate_group_description("  Line 1\r\nLine  2\rLine 3  ")
    assert normalized == "Line 1\nLine  2\nLine 3"
    assert errors == []

    # Exact 500 Unicode code points including emoji
    desc_500 = "🔥" * 500
    normalized, errors = validators.validate_group_description(desc_500)
    assert normalized == desc_500
    assert errors == []


def test_validate_group_description_rejects_invalid() -> None:
    _, errors = validators.validate_group_description("x" * 501)
    assert errors

    for bad in ("Bad\x00desc", "Bad\x07desc", "Bad\u200bdesc", "Bad\u202edesc"):
        _, errors = validators.validate_group_description(bad)
        assert errors
