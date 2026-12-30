from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest


def _load_tracker_module() -> object:
    from app.modules.realtime.infrastructure import typing_tracker

    return typing_tracker


async def test_start_refresh_preserves_started_at_and_deterministic_order() -> None:
    module = _load_tracker_module()
    tracker = module.InMemoryTypingTracker(ttl_seconds=5.0)  # type: ignore[attr-defined]
    conv_id = uuid4()
    u1 = UUID(int=2)
    u2 = UUID(int=1)

    t0 = datetime(2026, 12, 30, 14, 0, 0, tzinfo=UTC)
    t1 = t0 + timedelta(seconds=1)
    t2 = t0 + timedelta(seconds=2)

    changed1, typers1 = tracker.start_typing(
        conversation_id=conv_id,
        user_id=u1,
        display_name="Zoe",
        now_utc=t0,
    )
    assert changed1 is True
    assert [(t.user_id, t.display_name, t.started_at_utc) for t in typers1] == [
        (u1, "Zoe", t0),
    ]

    # Second typer starts later -> ordered after first typer despite smaller UUID/alphabet.
    changed2, typers2 = tracker.start_typing(
        conversation_id=conv_id,
        user_id=u2,
        display_name="Alex",
        now_utc=t1,
    )
    assert changed2 is True
    assert [t.user_id for t in typers2] == [u1, u2]

    # Refreshing u1 with same name preserves started_at_utc and reports changed=False.
    changed_refresh, typers_refresh = tracker.start_typing(
        conversation_id=conv_id,
        user_id=u1,
        display_name="Zoe",
        now_utc=t2,
    )
    assert changed_refresh is False
    assert typers_refresh[0].user_id == u1
    assert typers_refresh[0].started_at_utc == t0

    # Updating display_name on refresh reports changed=True and preserves started_at_utc.
    changed_rename, typers_rename = tracker.start_typing(
        conversation_id=conv_id,
        user_id=u1,
        display_name="Zoe M.",
        now_utc=t2,
    )
    assert changed_rename is True
    assert typers_rename[0].display_name == "Zoe M."
    assert typers_rename[0].started_at_utc == t0


async def test_tie_break_on_equal_started_at_uses_user_id() -> None:
    module = _load_tracker_module()
    tracker = module.InMemoryTypingTracker(ttl_seconds=5.0)  # type: ignore[attr-defined]
    conv_id = uuid4()
    same_time = datetime(2026, 12, 30, 14, 0, 0, tzinfo=UTC)
    u_low = UUID(int=10)
    u_high = UUID(int=20)

    tracker.start_typing(
        conversation_id=conv_id,
        user_id=u_high,
        display_name="High",
        now_utc=same_time,
    )
    _, typers = tracker.start_typing(
        conversation_id=conv_id,
        user_id=u_low,
        display_name="Low",
        now_utc=same_time,
    )
    assert [t.user_id for t in typers] == [u_low, u_high]


async def test_default_ttl_is_five_seconds_and_auto_expiry_fires_callback() -> None:
    module = _load_tracker_module()
    assert pytest.approx(5.0) == module.TYPING_TTL_SECONDS  # type: ignore[attr-defined]

    tracker = module.InMemoryTypingTracker(ttl_seconds=0.05)  # type: ignore[attr-defined]
    expired: list[tuple[UUID, tuple[object, ...]]] = []
    expired_event = asyncio.Event()

    async def on_expiry(conv_id: UUID, typers: tuple[object, ...]) -> None:
        expired.append((conv_id, typers))
        expired_event.set()

    tracker.set_expiry_callback(on_expiry)
    conv_id = uuid4()
    user_id = uuid4()

    tracker.start_typing(conversation_id=conv_id, user_id=user_id, display_name="Alex")
    await asyncio.wait_for(expired_event.wait(), timeout=1.0)

    assert tracker.get_typers(conv_id) == ()
    assert len(expired) == 1
    assert expired[0] == (conv_id, ())


async def test_clear_all_cancels_pending_expiry_tasks() -> None:
    module = _load_tracker_module()
    tracker = module.InMemoryTypingTracker(ttl_seconds=0.05)  # type: ignore[attr-defined]
    callback_called = False

    async def on_expiry(conv_id: UUID, typers: tuple[object, ...]) -> None:
        nonlocal callback_called
        callback_called = True

    tracker.set_expiry_callback(on_expiry)
    conv_id = uuid4()
    user_id = uuid4()
    tracker.start_typing(conversation_id=conv_id, user_id=user_id, display_name="Alex")
    tracker.clear_all()
    assert tracker.get_typers(conv_id) == ()
    await asyncio.sleep(0)
    assert callback_called is False


async def test_stop_typing_and_clear_user_across_conversations() -> None:
    module = _load_tracker_module()
    tracker = module.InMemoryTypingTracker(ttl_seconds=5.0)  # type: ignore[attr-defined]
    c1 = uuid4()
    c2 = uuid4()
    u1 = uuid4()
    u2 = uuid4()

    tracker.start_typing(conversation_id=c1, user_id=u1, display_name="Alex")
    tracker.start_typing(conversation_id=c1, user_id=u2, display_name="Sam")
    tracker.start_typing(conversation_id=c2, user_id=u1, display_name="Alex")

    # Explicit stop on nonexistent entry is a no-op.
    changed_none, _ = tracker.stop_typing(conversation_id=c2, user_id=u2)
    assert changed_none is False

    # Clear user across all active conversations (disconnect scenario).
    affected = tracker.clear_user(u1)
    assert set(affected.keys()) == {c1, c2}
    assert [t.user_id for t in affected[c1]] == [u2]
    assert affected[c2] == ()

    # Explicit stop removes remaining typer.
    changed_stop, remaining = tracker.stop_typing(conversation_id=c1, user_id=u2)
    assert changed_stop is True
    assert remaining == ()
