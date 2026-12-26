from __future__ import annotations

import pytest

from app.modules.accounts.domain.validators import (
    RESERVED_USERNAMES,
    validate_display_name,
    validate_email,
    validate_password,
    validate_password_reset,
    validate_username,
)

EXPECTED_RESERVED = {
    "admin",
    "administrator",
    "api",
    "app",
    "auth",
    "billing",
    "chat",
    "config",
    "contact",
    "delete",
    "edit",
    "help",
    "home",
    "info",
    "login",
    "logout",
    "me",
    "mod",
    "moderator",
    "new",
    "null",
    "official",
    "owner",
    "profile",
    "realtimechat",
    "register",
    "reset",
    "root",
    "search",
    "security",
    "settings",
    "signin",
    "signout",
    "signup",
    "staff",
    "static",
    "support",
    "sys",
    "system",
    "team",
    "undefined",
    "user",
    "users",
    "web",
    "ws",
}


def test_reserved_usernames_matches_authoritative_list() -> None:
    assert len(EXPECTED_RESERVED) == 45
    assert frozenset(EXPECTED_RESERVED) == RESERVED_USERNAMES


# --- INV-1: Display name ---


def test_display_name_trims_outer_whitespace_and_preserves_internal_spaces() -> None:
    value, errors = validate_display_name("  Alex  Rivera  ")
    assert errors == []
    assert value == "Alex  Rivera"


def test_display_name_accepts_unicode_emojis_and_boundaries() -> None:
    for raw, expected in [
        ("A", "A"),
        ("  " + ("x" * 50) + "  ", "x" * 50),
        ("Sofía Méndez", "Sofía Méndez"),
        ("Alex 👋", "Alex 👋"),
        ("Dev 👩‍💻", "Dev 👩‍💻"),
        ("Heart ❤️", "Heart ❤️"),
        ("🙂" * 50, "🙂" * 50),
    ]:
        value, errors = validate_display_name(raw)
        assert errors == [], f"Unexpected errors for {raw!r}: {errors}"
        assert value == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "\t  ",
        "x" * 51,
        "🙂" * 51,
        "Alex\nRivera",
        "Alex\rRivera",
        "Alex\tRivera",
        "Alex\u0085Rivera",
        "Alex\u2028Rivera",
        "Alex\u2029Rivera",
        "Alex\u200bRivera",
        "Alex\u200cRivera",
        "Alex\u200eRivera",
        "Alex\u202eRivera",
        "Alex\ufeffRivera",
        "Alex\u00adRivera",
        "\u200d",
        "\ufe0f",
        "\u200d\ufe0f",
    ],
)
def test_display_name_rejects_invalid_values(raw: str) -> None:
    _value, errors = validate_display_name(raw)
    assert len(errors) >= 1


# --- INV-2: Username ---


@pytest.mark.parametrize("raw", ["abc", "Alex_Rivera-9", "a" * 30, "123", "___"])
def test_username_accepts_valid_and_preserves_casing(raw: str) -> None:
    value, errors = validate_username(raw)
    assert errors == []
    assert value == raw


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "ab",
        "a" * 31,
        " alex",
        "alex ",
        "al ex",
        "alex\trivera",
        "alex.rivera",
        "alex@example.com",
        "álvaro",
    ],
)
def test_username_rejects_invalid_format_and_whitespace(raw: str) -> None:
    _value, errors = validate_username(raw)
    assert len(errors) >= 1


@pytest.mark.parametrize("reserved", sorted(EXPECTED_RESERVED))
def test_username_rejects_all_reserved_names_case_insensitively(reserved: str) -> None:
    for variant in (reserved, reserved.upper(), reserved.title()):
        _value, errors = validate_username(variant)
        assert errors == ["This username is reserved and cannot be used."]


# --- INV-3: Email ---


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Alex@Example.com", "Alex@Example.com"),
        ("  User.Name+tag@Sub.Domain.Org  ", "User.Name+tag@Sub.Domain.Org"),
    ],
)
def test_email_accepts_valid_and_preserves_original_casing(raw: str, expected: str) -> None:
    value, errors = validate_email(raw)
    assert errors == []
    assert value == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "not-an-email",
        "alex@ example.com",
        "al ex@example.com",
        "alex@",
        "@example.com",
        "\u0130@example.com",
        "jos\u00e9@example.com",
        ("a" * 245) + "@example.com",
    ],
)
def test_email_rejects_invalid_values(raw: str) -> None:
    _value, errors = validate_email(raw)
    assert len(errors) >= 1


# --- INV-4: Password ---


@pytest.mark.parametrize(
    "raw",
    [
        "Ab1!wxyz",
        "Ab1!wxyz ",
        " Str0ng!a",
        "A" + ("b" * 124) + "1!x",
        "Ab1!🙂xyz",
        "Ab1€wxyz",
    ],
)
def test_password_accepts_valid_untrimmed_passwords(raw: str) -> None:
    assert validate_password(raw) == []


def test_password_rejects_boundaries_and_whitespace_only_symbol() -> None:
    assert len(validate_password("Ab1!xyz")) >= 1  # 7 chars
    assert len(validate_password("A" + ("b" * 125) + "1!x")) >= 1  # 129 chars
    assert len(validate_password("Abcdefg1 ")) >= 1  # whitespace != symbol
    assert validate_password("Abcdefg1! ") == []  # symbol + trailing whitespace allowed
    assert len(validate_password("Ab1\u200bwxyz")) >= 1  # invisible char != symbol


def test_password_returns_all_failing_rules_simultaneously() -> None:
    errors = validate_password("abc")
    assert len(errors) >= 4


def test_password_reset_checks_confirmation_verbatim_without_trimming() -> None:
    assert validate_password_reset("Ab1!wxyz", "Ab1!wxyz") == {}
    assert "confirm_password" in validate_password_reset("Ab1!wxyz ", "Ab1!wxyz")
    result = validate_password_reset("abc", "xyz")
    assert "new_password" in result
    assert "confirm_password" in result
