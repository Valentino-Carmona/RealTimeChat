from __future__ import annotations

import ipaddress
import math
import time
from collections import OrderedDict, deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class RateLimitRule:
    max_attempts: int
    window_seconds: int


@dataclass(frozen=True, slots=True)
class RateLimitDecision:
    allowed: bool
    retry_after_seconds: int = 0


# Concrete default thresholds from research.md R-07 and contracts/rest-api.md.
REGISTER_IP_RULE = RateLimitRule(max_attempts=5, window_seconds=15 * 60)
LOGIN_IP_RULE = RateLimitRule(max_attempts=15, window_seconds=5 * 60)
LOGIN_FAIL_KEY_RULE = RateLimitRule(max_attempts=5, window_seconds=15 * 60)
RECOVERY_REQUEST_IP_RULE = RateLimitRule(max_attempts=5, window_seconds=15 * 60)
RECOVERY_REQUEST_EMAIL_RULE = RateLimitRule(max_attempts=3, window_seconds=15 * 60)
RECOVERY_VALIDATE_IP_RULE = RateLimitRule(max_attempts=20, window_seconds=15 * 60)
RECOVERY_CONFIRM_IP_RULE = RateLimitRule(max_attempts=10, window_seconds=15 * 60)
REFRESH_IP_RULE = RateLimitRule(max_attempts=30, window_seconds=5 * 60)
DIRECTORY_SEARCH_USER_RULE = RateLimitRule(max_attempts=30, window_seconds=60)
PROFILE_UPDATE_USER_RULE = RateLimitRule(max_attempts=10, window_seconds=60)
DM_OPEN_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)
MESSAGE_SEND_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=10)
WS_TICKET_USER_RULE = RateLimitRule(max_attempts=30, window_seconds=60)
SIDEBAR_SEARCH_USER_RULE = RateLimitRule(max_attempts=30, window_seconds=60)
CONVERSATION_READ_USER_RULE = RateLimitRule(max_attempts=60, window_seconds=10)
CONVERSATION_HIDE_USER_RULE = RateLimitRule(max_attempts=30, window_seconds=60)
CONVERSATION_CLEAR_USER_RULE = RateLimitRule(max_attempts=10, window_seconds=60)
USER_BLOCK_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)
USER_UNBLOCK_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)
USER_BLOCKS_LIST_USER_RULE = RateLimitRule(max_attempts=30, window_seconds=60)
MESSAGE_EDIT_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)
MESSAGE_DELETE_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)
MESSAGE_SEARCH_USER_RULE = RateLimitRule(max_attempts=30, window_seconds=60)
GROUP_CREATE_USER_RULE = RateLimitRule(max_attempts=10, window_seconds=60)
GROUP_UPDATE_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)
GROUP_MEMBERS_ADD_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)
GROUP_MEMBER_REMOVE_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)
GROUP_MEMBER_ROLE_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)
GROUP_LEAVE_USER_RULE = RateLimitRule(max_attempts=15, window_seconds=60)
GROUP_SIDEBAR_REMOVE_USER_RULE = RateLimitRule(max_attempts=20, window_seconds=60)
MESSAGE_DETAILS_USER_RULE = RateLimitRule(max_attempts=30, window_seconds=60)
TYPING_SIGNAL_USER_RULE = RateLimitRule(max_attempts=15, window_seconds=10)


class RateLimiter(Protocol):
    def check(self, key: str, rule: RateLimitRule) -> RateLimitDecision: ...

    def peek(self, key: str, rule: RateLimitRule) -> RateLimitDecision: ...

    def record_hit(self, key: str, rule: RateLimitRule) -> None: ...

    def reset(self, key: str) -> None: ...

    def reset_all(self) -> None: ...


def extract_client_ip(
    *,
    client_host: str | None,
    x_forwarded_for: str | None,
    trust_proxy_headers: bool,
    trusted_proxy_count: int = 1,
) -> str:
    if trust_proxy_headers and x_forwarded_for:
        parts = [part.strip() for part in x_forwarded_for.split(",") if part.strip()]
        if parts:
            hop_index = max(0, len(parts) - max(1, trusted_proxy_count))
            candidate = parts[hop_index]
            try:
                return str(ipaddress.ip_address(candidate))
            except ValueError:
                pass
    if client_host and client_host.strip():
        return client_host.strip()
    return "unknown"


class InMemoryRateLimiter:
    def __init__(
        self,
        *,
        max_keys: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_keys = max_keys
        self._clock = clock
        self._entries: OrderedDict[str, deque[float]] = OrderedDict()

    def _prune(self, bucket: deque[float], cutoff: float) -> None:
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

    def _ensure_capacity(self) -> None:
        while len(self._entries) > self._max_keys:
            self._entries.popitem(last=False)

    def _retry_after(self, bucket: deque[float], window_seconds: int, now: float) -> int:
        if not bucket:
            return 1
        remaining = (bucket[0] + window_seconds) - now
        return max(1, math.ceil(remaining))

    def peek(self, key: str, rule: RateLimitRule) -> RateLimitDecision:
        now = self._clock()
        bucket = self._entries.get(key)
        if bucket is None:
            return RateLimitDecision(allowed=True)
        self._prune(bucket, now - rule.window_seconds)
        if not bucket:
            self._entries.pop(key, None)
            return RateLimitDecision(allowed=True)
        self._entries.move_to_end(key)
        if len(bucket) >= rule.max_attempts:
            return RateLimitDecision(
                allowed=False,
                retry_after_seconds=self._retry_after(bucket, rule.window_seconds, now),
            )
        return RateLimitDecision(allowed=True)

    def record_hit(self, key: str, rule: RateLimitRule) -> None:
        now = self._clock()
        bucket = self._entries.get(key)
        if bucket is None:
            bucket = deque()
            self._entries[key] = bucket
        else:
            self._prune(bucket, now - rule.window_seconds)
            self._entries.move_to_end(key)
        bucket.append(now)
        self._ensure_capacity()

    def check(self, key: str, rule: RateLimitRule) -> RateLimitDecision:
        decision = self.peek(key, rule)
        if not decision.allowed:
            return decision
        self.record_hit(key, rule)
        return RateLimitDecision(allowed=True)

    def reset(self, key: str) -> None:
        self._entries.pop(key, None)

    def reset_all(self) -> None:
        self._entries.clear()
