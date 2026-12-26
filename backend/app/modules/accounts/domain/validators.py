from __future__ import annotations

import re
import unicodedata

from email_validator import EmailNotValidError
from email_validator import validate_email as _ev_validate_email

RESERVED_USERNAMES: frozenset[str] = frozenset(
    {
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
)

_USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]{3,30}$")

_LINE_BREAK_CHARS = frozenset({"\r", "\n", "\v", "\f", "\u0085", "\u2028", "\u2029"})

_DISALLOWED_INVISIBLE_CHARS = frozenset(
    {
        "\u00ad",
        "\u034f",
        "\u180e",
        "\u200b",
        "\u200c",
        "\u200e",
        "\u200f",
        "\u202a",
        "\u202b",
        "\u202c",
        "\u202d",
        "\u202e",
        *(chr(cp) for cp in range(0x2060, 0x2070)),
        "\ufeff",
    }
)

_EMOJI_JOIN_CHARS = frozenset({"\u200d", "\ufe0f"})


def _is_disallowed_display_name_char(ch: str) -> bool:
    if ch in _LINE_BREAK_CHARS or ch in _DISALLOWED_INVISIBLE_CHARS:
        return True
    category = unicodedata.category(ch)
    return category in {"Cc", "Zl", "Zp"}


def validate_display_name(raw: str) -> tuple[str, list[str]]:
    trimmed = raw.strip()
    errors: list[str] = []

    if not trimmed:
        errors.append("Display name must be between 1 and 50 characters.")
        return trimmed, errors

    length = len(trimmed)
    if length > 50:
        errors.append("Display name must be between 1 and 50 characters.")

    if any(_is_disallowed_display_name_char(ch) for ch in trimmed):
        errors.append(
            "Display name cannot contain line breaks, control characters, or invisible characters."
        )
    elif all(ch in _EMOJI_JOIN_CHARS for ch in trimmed):
        errors.append("Display name must include at least one visible character.")

    return trimmed, errors


def validate_username(raw: str) -> tuple[str, list[str]]:
    errors: list[str] = []

    if any(ch.isspace() for ch in raw):
        errors.append(
            "Username must be 3 to 30 characters and contain only letters, numbers, "
            "underscores, or hyphens, with no spaces."
        )
        return raw, errors

    if raw.lower() in RESERVED_USERNAMES:
        errors.append("This username is reserved and cannot be used.")
        return raw, errors

    if not _USERNAME_PATTERN.fullmatch(raw):
        errors.append(
            "Username must be 3 to 30 characters and contain only letters, numbers, "
            "underscores, or hyphens."
        )
        return raw, errors

    return raw, errors


def validate_email(raw: str) -> tuple[str, list[str]]:
    trimmed = raw.strip()
    errors: list[str] = []

    if not trimmed:
        errors.append("Please enter a valid email address.")
        return trimmed, errors

    if any(ch.isspace() for ch in trimmed) or len(trimmed) > 254:
        errors.append("Please enter a valid email address.")
        return trimmed, errors

    try:
        _ev_validate_email(
            trimmed,
            check_deliverability=False,
            test_environment=False,
            allow_smtputf8=False,
        )
    except EmailNotValidError:
        errors.append("Please enter a valid email address.")

    return trimmed, errors


def _is_visible_non_whitespace_symbol(ch: str) -> bool:
    if ch.isascii() and ch.isalnum():
        return False
    if ch.isspace():
        return False
    category = unicodedata.category(ch)
    return category not in {"Cc", "Cf", "Zl", "Zp", "Zs"}


def validate_password(raw: str) -> list[str]:
    errors: list[str] = []
    length = len(raw)

    if length < 8 or length > 128:
        errors.append("Password must be between 8 and 128 characters long.")
    if not any("A" <= ch <= "Z" for ch in raw):
        errors.append("Password must include at least one uppercase letter (A-Z).")
    if not any("a" <= ch <= "z" for ch in raw):
        errors.append("Password must include at least one lowercase letter (a-z).")
    if not any("0" <= ch <= "9" for ch in raw):
        errors.append("Password must include at least one digit (0-9).")
    if not any(_is_visible_non_whitespace_symbol(ch) for ch in raw):
        errors.append("Password must include at least one visible symbol.")

    return errors


def validate_password_reset(new_password: str, confirm_password: str) -> dict[str, list[str]]:
    field_errors: dict[str, list[str]] = {}
    pw_errors = validate_password(new_password)
    if pw_errors:
        field_errors["new_password"] = pw_errors
    if confirm_password != new_password:
        field_errors["confirm_password"] = ["Passwords do not match."]
    return field_errors
