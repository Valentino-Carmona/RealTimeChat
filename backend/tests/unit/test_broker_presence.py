from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from app.modules.realtime.infrastructure.in_memory_broker import InMemoryRealtimeBroker


class FakeWebSocket:
    def __init__(self, *, fail_send: bool = False) -> None:
        self.fail_send = fail_send
        self.sent: list[Any] = []
        self.closed_with: list[tuple[int, str | None]] = []

    async def send_json(self, data: Any) -> None:
        if self.fail_send:
            raise RuntimeError("socket disconnected")
        self.sent.append(data)

    async def close(self, code: int = 1000, reason: str | None = None) -> None:
        self.closed_with.append((code, reason))


def _future_expiry() -> datetime:
    return datetime.now(UTC) + timedelta(hours=1)


async def test_is_user_online_and_multi_session_unregister_callback() -> None:
    broker = InMemoryRealtimeBroker()
    offline_events: list[UUID] = []

    async def on_offline(user_id: UUID) -> None:
        offline_events.append(user_id)

    broker.set_offline_callback(on_offline)  # type: ignore[attr-defined]
    user_id = uuid4()
    s1 = uuid4()
    s2 = uuid4()

    assert broker.is_user_online(user_id) is False  # type: ignore[attr-defined]

    c1 = await broker.register_connection(
        websocket=FakeWebSocket(),
        user_id=user_id,
        session_id=s1,
        session_expires_at=_future_expiry(),
    )
    assert broker.is_user_online(user_id) is True  # type: ignore[attr-defined]

    c2 = await broker.register_connection(
        websocket=FakeWebSocket(),
        user_id=user_id,
        session_id=s2,
        session_expires_at=_future_expiry(),
    )
    assert broker.is_user_online(user_id) is True  # type: ignore[attr-defined]

    # Closing tab 1 while tab 2 remains open must keep user online and NOT invoke callback.
    await broker.unregister_connection(c1)
    assert broker.is_user_online(user_id) is True  # type: ignore[attr-defined]
    assert offline_events == []

    # Closing tab 2 drops active connections 1 -> 0 and invokes offline callback once.
    await broker.unregister_connection(c2)
    assert broker.is_user_online(user_id) is False  # type: ignore[attr-defined]
    assert offline_events == [user_id]

    # Double unregister is a no-op and must not invoke callback again.
    await broker.unregister_connection(c2)
    assert offline_events == [user_id]


async def test_offline_callback_invoked_by_disconnect_sessions() -> None:
    broker = InMemoryRealtimeBroker()
    offline_events: list[UUID] = []

    async def on_offline(user_id: UUID) -> None:
        offline_events.append(user_id)

    broker.set_offline_callback(on_offline)  # type: ignore[attr-defined]
    user_id = uuid4()
    session_id = uuid4()

    await broker.register_connection(
        websocket=FakeWebSocket(),
        user_id=user_id,
        session_id=session_id,
        session_expires_at=_future_expiry(),
    )
    await broker.disconnect_sessions([session_id])
    assert broker.is_user_online(user_id) is False  # type: ignore[attr-defined]
    assert offline_events == [user_id]


async def test_offline_callback_invoked_by_disconnect_user() -> None:
    broker = InMemoryRealtimeBroker()
    offline_events: list[UUID] = []

    async def on_offline(user_id: UUID) -> None:
        offline_events.append(user_id)

    broker.set_offline_callback(on_offline)  # type: ignore[attr-defined]
    user_id = uuid4()

    await broker.register_connection(
        websocket=FakeWebSocket(),
        user_id=user_id,
        session_id=uuid4(),
        session_expires_at=_future_expiry(),
    )
    await broker.register_connection(
        websocket=FakeWebSocket(),
        user_id=user_id,
        session_id=uuid4(),
        session_expires_at=_future_expiry(),
    )
    await broker.disconnect_user(user_id)
    assert broker.is_user_online(user_id) is False  # type: ignore[attr-defined]
    assert offline_events == [user_id]


async def test_offline_callback_invoked_by_close_connection() -> None:
    broker = InMemoryRealtimeBroker()
    offline_events: list[UUID] = []

    async def on_offline(user_id: UUID) -> None:
        offline_events.append(user_id)

    broker.set_offline_callback(on_offline)  # type: ignore[attr-defined]
    user_id = uuid4()
    conn_id = await broker.register_connection(
        websocket=FakeWebSocket(),
        user_id=user_id,
        session_id=uuid4(),
        session_expires_at=_future_expiry(),
    )
    await broker.close_connection(conn_id, code=1008, reason="Policy violation")
    assert broker.is_user_online(user_id) is False  # type: ignore[attr-defined]
    assert offline_events == [user_id]


async def test_offline_callback_invoked_by_deliver_eviction() -> None:
    broker = InMemoryRealtimeBroker()
    offline_events: list[UUID] = []

    async def on_offline(user_id: UUID) -> None:
        offline_events.append(user_id)

    broker.set_offline_callback(on_offline)  # type: ignore[attr-defined]
    user_id = uuid4()
    await broker.register_connection(
        websocket=FakeWebSocket(fail_send=True),
        user_id=user_id,
        session_id=uuid4(),
        session_expires_at=_future_expiry(),
    )
    delivered = await broker.publish_to_user(user_id, {"v": 1, "type": "pong", "payload": {}})
    assert delivered == 0
    assert broker.is_user_online(user_id) is False  # type: ignore[attr-defined]
    assert offline_events == [user_id]
