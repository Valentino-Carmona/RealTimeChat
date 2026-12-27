from __future__ import annotations

import hashlib
import secrets
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

DEFAULT_WS_TICKET_TTL_SECONDS = 30.0
DEFAULT_MAX_WS_TICKETS = 10_000


def hash_ws_ticket(raw_ticket: str) -> str:
    return hashlib.sha256(raw_ticket.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class WsTicketRecord:
    token_hash: str
    user_id: UUID
    session_id: UUID
    session_expires_at: datetime
    expires_at: float


class InMemoryWsTicketStore:
    def __init__(
        self,
        *,
        ttl_seconds: float = DEFAULT_WS_TICKET_TTL_SECONDS,
        max_entries: int = DEFAULT_MAX_WS_TICKETS,
    ) -> None:
        self._ttl_seconds = ttl_seconds
        self._max_entries = max_entries
        self._entries: OrderedDict[str, WsTicketRecord] = OrderedDict()

    def _prune_expired(self, now_monotonic: float) -> None:
        expired_keys = [
            key for key, record in self._entries.items() if now_monotonic >= record.expires_at
        ]
        for key in expired_keys:
            self._entries.pop(key, None)

    def issue(
        self,
        *,
        user_id: UUID,
        session_id: UUID,
        session_expires_at: datetime,
        now_monotonic: float | None = None,
    ) -> str:
        now = time.monotonic() if now_monotonic is None else now_monotonic
        self._prune_expired(now)
        while len(self._entries) >= self._max_entries:
            self._entries.popitem(last=False)

        raw_ticket = secrets.token_urlsafe(32)
        token_hash = hash_ws_ticket(raw_ticket)
        self._entries[token_hash] = WsTicketRecord(
            token_hash=token_hash,
            user_id=user_id,
            session_id=session_id,
            session_expires_at=session_expires_at,
            expires_at=now + self._ttl_seconds,
        )
        return raw_ticket

    def consume(
        self,
        raw_ticket: str,
        *,
        now_monotonic: float | None = None,
    ) -> WsTicketRecord | None:
        if not raw_ticket:
            return None
        now = time.monotonic() if now_monotonic is None else now_monotonic
        token_hash = hash_ws_ticket(raw_ticket)
        record = self._entries.pop(token_hash, None)
        if record is None or now >= record.expires_at:
            return None
        return record
