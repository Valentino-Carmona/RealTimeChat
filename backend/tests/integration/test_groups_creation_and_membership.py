from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.blocking.infrastructure.repository import BlockingRepository


async def _create_user(db: AsyncSession, suffix: str) -> UUID:
    user_id = uuid4()
    await db.execute(
        text(
            """
            INSERT INTO users (id, email, email_normalized, username, username_normalized,
                               display_name, password_hash)
            VALUES (:id, :email, :email_norm, :username, :username_norm, :display_name, 'hash')
            """
        ),
        {
            "id": str(user_id),
            "email": f"{suffix}@example.com",
            "email_norm": f"{suffix}@example.com",
            "username": suffix,
            "username_norm": suffix.lower(),
            "display_name": f"User {suffix}",
        },
    )
    await db.flush()
    return user_id


@pytest.mark.asyncio
async def test_has_any_blocker_among(db_session: AsyncSession) -> None:
    alice = await _create_user(db_session, "blk_alice")
    bob = await _create_user(db_session, "blk_bob")
    carol = await _create_user(db_session, "blk_carol")
    dave = await _create_user(db_session, "blk_dave")

    # Alice blocks Bob; Bob blocks Dave (reverse direction wrt Alice)
    await db_session.execute(
        text(
            """
            INSERT INTO user_blocks (blocker_user_id, blocked_user_id)
            VALUES (:blocker, :blocked)
            """
        ),
        {"blocker": str(alice), "blocked": str(bob)},
    )
    await db_session.execute(
        text(
            """
            INSERT INTO user_blocks (blocker_user_id, blocked_user_id)
            VALUES (:blocker, :blocked)
            """
        ),
        {"blocker": str(bob), "blocked": str(dave)},
    )
    await db_session.commit()

    repo = BlockingRepository(db_session)

    # Empty set -> False
    assert await repo.has_any_blocker_among(blocked_id=bob, candidate_blocker_ids=set()) is False

    # No blocker -> False
    assert await repo.has_any_blocker_among(blocked_id=bob, candidate_blocker_ids={carol}) is False

    # Single blocker -> True
    assert await repo.has_any_blocker_among(blocked_id=bob, candidate_blocker_ids={alice}) is True

    # Mixed blocked + unblocked -> True
    assert (
        await repo.has_any_blocker_among(blocked_id=bob, candidate_blocker_ids={carol, alice})
        is True
    )

    # Reverse direction ignored (Bob blocked Dave, not Dave blocked Bob)
    assert await repo.has_any_blocker_among(blocked_id=bob, candidate_blocker_ids={dave}) is False


async def _register_and_login(
    client: "httpx.AsyncClient",
    *,
    username: str,
    display_name: str,
    email: str,
) -> tuple[str, dict[str, str]]:
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "display_name": display_name,
            "username": username,
            "email": email,
            "password": "Password1!",
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    return str(data["user"]["id"]), {"Authorization": f"Bearer {data['access_token']}"}


@pytest.mark.asyncio
async def test_unified_sidebar_search_dm_guards_and_system_notice_rules(
    client: "httpx.AsyncClient",
    db_session: AsyncSession,
) -> None:
    import httpx  # noqa: F401

    alice_id, alice_headers = await _register_and_login(
        client,
        username="uni_alice",
        display_name="Elena",
        email="uni_alice@example.com",
    )
    bob_id, bob_headers = await _register_and_login(
        client,
        username="uni_bob",
        display_name="Marco",
        email="uni_bob@example.com",
    )
    carol_id, _ = await _register_and_login(
        client,
        username="uni_carol",
        display_name="Lucia",
        email="uni_carol@example.com",
    )

    # Seed a group directly with system notices (before POST /groups endpoint exists in Phase 3)
    group_id = uuid4()
    await db_session.execute(
        text(
            """
            INSERT INTO conversations (id, type, created_by_user_id, group_name, group_description,
                                       last_message_at)
            VALUES (:id, 'group', :creator, 'Algorithms Study', 'Weekly prep', now())
            """
        ),
        {"id": str(group_id), "creator": alice_id},
    )
    await db_session.execute(
        text(
            """
            INSERT INTO conversation_members (conversation_id, user_id, role, status,
                                              joined_after_seq)
            VALUES
                (:cid, :alice, 'admin', 'active', NULL),
                (:cid, :bob, 'member', 'active', NULL)
            """
        ),
        {"cid": str(group_id), "alice": alice_id, "bob": bob_id},
    )
    notice_id = uuid4()
    await db_session.execute(
        text(
            """
            INSERT INTO messages (id, conversation_id, sender_id, body, kind, system_notice_type)
            VALUES (:id, :cid, :sender, 'Elena created the group', 'system_notice', 'group_created')
            """
        ),
        {"id": str(notice_id), "cid": str(group_id), "sender": alice_id},
    )
    added_notice_id = uuid4()
    await db_session.execute(
        text(
            """
            INSERT INTO messages (id, conversation_id, sender_id, body, kind, system_notice_type,
                                  system_target_user_id)
            VALUES (:id, :cid, :sender, 'Elena added Lucia', 'system_notice', 'member_added',
                    :target)
            """
        ),
        {
            "id": str(added_notice_id),
            "cid": str(group_id),
            "sender": alice_id,
            "target": carol_id,
        },
    )
    await db_session.commit()

    # 1. Unified sidebar lists group under filter=groups and filter=all, NOT dm or unread
    groups_res = await client.get("/api/v1/conversations?filter=groups", headers=bob_headers)
    assert groups_res.status_code == 200, groups_res.text
    items = groups_res.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == str(group_id)
    assert items[0]["type"] == "group"
    assert items[0]["title"] == "Algorithms Study"
    assert items[0]["partner"] is None
    assert items[0]["group_description"] == "Weekly prep"
    assert items[0]["active_member_count"] == 2
    assert items[0]["viewer_role"] == "member"
    assert items[0]["unread_count"] == 0
    assert items[0]["last_message_kind"] == "system_notice"
    assert items[0]["last_message_preview"] == "Elena added Lucia"

    dm_res = await client.get("/api/v1/conversations?filter=dm", headers=bob_headers)
    assert dm_res.status_code == 200
    assert dm_res.json()["items"] == []

    unread_res = await client.get("/api/v1/conversations?filter=unread", headers=bob_headers)
    assert unread_res.status_code == 200
    assert unread_res.json()["items"] == []

    # 2. Combined search matches group name (non-@ only)
    search_res = await client.get("/api/v1/search?q=Algorithms", headers=bob_headers)
    assert search_res.status_code == 200, search_res.text
    assert [c["id"] for c in search_res.json()["conversations"]] == [str(group_id)]

    at_search_res = await client.get("/api/v1/search?q=@Algorithms", headers=bob_headers)
    assert at_search_res.status_code == 200
    assert at_search_res.json()["conversations"] == []

    # 3. DM-only guards reject hide/clear on groups with 404
    hide_res = await client.post(f"/api/v1/conversations/{group_id}/hide", headers=bob_headers)
    assert hide_res.status_code == 404
    clear_res = await client.post(f"/api/v1/conversations/{group_id}/clear", headers=bob_headers)
    assert clear_res.status_code == 404

    # 4. System-notice immutability: cannot edit, delete, quote, or search
    edit_res = await client.patch(
        f"/api/v1/conversations/{group_id}/messages/{notice_id}",
        headers=alice_headers,
        json={"body": "Hacked"},
    )
    assert edit_res.status_code == 403

    del_res = await client.delete(
        f"/api/v1/conversations/{group_id}/messages/{notice_id}",
        headers=alice_headers,
    )
    assert del_res.status_code == 403

    quote_res = await client.post(
        f"/api/v1/conversations/{group_id}/messages",
        headers=alice_headers,
        json={"body": "Replying to notice", "quoted_message_id": str(notice_id)},
    )
    assert quote_res.status_code == 400

    msg_search_res = await client.get(
        f"/api/v1/conversations/{group_id}/messages/search?q=created",
        headers=alice_headers,
    )
    assert msg_search_res.status_code == 200
    assert msg_search_res.json()["total_matches"] == 0

    # 5. Live US-04 display-name update reflects dynamically in system notices
    rename_user_res = await client.patch(
        "/api/v1/users/me",
        headers=alice_headers,
        json={"display_name": "Elena V."},
    )
    assert rename_user_res.status_code == 200, rename_user_res.text

    feed_res = await client.get(f"/api/v1/conversations/{group_id}/messages", headers=bob_headers)
    assert feed_res.status_code == 200, feed_res.text
    feed_items = feed_res.json()["items"]
    assert feed_items[0]["kind"] == "system_notice"
    assert feed_items[0]["system_notice_type"] == "group_created"
    assert feed_items[0]["body"] == "Elena V. created the group"
    assert feed_items[1]["body"] == "Elena V. added Lucia"
