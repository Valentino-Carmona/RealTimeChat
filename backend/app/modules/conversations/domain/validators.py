from __future__ import annotations

import unicodedata

from app.modules.accounts.domain.validators import (
    _DISALLOWED_INVISIBLE_CHARS,
    _EMOJI_JOIN_CHARS,
    _LINE_BREAK_CHARS,
)

GROUP_NAME_MIN_LENGTH = 1
GROUP_NAME_MAX_LENGTH = 100
GROUP_DESCRIPTION_MAX_LENGTH = 500
GROUP_MIN_PARTICIPANTS = 2
GROUP_MAX_PARTICIPANTS = 100


def _is_disallowed_group_name_char(ch: str) -> bool:
    if ch in _LINE_BREAK_CHARS or ch in _DISALLOWED_INVISIBLE_CHARS:
        return True
    category = unicodedata.category(ch)
    return category in {"Cc", "Zl", "Zp"}


def _is_disallowed_group_description_char(ch: str) -> bool:
    if ch in {"\n", "\t"}:
        return False
    if ch in _LINE_BREAK_CHARS or ch in _DISALLOWED_INVISIBLE_CHARS:
        return True
    category = unicodedata.category(ch)
    return category in {"Cc", "Zl", "Zp"}


def validate_group_name(raw: str) -> tuple[str, list[str]]:
    trimmed = raw.strip()
    errors: list[str] = []

    if not trimmed:
        errors.append("Group name must be between 1 and 100 characters.")
        return trimmed, errors

    if len(trimmed) > GROUP_NAME_MAX_LENGTH:
        errors.append("Group name must be between 1 and 100 characters.")

    if any(_is_disallowed_group_name_char(ch) for ch in trimmed):
        errors.append(
            "Group name cannot contain line breaks, control characters, or invisible characters."
        )
    elif all(ch in _EMOJI_JOIN_CHARS for ch in trimmed):
        errors.append("Group name must include at least one visible character.")

    return trimmed, errors


def validate_group_description(raw: str | None) -> tuple[str | None, list[str]]:
    if raw is None:
        return None, []

    normalized_newlines = raw.replace("\r\n", "\n").replace("\r", "\n")
    trimmed = normalized_newlines.strip()
    if not trimmed:
        return None, []

    errors: list[str] = []
    if len(trimmed) > GROUP_DESCRIPTION_MAX_LENGTH:
        errors.append("Group description must be at most 500 characters.")

    if any(_is_disallowed_group_description_char(ch) for ch in trimmed):
        errors.append(
            "Group description cannot contain control characters or invisible characters."
        )

    return trimmed, errors
