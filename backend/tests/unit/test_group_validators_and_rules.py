from __future__ import annotations

from app.core import rate_limit


def test_group_rate_limit_rules_configured() -> None:
    assert rate_limit.GROUP_CREATE_USER_RULE.max_attempts == 10
    assert rate_limit.GROUP_CREATE_USER_RULE.window_seconds == 60

    assert rate_limit.GROUP_UPDATE_USER_RULE.max_attempts == 20
    assert rate_limit.GROUP_UPDATE_USER_RULE.window_seconds == 60

    assert rate_limit.GROUP_MEMBERS_ADD_USER_RULE.max_attempts == 20
    assert rate_limit.GROUP_MEMBERS_ADD_USER_RULE.window_seconds == 60
