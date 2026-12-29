from __future__ import annotations

from app.core import rate_limit


def test_group_governance_rate_limit_rules() -> None:
    assert rate_limit.GROUP_MEMBER_REMOVE_USER_RULE == rate_limit.RateLimitRule(
        max_attempts=20,
        window_seconds=60,
    )
    assert rate_limit.GROUP_MEMBER_ROLE_USER_RULE == rate_limit.RateLimitRule(
        max_attempts=20,
        window_seconds=60,
    )
    assert rate_limit.GROUP_LEAVE_USER_RULE == rate_limit.RateLimitRule(
        max_attempts=15,
        window_seconds=60,
    )
    assert rate_limit.GROUP_SIDEBAR_REMOVE_USER_RULE == rate_limit.RateLimitRule(
        max_attempts=20,
        window_seconds=60,
    )
