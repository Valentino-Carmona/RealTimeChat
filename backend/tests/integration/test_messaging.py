from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import JsonFormatter
from app.modules.accounts.infrastructure.fake_email import FakeEmailSender
from app.modules.conversations.infrastructure.models import ConversationModel
from app.modules.messaging.infrastructure.models import MessageModel


async def _register_user(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    *,
    display_name: str,
    username: str,
    email: str,
    password: str = "Strong!Pass1",
) -> dict[str, Any]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "display_name": display_name,
            "username": username,
            "email": email,
            "password": password,
        },
    )
    assert resp.status_code == 201, resp.text
    fake_email_sender.clear()
    data: dict[str, Any] = resp.json()
    return data


def _auth_headers(session: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {session['access_token']}"}


async def _open_dm(
    client: httpx.AsyncClient,
    initiator: dict[str, Any],
    recipient: dict[str, Any],
) -> str:
    resp = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": recipient["user"]["id"]},
        headers=_auth_headers(initiator),
    )
    assert resp.status_code in {200, 201}, resp.text
    return str(resp.json()["conversation"]["id"])


async def test_send_message_trims_preserves_formatting_and_reveals_dm_to_partner(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    caplog: pytest.LogCaptureFixture,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Vance",
        username="alice_msg",
        email="alice_msg@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Martin",
        username="bob_msg",
        email="bob_msg@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)

    # Partner B does not see the empty DM yet.
    bob_before = await client.get("/api/v1/conversations", headers=_auth_headers(bob))
    assert bob_before.status_code == 200
    assert bob_before.json()["items"] == []

    secret_phrase = "ultra-private-msg-body-994411"
    raw_body = f"  *hello* _it_ ~x~ `code` # title {secret_phrase}\nsecond line 👋  \n"
    expected_body = f"*hello* _it_ ~x~ `code` # title {secret_phrase}\nsecond line 👋"

    formatter = JsonFormatter()
    with caplog.at_level(logging.INFO):
        send_resp = await client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"body": raw_body},
            headers=_auth_headers(alice),
        )

    assert send_resp.status_code == 201, send_resp.text
    assert send_resp.headers.get("cache-control") == "no-store"
    assert send_resp.headers.get("pragma") == "no-cache"

    msg = send_resp.json()
    assert UUID(msg["id"])
    assert isinstance(msg["seq"], int) and msg["seq"] >= 1
    assert msg["conversation_id"] == conv_id
    assert msg["sender_id"] == alice["user"]["id"]
    assert msg["sender_display_name"] == "Alice Vance"
    assert msg["body"] == expected_body
    assert datetime.fromisoformat(msg["created_at"]).tzinfo is not None

    # Message body must never appear in structured JSON logs.
    for record in caplog.records:
        rendered = formatter.format(record)
        assert secret_phrase not in rendered

    # Partner B now sees the DM with last_message_at populated.
    bob_after = await client.get("/api/v1/conversations", headers=_auth_headers(bob))
    assert bob_after.status_code == 200
    items = bob_after.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == conv_id
    assert items[0]["last_message_at"] is not None


async def test_send_message_validation_limits_and_extra_forbid(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Val",
        username="alice_val",
        email="alice_val@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Val",
        username="bob_val",
        email="bob_val@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    headers = _auth_headers(alice)

    for blank in ("", "   ", "\t\n  "):
        resp = await client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"body": blank},
            headers=headers,
        )
        assert resp.status_code == 422, resp.text
        assert resp.json()["error"]["code"] == "validation_error"
        assert resp.json()["error"]["field_errors"]["body"] == ["Message cannot be empty."]

    exact_2000 = "👋" * 2000
    ok_resp = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": exact_2000},
        headers=headers,
    )
    assert ok_resp.status_code == 201, ok_resp.text
    assert ok_resp.json()["body"] == exact_2000

    too_long = "👋" * 2001
    over_resp = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": too_long},
        headers=headers,
    )
    assert over_resp.status_code == 422, over_resp.text
    assert over_resp.json()["error"]["code"] == "validation_error"
    assert over_resp.json()["error"]["field_errors"]["body"] == [
        "Message cannot exceed 2,000 characters."
    ]

    extra_resp = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "Hello", "attachments": ["photo.png"]},
        headers=headers,
    )
    assert extra_resp.status_code == 422, extra_resp.text
    assert extra_resp.json()["error"]["code"] == "validation_error"


async def test_messages_endpoints_enforce_auth_and_uniform_404(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Iso",
        username="alice_iso",
        email="alice_iso@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Iso",
        username="bob_iso",
        email="bob_iso@example.com",
    )
    carol = await _register_user(
        client,
        fake_email_sender,
        display_name="Carol Iso",
        username="carol_iso",
        email="carol_iso@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)

    # Unauthenticated requests return 401.
    unauth_get = await client.get(f"/api/v1/conversations/{conv_id}/messages")
    assert unauth_get.status_code == 401
    unauth_post = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "hi"},
    )
    assert unauth_post.status_code == 401

    # Revoked session returns 401.
    logout_resp = await client.post("/api/v1/auth/logout", headers=_auth_headers(carol))
    assert logout_resp.status_code == 204
    revoked_get = await client.get(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth_headers(carol),
    )
    assert revoked_get.status_code == 401

    # Non-participant, missing UUID, and malformed ID return identical 404 envelope.
    carol_2 = await _register_user(
        client,
        fake_email_sender,
        display_name="Carol Two",
        username="carol_two",
        email="carol_two@example.com",
    )
    expected_404 = {
        "error": {
            "code": "conversation_unavailable",
            "message": "That conversation is not available.",
            "field_errors": {},
        }
    }
    for target_id in (conv_id, str(uuid4()), "not-a-uuid"):
        g = await client.get(
            f"/api/v1/conversations/{target_id}/messages",
            headers=_auth_headers(carol_2),
        )
        assert g.status_code == 404
        assert g.json() == expected_404

        p = await client.post(
            f"/api/v1/conversations/{target_id}/messages",
            json={"body": "sneak"},
            headers=_auth_headers(carol_2),
        )
        assert p.status_code == 404
        assert p.json() == expected_404


async def test_list_messages_pagination_and_same_timestamp_tie_breaker(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Page",
        username="alice_page",
        email="alice_page@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Page",
        username="bob_page",
        email="bob_page@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    headers = _auth_headers(alice)

    # Create 5 messages with the exact same UTC created_at so seq breaks ties.
    same_ts = datetime.now(UTC)
    for idx in range(1, 6):
        msg = MessageModel(
            conversation_id=UUID(conv_id),
            sender_id=UUID(alice["user"]["id"]),
            body=f"msg-{idx}",
            created_at=same_ts,
        )
        db_session.add(msg)
        await db_session.flush()
    await db_session.execute(
        update(ConversationModel)
        .where(ConversationModel.id == UUID(conv_id))
        .values(last_message_at=same_ts)
    )
    await db_session.commit()

    # Default limit=50 returns all 5 oldest->newest.
    full = await client.get(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=headers,
    )
    assert full.status_code == 200
    assert full.headers.get("cache-control") == "no-store"
    assert [m["body"] for m in full.json()["items"]] == [
        "msg-1",
        "msg-2",
        "msg-3",
        "msg-4",
        "msg-5",
    ]
    assert full.json()["has_more"] is False
    assert full.json()["next_cursor"] is None

    # Paginate limit=2 backwards from newest.
    p1 = await client.get(
        f"/api/v1/conversations/{conv_id}/messages?limit=2",
        headers=headers,
    )
    assert p1.status_code == 200
    assert [m["body"] for m in p1.json()["items"]] == ["msg-4", "msg-5"]
    assert p1.json()["has_more"] is True
    assert p1.json()["next_cursor"]

    p2 = await client.get(
        f"/api/v1/conversations/{conv_id}/messages?limit=2&before={p1.json()['next_cursor']}",
        headers=headers,
    )
    assert p2.status_code == 200
    assert [m["body"] for m in p2.json()["items"]] == ["msg-2", "msg-3"]
    assert p2.json()["has_more"] is True
    assert p2.json()["next_cursor"]

    p3 = await client.get(
        f"/api/v1/conversations/{conv_id}/messages?limit=2&before={p2.json()['next_cursor']}",
        headers=headers,
    )
    assert p3.status_code == 200
    assert [m["body"] for m in p3.json()["items"]] == ["msg-1"]
    assert p3.json()["has_more"] is False
    assert p3.json()["next_cursor"] is None

    bad_cursor = await client.get(
        f"/api/v1/conversations/{conv_id}/messages?before=not-a-valid-cursor",
        headers=headers,
    )
    assert bad_cursor.status_code == 422
    assert bad_cursor.json()["error"]["code"] == "validation_error"


async def test_send_message_rate_limit_20_per_10s(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Rate",
        username="alice_rate",
        email="alice_rate@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Rate",
        username="bob_rate",
        email="bob_rate@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)
    headers = _auth_headers(alice)

    for idx in range(20):
        resp = await client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"body": f"burst-{idx}"},
            headers=headers,
        )
        assert resp.status_code == 201, f"idx={idx}: {resp.text}"

    throttled = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "burst-overflow"},
        headers=headers,
    )
    assert throttled.status_code == 429
    assert int(throttled.headers["retry-after"]) >= 1
    assert throttled.json()["error"]["code"] == "rate_limited"
    assert (
        throttled.json()["error"]["message"]
        == "Too many attempts. Please wait a moment and try again."
    )


async def test_seed_messages_hook_inserts_multi_day_rows_and_updates_last_message_at(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Seed",
        username="alice_seed",
        email="alice_seed@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Seed",
        username="bob_seed",
        email="bob_seed@example.com",
    )
    conv_id = await _open_dm(client, alice, bob)

    seed_resp = await client.post(
        "/api/v1/__test__/seed-messages",
        json={
            "conversation_id": conv_id,
            "messages": [
                {
                    "sender_id": alice["user"]["id"],
                    "body": "Earlier day message",
                    "created_at": "2026-12-27T14:05:00Z",
                },
                {
                    "sender_id": bob["user"]["id"],
                    "body": "Later day message",
                    "created_at": "2026-12-28T09:30:00Z",
                },
            ],
        },
    )
    assert seed_resp.status_code == 201, seed_resp.text
    assert seed_resp.json() == {"inserted_count": 2}

    listed = await client.get(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth_headers(bob),
    )
    assert listed.status_code == 200
    assert [m["body"] for m in listed.json()["items"]] == [
        "Earlier day message",
        "Later day message",
    ]


async def test_seed_messages_hook_is_unmounted_outside_test_stub_mode() -> None:
    from app.core.config import Settings
    from app.main import create_app

    dev_app = create_app(
        Settings(
            app_env="development",
            email_provider="brevo",
            brevo_api_key="test-key",
            email_from_address="noreply@example.com",
            jwt_secret="x" * 32,
        )
    )
    try:
        transport = httpx.ASGITransport(app=dev_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as dev_cli:
            resp = await dev_cli.post(
                "/api/v1/__test__/seed-messages",
                json={
                    "conversation_id": str(uuid4()),
                    "messages": [
                        {
                            "sender_id": str(uuid4()),
                            "body": "Should not insert",
                            "created_at": "2026-12-28T09:30:00Z",
                        }
                    ],
                },
            )
            assert resp.status_code == 404
    finally:
        await dev_app.state.db_engine.dispose()


async def test_concurrent_message_inserts_serialize_seq_and_commit_order(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    app: Any,
) -> None:
    import asyncio

    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.modules.messaging.infrastructure.repository import MessagingRepository

    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Race",
        username="alice_race",
        email="alice_race@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Race",
        username="bob_race",
        email="bob_race@example.com",
    )
    conv_id = UUID(await _open_dm(client, alice, bob))
    alice_id = UUID(alice["user"]["id"])
    session_factory: async_sessionmaker[AsyncSession] = app.state.session_factory
    now = datetime.now(UTC)

    tx1_ready = asyncio.Event()
    tx1_release = asyncio.Event()
    commit_order: list[tuple[str, int]] = []

    async def tx1() -> None:
        from app.modules.blocking.infrastructure.repository import BlockingRepository

        async with session_factory() as s1:
            repo1 = MessagingRepository(s1, blocking_queries=BlockingRepository(s1))
            rec1 = await repo1.create_message_and_touch_conversation(
                conversation_id=conv_id,
                sender_id=alice_id,
                sender_display_name="Alice Race",
                body="first",
                created_at=now,
            )
            tx1_ready.set()
            await tx1_release.wait()
            await s1.commit()
            commit_order.append(("tx1", rec1.record.seq))

    async def tx2() -> None:
        from app.modules.blocking.infrastructure.repository import BlockingRepository

        await tx1_ready.wait()
        async with session_factory() as s2:
            repo2 = MessagingRepository(s2, blocking_queries=BlockingRepository(s2))
            rec2 = await repo2.create_message_and_touch_conversation(
                conversation_id=conv_id,
                sender_id=alice_id,
                sender_display_name="Alice Race",
                body="second",
                created_at=now,
            )
            await s2.commit()
            commit_order.append(("tx2", rec2.record.seq))

    t1 = asyncio.create_task(tx1())
    t2 = asyncio.create_task(tx2())
    await tx1_ready.wait()
    # Wait deterministically until PostgreSQL reports Tx2 blocked on the row lock.
    async with session_factory() as obs:
        lock_observed = False
        for _ in range(500):
            res = await obs.execute(
                text(
                    "SELECT count(*) FROM pg_stat_activity "
                    "WHERE datname = current_database() AND wait_event_type = 'Lock'"
                )
            )
            if int(res.scalar_one()) > 0:
                lock_observed = True
                break
            await asyncio.sleep(0)
        assert lock_observed, "Tx2 must block on the conversation row lock while Tx1 is open"
    assert not t2.done()
    tx1_release.set()
    await asyncio.gather(t1, t2)

    assert len(commit_order) == 2
    assert commit_order[0][0] == "tx1"
    assert commit_order[1][0] == "tx2"
    assert commit_order[0][1] < commit_order[1][1]
