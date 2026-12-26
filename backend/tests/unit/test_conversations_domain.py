from __future__ import annotations

from uuid import UUID

import pytest

from app.modules.conversations.domain.entities import canonical_dm_pair, parse_identifier
from app.modules.conversations.domain.errors import (
    ConversationUnavailableError,
    SelfChatNotAllowedError,
)


def test_canonical_dm_pair_orders_low_before_high_symmetrically() -> None:
    user_a = UUID("00000000-0000-0000-0000-000000000001")
    user_b = UUID("00000000-0000-0000-0000-000000000002")

    assert canonical_dm_pair(user_a, user_b) == (user_a, user_b)
    assert canonical_dm_pair(user_b, user_a) == (user_a, user_b)

    low, high = canonical_dm_pair(user_b, user_a)
    assert low < high


def test_canonical_dm_pair_rejects_self_chat() -> None:
    user_a = UUID("550e8400-e29b-41d4-a716-446655440000")

    with pytest.raises(SelfChatNotAllowedError) as exc_info:
        canonical_dm_pair(user_a, user_a)

    err = exc_info.value
    assert err.status_code == 400
    assert err.code == "self_chat_not_allowed"
    assert err.message == "You cannot start a direct message with yourself."


def test_conversation_unavailable_error_contract() -> None:
    err = ConversationUnavailableError()
    assert err.status_code == 404
    assert err.code == "conversation_unavailable"
    assert err.message == "That conversation is not available."


def test_parse_identifier_returns_uuid_for_valid_string() -> None:
    raw = "550e8400-e29b-41d4-a716-446655440001"
    parsed = parse_identifier(raw)
    assert isinstance(parsed, UUID)
    assert parsed == UUID(raw)


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "not-a-uuid",
        "12345",
        "550e8400-e29b-41d4-a716-44665544000Z",
        "../../users/me",
    ],
)
def test_parse_identifier_maps_malformed_strings_to_conversation_unavailable(raw: str) -> None:
    with pytest.raises(ConversationUnavailableError) as exc_info:
        parse_identifier(raw)

    assert exc_info.value.status_code == 404
    assert exc_info.value.code == "conversation_unavailable"
    assert exc_info.value.message == "That conversation is not available."
