from __future__ import annotations

import pytest

from app.core.rate_limit import (
    InMemoryRateLimiter,
    RateLimitRule,
    extract_client_ip,
)


class _FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_rate_limiter_allows_within_limit_and_blocks_with_retry_after() -> None:
    clock = _FakeClock()
    limiter = InMemoryRateLimiter(clock=clock)
    rule = RateLimitRule(max_attempts=3, window_seconds=60)

    assert limiter.check("register:1.2.3.4", rule).allowed is True
    assert limiter.check("register:1.2.3.4", rule).allowed is True
    clock.advance(10)
    assert limiter.check("register:1.2.3.4", rule).allowed is True

    blocked = limiter.check("register:1.2.3.4", rule)
    assert blocked.allowed is False
    assert blocked.retry_after_seconds == 50

    clock.advance(51)
    assert limiter.check("register:1.2.3.4", rule).allowed is True


def test_rate_limiter_composite_key_and_reset_on_login_success() -> None:
    clock = _FakeClock()
    limiter = InMemoryRateLimiter(clock=clock)
    rule = RateLimitRule(max_attempts=2, window_seconds=900)

    key = "login_fail:1.2.3.4:alex_rivera"
    limiter.record_hit(key, rule)
    limiter.record_hit(key, rule)

    blocked = limiter.peek(key, rule)
    assert blocked.allowed is False
    assert blocked.retry_after_seconds >= 1

    # Different normalized identifier is independent
    assert limiter.peek("login_fail:1.2.3.4:other_user", rule).allowed is True

    # Reset clears only that key
    limiter.reset(key)
    assert limiter.peek(key, rule).allowed is True


def test_rate_limiter_counts_unknown_and_known_identifiers_symmetrically() -> None:
    clock = _FakeClock()
    limiter = InMemoryRateLimiter(clock=clock)
    rule = RateLimitRule(max_attempts=2, window_seconds=900)

    for identifier in ("known@example.com", "unknown@example.com"):
        key = f"recovery_email:{identifier}"
        assert limiter.check(key, rule).allowed is True
        assert limiter.check(key, rule).allowed is True
        blocked = limiter.check(key, rule)
        assert blocked.allowed is False
        assert blocked.retry_after_seconds == 900


def test_rate_limiter_evicts_lru_keys_above_max_keys() -> None:
    clock = _FakeClock()
    limiter = InMemoryRateLimiter(max_keys=3, clock=clock)
    rule = RateLimitRule(max_attempts=1, window_seconds=60)

    assert limiter.check("k1", rule).allowed is True
    clock.advance(1)
    assert limiter.check("k2", rule).allowed is True
    clock.advance(1)
    assert limiter.check("k3", rule).allowed is True
    # Touch k1 so k2 becomes the least recently used
    clock.advance(1)
    assert limiter.check("k1", rule).allowed is False

    # Adding k4 must evict k2 while retaining k1 and k3
    clock.advance(1)
    assert limiter.check("k4", rule).allowed is True
    assert len(limiter._entries) == 3
    assert limiter.check("k2", rule).allowed is True


def test_rate_limiter_reset_all_clears_state() -> None:
    limiter = InMemoryRateLimiter()
    rule = RateLimitRule(max_attempts=1, window_seconds=60)
    assert limiter.check("k1", rule).allowed is True
    assert limiter.check("k1", rule).allowed is False

    limiter.reset_all()
    assert limiter.check("k1", rule).allowed is True


@pytest.mark.parametrize(
    ("trust_proxy", "forwarded_for", "trusted_proxy_count", "client_host", "expected"),
    [
        (False, "203.0.113.10, 10.0.0.1", 1, "127.0.0.1", "127.0.0.1"),
        (True, "1.2.3.4, 198.51.100.10", 1, "127.0.0.1", "198.51.100.10"),
        (True, "1.2.3.4, 198.51.100.10, 10.0.0.2", 2, "127.0.0.1", "198.51.100.10"),
        (True, "198.51.100.10", 2, "127.0.0.1", "198.51.100.10"),
        (True, "not-an-ip", 1, "127.0.0.1", "127.0.0.1"),
        (True, "   ", 1, "127.0.0.1", "127.0.0.1"),
        (True, None, 1, "198.51.100.7", "198.51.100.7"),
        (False, None, 1, None, "unknown"),
    ],
)
def test_extract_client_ip_respects_trust_proxy_headers(
    trust_proxy: bool,
    forwarded_for: str | None,
    trusted_proxy_count: int,
    client_host: str | None,
    expected: str,
) -> None:
    assert (
        extract_client_ip(
            client_host=client_host,
            x_forwarded_for=forwarded_for,
            trust_proxy_headers=trust_proxy,
            trusted_proxy_count=trusted_proxy_count,
        )
        == expected
    )
