from __future__ import annotations

import pytest

from app.modules.accounts.domain.entities import (
    MAX_DIRECTORY_RESULTS,
    DirectoryUserEntry,
    escape_like_literal,
    normalize_directory_query,
)
from app.modules.accounts.domain.errors import AccountValidationError


class TestDirectorySearchNormalization:
    def test_max_directory_results_is_20(self) -> None:
        assert MAX_DIRECTORY_RESULTS == 20

    @pytest.mark.parametrize("raw", ["", "   ", "\t\n  ", "@", "  @  "])
    def test_empty_whitespace_or_lone_at_returns_none(self, raw: str) -> None:
        assert normalize_directory_query(raw) is None

    @pytest.mark.parametrize("raw", ["\x00", "a\x00b", "@alice\x00"])
    def test_nul_byte_raises_validation_error(self, raw: str) -> None:
        with pytest.raises(AccountValidationError) as exc_info:
            normalize_directory_query(raw)
        assert exc_info.value.status_code == 422
        assert exc_info.value.code == "validation_error"
        assert exc_info.value.field_errors == {"q": ["Search query contains invalid characters."]}

    def test_trims_outer_whitespace_and_preserves_internal_spaces(self) -> None:
        normalized = normalize_directory_query("  Marco  Diaz  ")
        assert normalized is not None
        assert normalized.term == "marco  diaz"
        assert normalized.username_only is False
        assert normalized.like_pattern == "%marco  diaz%"

    def test_single_leading_at_enables_username_only_mode(self) -> None:
        normalized = normalize_directory_query("  @Sofia_2026  ")
        assert normalized is not None
        assert normalized.term == "sofia_2026"
        assert normalized.username_only is True
        assert normalized.like_pattern == "%sofia\\_2026%"

    def test_double_leading_at_strips_only_one_at(self) -> None:
        normalized = normalize_directory_query("@@sofia")
        assert normalized is not None
        assert normalized.term == "@sofia"
        assert normalized.username_only is True
        assert normalized.like_pattern == "%@sofia%"

    @pytest.mark.parametrize(
        ("raw", "expected_escaped"),
        [
            ("\\", "\\\\"),
            ("%", "\\%"),
            ("_", "\\_"),
            ("a_b%c\\d", "a\\_b\\%c\\\\d"),
        ],
    )
    def test_escapes_like_wildcards_literally(self, raw: str, expected_escaped: str) -> None:
        assert escape_like_literal(raw) == expected_escaped
        normalized = normalize_directory_query(raw)
        assert normalized is not None
        assert normalized.like_pattern == f"%{expected_escaped}%"

    @pytest.mark.parametrize("char", [".", "*", "+", "?", "[", "(", "^", "$"])
    def test_regex_special_chars_remain_literal(self, char: str) -> None:
        normalized = normalize_directory_query(char)
        assert normalized is not None
        assert normalized.term == char
        assert normalized.like_pattern == f"%{char}%"
        assert normalized.username_only is False

    def test_directory_user_entry_holds_public_fields_only(self) -> None:
        from uuid import uuid4

        user_id = uuid4()
        entry = DirectoryUserEntry(
            id=user_id,
            display_name="Marco  Diaz",
            username="Marco_D",
        )
        assert entry.id == user_id
        assert entry.display_name == "Marco  Diaz"
        assert entry.username == "Marco_D"
