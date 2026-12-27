from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.modules.realtime.infrastructure.ticket_store import InMemoryWsTicketStore


def test_issue_and_consume_ticket_single_use_and_hashed() -> None:
    store = InMemoryWsTicketStore(ttl_seconds=30.0, max_entries=100)
    user_id = uuid4()
    session_id = uuid4()
    session_expires_at = datetime.now(UTC) + timedelta(days=1)

    raw_ticket = store.issue(
        user_id=user_id,
        session_id=session_id,
        session_expires_at=session_expires_at,
        now_monotonic=100.0,
    )

    assert len(raw_ticket) >= 43  # 256-bit base64url token without padding
    expected_hash = hashlib.sha256(raw_ticket.encode("utf-8")).hexdigest()
    assert raw_ticket not in store._entries  # type: ignore[attr-defined]
    assert expected_hash in store._entries  # type: ignore[attr-defined]

    record = store.consume(raw_ticket, now_monotonic=110.0)
    assert record is not None
    assert record.token_hash == expected_hash
    assert record.user_id == user_id
    assert record.session_id == session_id
    assert record.session_expires_at == session_expires_at
    assert record.expires_at == 130.0

    # Single-use: second consume must return None
    assert store.consume(raw_ticket, now_monotonic=111.0) is None


def test_consume_rejects_expired_and_unknown_tickets() -> None:
    store = InMemoryWsTicketStore(ttl_seconds=30.0, max_entries=100)
    session_expires_at = datetime.now(UTC) + timedelta(days=1)

    raw_ticket = store.issue(
        user_id=uuid4(),
        session_id=uuid4(),
        session_expires_at=session_expires_at,
        now_monotonic=50.0,
    )

    assert store.consume("nonexistent-ticket", now_monotonic=60.0) is None
    assert store.consume("", now_monotonic=60.0) is None
    # Exactly at TTL expiry boundary -> expired
    assert store.consume(raw_ticket, now_monotonic=80.0) is None


def test_bounded_fifo_eviction_and_expired_pruning() -> None:
    store = InMemoryWsTicketStore(ttl_seconds=30.0, max_entries=3)
    session_expires_at = datetime.now(UTC) + timedelta(days=1)

    t1 = store.issue(
        user_id=uuid4(),
        session_id=uuid4(),
        session_expires_at=session_expires_at,
        now_monotonic=1.0,
    )
    t2 = store.issue(
        user_id=uuid4(),
        session_id=uuid4(),
        session_expires_at=session_expires_at,
        now_monotonic=2.0,
    )
    t3 = store.issue(
        user_id=uuid4(),
        session_id=uuid4(),
        session_expires_at=session_expires_at,
        now_monotonic=3.0,
    )
    t4 = store.issue(
        user_id=uuid4(),
        session_id=uuid4(),
        session_expires_at=session_expires_at,
        now_monotonic=4.0,
    )

    # t1 should have been evicted by FIFO when t4 was inserted
    assert len(store._entries) == 3  # type: ignore[attr-defined]
    assert store.consume(t1, now_monotonic=5.0) is None
    assert store.consume(t2, now_monotonic=5.0) is not None
    assert store.consume(t3, now_monotonic=5.0) is not None
    assert store.consume(t4, now_monotonic=5.0) is not None
