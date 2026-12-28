from __future__ import annotations

import asyncio
from typing import Any
from uuid import UUID

import httpx
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounts.infrastructure.fake_email import FakeEmailSender
from app.modules.conversations.infrastructure.models import (
    ConversationMemberModel,
    ConversationModel,
)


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


async def test_open_dm_creates_once_reopens_idempotently_and_respects_visibility(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Vance",
        username="alice_v",
        email="alice@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Martin",
        username="bob_m",
        email="bob@example.com",
    )

    alice_headers = _auth_headers(alice)
    bob_headers = _auth_headers(bob)

    create_resp = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": bob["user"]["id"]},
        headers=alice_headers,
    )
    assert create_resp.status_code == 201, create_resp.text
    assert create_resp.headers.get("cache-control") == "no-store"
    assert create_resp.headers.get("pragma") == "no-cache"

    create_body = create_resp.json()
    assert create_body["created"] is True
    conv = create_body["conversation"]
    assert conv["type"] == "dm"
    assert conv["partner"] == {
        "id": bob["user"]["id"],
        "display_name": "Bob Martin",
        "username": "bob_m",
    }
    assert conv["last_message_at"] is None
    conv_id = conv["id"]

    # Initiator A sees empty DM; passive partner B does not until first message or explicit open.
    alice_list = await client.get("/api/v1/conversations", headers=alice_headers)
    assert alice_list.status_code == 200
    assert alice_list.headers.get("cache-control") == "no-store"
    assert [item["id"] for item in alice_list.json()["items"]] == [conv_id]

    bob_list_before = await client.get("/api/v1/conversations", headers=bob_headers)
    assert bob_list_before.status_code == 200
    assert bob_list_before.json() == {"items": [], "has_more": False, "next_cursor": None}

    # Reopening from A returns 200 with created: false and no duplicate row.
    reopen_resp = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": bob["user"]["id"]},
        headers=alice_headers,
    )
    assert reopen_resp.status_code == 200
    assert reopen_resp.json()["created"] is False
    assert reopen_resp.json()["conversation"]["id"] == conv_id

    # B opening via directory returns same DM with 200 created: false and makes it visible to B.
    bob_open_resp = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": alice["user"]["id"]},
        headers=bob_headers,
    )
    assert bob_open_resp.status_code == 200
    assert bob_open_resp.json()["created"] is False
    assert bob_open_resp.json()["conversation"]["id"] == conv_id

    bob_list_after = await client.get("/api/v1/conversations", headers=bob_headers)
    assert bob_list_after.status_code == 200
    assert [item["id"] for item in bob_list_after.json()["items"]] == [conv_id]

    count = (await db_session.execute(select(func.count()).select_from(ConversationModel))).scalar()
    assert count == 1


async def test_concurrent_dm_creation_yields_single_conversation(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Concurrent",
        username="alice_c",
        email="alice_c@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Concurrent",
        username="bob_c",
        email="bob_c@example.com",
    )

    resp_ab, resp_ba = await asyncio.gather(
        client.post(
            "/api/v1/conversations/dm",
            json={"recipient_id": bob["user"]["id"]},
            headers=_auth_headers(alice),
        ),
        client.post(
            "/api/v1/conversations/dm",
            json={"recipient_id": alice["user"]["id"]},
            headers=_auth_headers(bob),
        ),
    )

    assert sorted([resp_ab.status_code, resp_ba.status_code]) == [200, 201]
    assert sorted([resp_ab.json()["created"], resp_ba.json()["created"]]) == [False, True]
    assert resp_ab.json()["conversation"]["id"] == resp_ba.json()["conversation"]["id"]

    count = (await db_session.execute(select(func.count()).select_from(ConversationModel))).scalar()
    assert count == 1


async def test_self_chat_rejected_by_api_and_database_constraint(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Self",
        username="alice_self",
        email="alice_self@example.com",
    )
    alice_id = UUID(alice["user"]["id"])

    resp = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": alice["user"]["id"]},
        headers=_auth_headers(alice),
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "self_chat_not_allowed"
    assert resp.json()["error"]["message"] == "You cannot start a direct message with yourself."

    # DB CHECK constraint also rejects dm_user_low_id == dm_user_high_id.
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                "INSERT INTO conversations "
                "(type, dm_user_low_id, dm_user_high_id, created_by_user_id) "
                "VALUES ('dm', :uid, :uid, :uid)"
            ),
            {"uid": alice_id},
        )
    await db_session.rollback()


async def test_list_dms_deterministic_order_and_live_display_name_edit(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    viewer = await _register_user(
        client,
        fake_email_sender,
        display_name="Viewer",
        username="viewer_order",
        email="viewer_order@example.com",
    )
    zara = await _register_user(
        client,
        fake_email_sender,
        display_name="Zara One",
        username="zara_1",
        email="zara@example.com",
    )
    alex_b = await _register_user(
        client,
        fake_email_sender,
        display_name="alex same",
        username="alex_b",
        email="alex_b@example.com",
    )
    alex_a = await _register_user(
        client,
        fake_email_sender,
        display_name="Alex Same",
        username="alex_a",
        email="alex_a@example.com",
    )

    viewer_headers = _auth_headers(viewer)
    for partner in (zara, alex_b, alex_a):
        resp = await client.post(
            "/api/v1/conversations/dm",
            json={"recipient_id": partner["user"]["id"]},
            headers=viewer_headers,
        )
        assert resp.status_code == 201

    list_resp = await client.get("/api/v1/conversations", headers=viewer_headers)
    assert list_resp.status_code == 200
    assert [item["partner"]["username"] for item in list_resp.json()["items"]] == [
        "alex_a",
        "alex_b",
        "zara_1",
    ]

    # Live display_name update on Zara reflects immediately in viewer's DM list
    # while keeping activity-descending order intact.
    patch_resp = await client.patch(
        "/api/v1/users/me",
        json={"display_name": "Aaron  Renamed"},
        headers=_auth_headers(zara),
    )
    assert patch_resp.status_code == 200

    list_after = await client.get("/api/v1/conversations", headers=viewer_headers)
    assert list_after.status_code == 200
    items = list_after.json()["items"]
    assert [item["partner"]["username"] for item in items] == ["alex_a", "alex_b", "zara_1"]
    assert items[2]["partner"]["display_name"] == "Aaron  Renamed"


async def test_get_conversation_is_read_only_and_isolates_unavailable_ids(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Read",
        username="alice_r",
        email="alice_r@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Read",
        username="bob_r",
        email="bob_r@example.com",
    )
    charlie = await _register_user(
        client,
        fake_email_sender,
        display_name="Charlie Outsider",
        username="charlie_o",
        email="charlie_o@example.com",
    )

    open_resp = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": bob["user"]["id"]},
        headers=_auth_headers(alice),
    )
    assert open_resp.status_code == 201
    conv_id = open_resp.json()["conversation"]["id"]

    # GET as passive partner B succeeds (200) and does NOT mutate opened_at.
    bob_get = await client.get(
        f"/api/v1/conversations/{conv_id}",
        headers=_auth_headers(bob),
    )
    assert bob_get.status_code == 200
    assert bob_get.headers.get("cache-control") == "no-store"
    assert bob_get.json()["id"] == conv_id

    member_row = (
        await db_session.execute(
            select(ConversationMemberModel).where(
                ConversationMemberModel.conversation_id == UUID(conv_id),
                ConversationMemberModel.user_id == UUID(bob["user"]["id"]),
            )
        )
    ).scalar_one()
    assert member_row.opened_at is None

    # Non-participant C, missing UUID, and malformed ID all return identical 404.
    missing_uuid = "00000000-0000-0000-0000-000000000099"
    for target_id in (conv_id, missing_uuid, "not-a-valid-uuid"):
        resp = await client.get(
            f"/api/v1/conversations/{target_id}",
            headers=_auth_headers(charlie),
        )
        assert resp.status_code == 404, f"target_id={target_id}: {resp.text}"
        assert resp.json()["error"]["code"] == "conversation_unavailable"
        assert resp.json()["error"]["message"] == "That conversation is not available."

    # Missing/malformed recipient_id on POST /dm also returns 404 conversation_unavailable.
    for bad_recipient in (missing_uuid, "not-a-valid-uuid"):
        resp = await client.post(
            "/api/v1/conversations/dm",
            json={"recipient_id": bad_recipient},
            headers=_auth_headers(alice),
        )
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "conversation_unavailable"


async def test_conversations_endpoints_require_active_authentication(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    missing_uuid = "00000000-0000-0000-0000-000000000099"
    assert (await client.get("/api/v1/conversations")).status_code == 401
    assert (
        await client.post("/api/v1/conversations/dm", json={"recipient_id": missing_uuid})
    ).status_code == 401
    assert (await client.get(f"/api/v1/conversations/{missing_uuid}")).status_code == 401

    user = await _register_user(
        client,
        fake_email_sender,
        display_name="Auth Check",
        username="auth_conv",
        email="auth_conv@example.com",
    )
    headers = _auth_headers(user)
    logout_resp = await client.post("/api/v1/auth/logout", headers=headers)
    assert logout_resp.status_code == 204

    assert (await client.get("/api/v1/conversations", headers=headers)).status_code == 401
    assert (
        await client.post(
            "/api/v1/conversations/dm",
            json={"recipient_id": missing_uuid},
            headers=headers,
        )
    ).status_code == 401
    assert (
        await client.get(f"/api/v1/conversations/{missing_uuid}", headers=headers)
    ).status_code == 401


async def test_temporal_check_constraints_clamped_under_skewed_timestamps(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    from datetime import UTC, datetime, timedelta

    from app.modules.conversations.domain.entities import canonical_dm_pair
    from app.modules.conversations.infrastructure.repository import ConversationsRepository
    from app.modules.messaging.infrastructure.repository import MessagingRepository

    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Clock",
        username="alice_clock",
        email="alice_clock@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Clock",
        username="bob_clock",
        email="bob_clock@example.com",
    )
    alice_id = UUID(alice["user"]["id"])
    bob_id = UUID(bob["user"]["id"])
    low_id, high_id = canonical_dm_pair(alice_id, bob_id)

    later = datetime.now(UTC)
    earlier = later - timedelta(seconds=10)

    conv_repo = ConversationsRepository(db_session)
    conv_id, created, _unhidden = await conv_repo.get_or_create_dm(
        caller_id=alice_id,
        partner_id=bob_id,
        low_id=low_id,
        high_id=high_id,
        now_utc=later,
    )
    assert created is True
    await db_session.commit()

    # Partner opens with an earlier timestamp than joined_at; must clamp to joined_at.
    await conv_repo.get_or_create_dm(
        caller_id=bob_id,
        partner_id=alice_id,
        low_id=low_id,
        high_id=high_id,
        now_utc=earlier,
    )
    await db_session.commit()

    bob_member = (
        await db_session.execute(
            select(ConversationMemberModel).where(
                ConversationMemberModel.conversation_id == conv_id,
                ConversationMemberModel.user_id == bob_id,
            )
        )
    ).scalar_one()
    assert bob_member.opened_at is not None
    assert bob_member.opened_at >= bob_member.joined_at

    # Message created with an earlier timestamp than conversation.created_at must clamp.
    from app.modules.blocking.infrastructure.repository import BlockingRepository

    msg_repo = MessagingRepository(db_session, blocking_queries=BlockingRepository(db_session))
    await msg_repo.create_message_and_touch_conversation(
        conversation_id=conv_id,
        sender_id=alice_id,
        sender_display_name="Alice Clock",
        body="Skewed timestamp message",
        created_at=earlier,
    )
    await db_session.commit()

    conv_row = (
        await db_session.execute(select(ConversationModel).where(ConversationModel.id == conv_id))
    ).scalar_one()
    assert conv_row.last_message_at is not None
    assert conv_row.last_message_at >= conv_row.created_at


async def test_list_conversations_enforces_limit_cap_and_deterministic_order(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Lim",
        username="alice_lim",
        email="alice_lim@example.com",
    )
    alice_headers = _auth_headers(alice)

    for label, uname in [("Carlos", "carlos_lim"), ("Ana", "ana_lim"), ("Beto", "beto_lim")]:
        partner = await _register_user(
            client,
            fake_email_sender,
            display_name=label,
            username=uname,
            email=f"{uname}@example.com",
        )
        resp = await client.post(
            "/api/v1/conversations/dm",
            json={"recipient_id": partner["user"]["id"]},
            headers=alice_headers,
        )
        assert resp.status_code == 201

    limited = await client.get("/api/v1/conversations?limit=2", headers=alice_headers)
    assert limited.status_code == 200
    assert [item["partner"]["display_name"] for item in limited.json()["items"]] == [
        "Beto",
        "Ana",
    ]

    over_cap = await client.get("/api/v1/conversations?limit=101", headers=alice_headers)
    assert over_cap.status_code == 422

    zero_cap = await client.get("/api/v1/conversations?limit=0", headers=alice_headers)
    assert zero_cap.status_code == 422


async def test_open_dm_enforces_per_user_rate_limit(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    from app.core.rate_limit import DM_OPEN_USER_RULE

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
    headers = _auth_headers(alice)

    for _ in range(DM_OPEN_USER_RULE.max_attempts):
        resp = await client.post(
            "/api/v1/conversations/dm",
            json={"recipient_id": bob["user"]["id"]},
            headers=headers,
        )
        assert resp.status_code in {200, 201}

    blocked = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": bob["user"]["id"]},
        headers=headers,
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"
    assert int(blocked.headers["retry-after"]) >= 1


async def test_conversation_summary_deleted_preview_read_only_and_discreet_can_modify(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Mod",
        username="alice_mod",
        email="alice_mod@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Mod",
        username="bob_mod",
        email="bob_mod@example.com",
    )
    alice_headers = _auth_headers(alice)
    bob_headers = _auth_headers(bob)

    open_resp = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": bob["user"]["id"]},
        headers=alice_headers,
    )
    assert open_resp.status_code == 201
    conv_id = open_resp.json()["conversation"]["id"]
    conv_uuid = UUID(conv_id)
    alice_id = UUID(alice["user"]["id"])

    # Default unblocked active DM allows modification and has last_message_is_deleted == False
    initial = open_resp.json()["conversation"]
    assert initial["last_message_is_deleted"] is False
    assert initial["can_modify_messages"] is True

    # ParticipantVisibility exposes is_read_only seam (False for DMs)
    from app.modules.conversations.infrastructure.repository import ConversationsRepository

    conv_repo = ConversationsRepository(db_session)
    visibility = await conv_repo.get_participant_visibility(
        conversation_id=conv_uuid,
        user_id=alice_id,
    )
    assert visibility is not None
    assert visibility.is_read_only is False

    # Send a message then simulate terminal deleted state in DB
    send_resp = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": "Soon deleted"},
        headers=alice_headers,
    )
    assert send_resp.status_code == 201
    msg_id = UUID(send_resp.json()["id"])

    await db_session.execute(
        text(
            "UPDATE messages SET body = '', deleted_at = GREATEST(clock_timestamp(), created_at) "
            "WHERE id = :mid AND conversation_id = :cid"
        ),
        {"mid": msg_id, "cid": conv_uuid},
    )
    await db_session.commit()

    # List, detail, and combined search reflect neutral deleted preview and flag
    list_alice = await client.get("/api/v1/conversations", headers=alice_headers)
    assert list_alice.status_code == 200
    alice_item = list_alice.json()["items"][0]
    assert alice_item["last_message_preview"] == "This message was deleted"
    assert alice_item["last_message_is_deleted"] is True
    assert alice_item["can_modify_messages"] is True

    detail_bob = await client.get(f"/api/v1/conversations/{conv_id}", headers=bob_headers)
    assert detail_bob.status_code == 200
    bob_item = detail_bob.json()
    assert bob_item["last_message_preview"] == "This message was deleted"
    assert bob_item["last_message_is_deleted"] is True
    assert bob_item["can_modify_messages"] is True

    search_alice = await client.get("/api/v1/search?q=Bob", headers=alice_headers)
    assert search_alice.status_code == 200
    search_item = search_alice.json()["conversations"][0]
    assert search_item["last_message_preview"] == "This message was deleted"
    assert search_item["last_message_is_deleted"] is True

    # Blocking sets can_modify_messages == False for BOTH blocker and blocked user
    # while is_blocked_by_me remains False for the blocked user (0% block disclosure)
    block_resp = await client.put(
        f"/api/v1/blocks/{bob['user']['id']}",
        headers=alice_headers,
    )
    assert block_resp.status_code == 200

    alice_after_block = (
        await client.get(f"/api/v1/conversations/{conv_id}", headers=alice_headers)
    ).json()
    assert alice_after_block["is_blocked_by_me"] is True
    assert alice_after_block["can_modify_messages"] is False

    bob_after_block = (
        await client.get(f"/api/v1/conversations/{conv_id}", headers=bob_headers)
    ).json()
    assert bob_after_block["is_blocked_by_me"] is False
    assert bob_after_block["can_modify_messages"] is False

    bob_list_after_block = (await client.get("/api/v1/conversations", headers=bob_headers)).json()
    assert bob_list_after_block["items"][0]["can_modify_messages"] is False
    assert bob_list_after_block["items"][0]["is_blocked_by_me"] is False

    bob_search_after_block = (
        await client.get("/api/v1/search?q=Alice", headers=bob_headers)
    ).json()
    assert bob_search_after_block["conversations"][0]["can_modify_messages"] is False
    assert bob_search_after_block["conversations"][0]["is_blocked_by_me"] is False
