from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from app.modules.realtime.infrastructure.in_memory_broker import InMemoryRealtimeBroker


class FakeWebSocket:
    def __init__(self, *, delay_seconds: float = 0.0, fail_on_send: bool = False) -> None:
        self.sent: list[dict[str, Any]] = []
        self.closed_codes: list[tuple[int, str | None]] = []
        self._delay_seconds = delay_seconds
        self._fail_on_send = fail_on_send

    async def send_json(self, data: Any) -> None:
        if self._delay_seconds > 0:
            await asyncio.sleep(self._delay_seconds)
        if self._fail_on_send:
            raise RuntimeError("Socket broken")
        self.sent.append(data)

    async def close(self, code: int = 1000, reason: str | None = None) -> None:
        self.closed_codes.append((code, reason))


async def test_multi_tab_publish_and_participant_isolation() -> None:
    broker = InMemoryRealtimeBroker(send_timeout_seconds=1.0)
    alice = uuid4()
    bob = uuid4()
    charlie = uuid4()
    future = datetime.now(UTC) + timedelta(hours=1)

    alice_tab1 = FakeWebSocket()
    alice_tab2 = FakeWebSocket()
    bob_tab1 = FakeWebSocket()
    charlie_tab1 = FakeWebSocket()

    c1 = await broker.register_connection(
        websocket=alice_tab1, user_id=alice, session_id=uuid4(), session_expires_at=future
    )
    await broker.register_connection(
        websocket=alice_tab2, user_id=alice, session_id=uuid4(), session_expires_at=future
    )
    await broker.register_connection(
        websocket=bob_tab1, user_id=bob, session_id=uuid4(), session_expires_at=future
    )
    await broker.register_connection(
        websocket=charlie_tab1, user_id=charlie, session_id=uuid4(), session_expires_at=future
    )
    assert broker.active_connection_count() == 4

    event = {"v": 1, "type": "message_created", "payload": {}}
    delivered = await broker.publish_to_users([alice, bob], event)
    assert delivered == 3
    assert alice_tab1.sent == [event]
    assert alice_tab2.sent == [event]
    assert bob_tab1.sent == [event]
    assert charlie_tab1.sent == []

    await broker.unregister_connection(c1)
    assert broker.active_connection_count() == 3
    assert await broker.publish_to_user(alice, event) == 1


async def test_disconnect_sessions_and_disconnect_user_close_with_4401() -> None:
    broker = InMemoryRealtimeBroker(send_timeout_seconds=1.0)
    alice = uuid4()
    session_a1 = uuid4()
    session_a2 = uuid4()
    future = datetime.now(UTC) + timedelta(hours=1)

    ws_a1_tab1 = FakeWebSocket()
    ws_a1_tab2 = FakeWebSocket()
    ws_a2_tab1 = FakeWebSocket()

    await broker.register_connection(
        websocket=ws_a1_tab1, user_id=alice, session_id=session_a1, session_expires_at=future
    )
    await broker.register_connection(
        websocket=ws_a1_tab2, user_id=alice, session_id=session_a1, session_expires_at=future
    )
    await broker.register_connection(
        websocket=ws_a2_tab1, user_id=alice, session_id=session_a2, session_expires_at=future
    )

    closed_count = await broker.disconnect_sessions([session_a1])
    assert closed_count == 2
    assert ws_a1_tab1.closed_codes == [(4401, "Session revoked")]
    assert ws_a1_tab2.closed_codes == [(4401, "Session revoked")]
    assert ws_a2_tab1.closed_codes == []
    assert broker.active_connection_count() == 1

    user_closed = await broker.disconnect_user(alice)
    assert user_closed == 1
    assert ws_a2_tab1.closed_codes == [(4401, "Session revoked")]
    assert broker.active_connection_count() == 0


async def test_per_send_session_expiry_drop_and_update_session_expiry() -> None:
    broker = InMemoryRealtimeBroker(send_timeout_seconds=1.0)
    user_id = uuid4()
    session_expired = uuid4()
    session_refreshed = uuid4()
    past = datetime.now(UTC) - timedelta(seconds=5)
    future = datetime.now(UTC) + timedelta(hours=2)

    ws_expired = FakeWebSocket()
    ws_refreshed = FakeWebSocket()

    await broker.register_connection(
        websocket=ws_expired,
        user_id=user_id,
        session_id=session_expired,
        session_expires_at=past,
    )
    await broker.register_connection(
        websocket=ws_refreshed,
        user_id=user_id,
        session_id=session_refreshed,
        session_expires_at=past,
    )

    await broker.update_session_expiry(session_refreshed, future)

    event = {"v": 1, "type": "read_state_updated", "payload": {}}
    delivered = await broker.publish_to_user(user_id, event)
    assert delivered == 1
    assert ws_expired.sent == []
    assert ws_expired.closed_codes == [(4401, "Session expired")]
    assert ws_refreshed.sent == [event]
    assert ws_refreshed.closed_codes == []
    assert broker.active_connection_count() == 1


async def test_send_timeout_and_send_error_evict_dead_sockets_without_blocking_others() -> None:
    broker = InMemoryRealtimeBroker(send_timeout_seconds=0.05)
    user_id = uuid4()
    future = datetime.now(UTC) + timedelta(hours=1)

    slow_ws = FakeWebSocket(delay_seconds=0.2)
    broken_ws = FakeWebSocket(fail_on_send=True)
    healthy_ws = FakeWebSocket()

    await broker.register_connection(
        websocket=slow_ws, user_id=user_id, session_id=uuid4(), session_expires_at=future
    )
    await broker.register_connection(
        websocket=broken_ws, user_id=user_id, session_id=uuid4(), session_expires_at=future
    )
    await broker.register_connection(
        websocket=healthy_ws, user_id=user_id, session_id=uuid4(), session_expires_at=future
    )

    event = {"v": 1, "type": "message_created", "payload": {}}
    delivered = await broker.publish_to_user(user_id, event)
    assert delivered == 1
    assert healthy_ws.sent == [event]
    assert slow_ws.sent == []
    assert broken_ws.sent == []
    assert broker.active_connection_count() == 1


async def test_send_to_connection_and_close_connection_are_serialized() -> None:
    class StrictSerialWebSocket:
        def __init__(self) -> None:
            self.in_flight = 0
            self.overlap_detected = False
            self.sent: list[dict[str, Any]] = []
            self.closed_codes: list[tuple[int, str | None]] = []

        async def send_json(self, data: Any) -> None:
            self.in_flight += 1
            if self.in_flight > 1:
                self.overlap_detected = True
            await asyncio.sleep(0.01)
            self.sent.append(data)
            self.in_flight -= 1

        async def close(self, code: int = 1000, reason: str | None = None) -> None:
            self.closed_codes.append((code, reason))

    broker = InMemoryRealtimeBroker(send_timeout_seconds=1.0)
    user_id = uuid4()
    ws = StrictSerialWebSocket()
    conn_id = await broker.register_connection(
        websocket=ws,
        user_id=user_id,
        session_id=uuid4(),
        session_expires_at=datetime.now(UTC) + timedelta(hours=1),
    )

    results = await asyncio.gather(
        broker.send_to_connection(conn_id, {"v": 1, "type": "pong", "payload": {}}),
        broker.publish_to_user(user_id, {"v": 1, "type": "message_created", "payload": {}}),
    )
    assert tuple(results) == (True, 1)
    assert ws.overlap_detected is False
    assert len(ws.sent) == 2

    await broker.close_connection(conn_id, code=1009, reason="Message too large")
    assert ws.closed_codes == [(1009, "Message too large")]
    assert broker.active_connection_count() == 0


async def test_connection_limits_per_user_session_and_global() -> None:
    import pytest

    from app.modules.realtime.domain.ports import ConnectionLimitExceededError

    broker = InMemoryRealtimeBroker(
        max_connections_per_user=3,
        max_connections_per_session=2,
        max_global_connections=4,
    )
    user_a = uuid4()
    user_b = uuid4()
    session_a1 = uuid4()
    session_a2 = uuid4()
    future = datetime.now(UTC) + timedelta(hours=1)

    await broker.register_connection(
        websocket=FakeWebSocket(),
        user_id=user_a,
        session_id=session_a1,
        session_expires_at=future,
    )
    await broker.register_connection(
        websocket=FakeWebSocket(),
        user_id=user_a,
        session_id=session_a1,
        session_expires_at=future,
    )
    assert broker.can_accept_connection(user_id=user_a, session_id=session_a1) is False
    with pytest.raises(ConnectionLimitExceededError):
        await broker.register_connection(
            websocket=FakeWebSocket(),
            user_id=user_a,
            session_id=session_a1,
            session_expires_at=future,
        )

    await broker.register_connection(
        websocket=FakeWebSocket(),
        user_id=user_a,
        session_id=session_a2,
        session_expires_at=future,
    )
    assert broker.can_accept_connection(user_id=user_a, session_id=uuid4()) is False
    with pytest.raises(ConnectionLimitExceededError):
        await broker.register_connection(
            websocket=FakeWebSocket(),
            user_id=user_a,
            session_id=uuid4(),
            session_expires_at=future,
        )

    await broker.register_connection(
        websocket=FakeWebSocket(),
        user_id=user_b,
        session_id=uuid4(),
        session_expires_at=future,
    )
    assert broker.can_accept_connection(user_id=uuid4(), session_id=uuid4()) is False
    with pytest.raises(ConnectionLimitExceededError):
        await broker.register_connection(
            websocket=FakeWebSocket(),
            user_id=uuid4(),
            session_id=uuid4(),
            session_expires_at=future,
        )
