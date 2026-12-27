from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import CONVERSATION_READ_USER_RULE, InMemoryRateLimiter
from app.modules.accounts.infrastructure.fake_email import FakeEmailSender

pytestmark = pytest.mark.asyncio


async def _register_user(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    *,
    display_name: str,
    username: str,
    email: str,
    password: str = "ValidPass123!",
) -> dict[str, object]:
    fake_email_sender.clear()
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
    return resp.json()  # type: ignore[no-any-return]


def _auth_headers(auth_payload: dict[str, object]) -> dict[str, str]:
    token = str(auth_payload["access_token"])
    return {"Authorization": f"Bearer {token}"}


def _user_id(auth_payload: dict[str, object]) -> str:
    user = auth_payload["user"]
    assert isinstance(user, dict)
    return str(user["id"])


async def test_list_conversations_sorts_by_effective_activity_desc_with_id_asc_tie_break(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
) -> None:
    viewer = await _register_user(
        client,
        fake_email_sender,
        display_name="Viewer",
        username="viewer_sort",
        email="viewer_sort@example.com",
    )
    viewer_headers = _auth_headers(viewer)

    partners = []
    conv_ids: list[str] = []
    for i in range(4):
        p = await _register_user(
            client,
            fake_email_sender,
            display_name=f"Partner {i}",
            username=f"partner_sort_{i}",
            email=f"partner_sort_{i}@example.com",
        )
        partners.append(p)
        open_resp = await client.post(
            "/api/v1/conversations/dm",
            json={"recipient_id": _user_id(p)},
            headers=viewer_headers,
        )
        assert open_resp.status_code == 201
        conv_ids.append(open_resp.json()["conversation"]["id"])

    # Assign explicit timestamps: conv_0 newest, conv_1 and conv_2 tied, conv_3 oldest.
    base = datetime(2026, 12, 26, 12, 0, 0, tzinfo=UTC)
    t_newest = base + timedelta(minutes=10)
    t_tied = base + timedelta(minutes=5)
    t_oldest = base

    await db_session.execute(
        text("UPDATE conversations SET created_at = :ts, last_message_at = NULL WHERE id = :id"),
        {"ts": t_newest, "id": UUID(conv_ids[0])},
    )
    await db_session.execute(
        text("UPDATE conversations SET created_at = :ts, last_message_at = NULL WHERE id = :id"),
        {"ts": t_tied, "id": UUID(conv_ids[1])},
    )
    await db_session.execute(
        text("UPDATE conversations SET created_at = :ts, last_message_at = NULL WHERE id = :id"),
        {"ts": t_tied, "id": UUID(conv_ids[2])},
    )
    await db_session.execute(
        text("UPDATE conversations SET created_at = :ts, last_message_at = NULL WHERE id = :id"),
        {"ts": t_oldest, "id": UUID(conv_ids[3])},
    )
    await db_session.commit()

    tied_expected = sorted([conv_ids[1], conv_ids[2]], key=lambda v: UUID(v))
    expected_order = [conv_ids[0], *tied_expected, conv_ids[3]]

    resp = await client.get("/api/v1/conversations", headers=viewer_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["has_more"] is False
    assert body["next_cursor"] is None
    assert [item["id"] for item in body["items"]] == expected_order


async def test_list_conversations_keyset_pagination_and_malformed_cursor(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
    rate_limiter: InMemoryRateLimiter,
) -> None:
    viewer = await _register_user(
        client,
        fake_email_sender,
        display_name="Viewer Page",
        username="viewer_page",
        email="viewer_page@example.com",
    )
    viewer_headers = _auth_headers(viewer)

    conv_ids: list[str] = []
    base = datetime(2026, 12, 26, 10, 0, 0, tzinfo=UTC)
    for i in range(5):
        rate_limiter.reset_all()
        p = await _register_user(
            client,
            fake_email_sender,
            display_name=f"Page User {i}",
            username=f"page_user_{i}",
            email=f"page_user_{i}@example.com",
        )
        open_resp = await client.post(
            "/api/v1/conversations/dm",
            json={"recipient_id": _user_id(p)},
            headers=viewer_headers,
        )
        assert open_resp.status_code == 201
        cid = open_resp.json()["conversation"]["id"]
        conv_ids.append(cid)
        await db_session.execute(
            text("UPDATE conversations SET created_at = :ts WHERE id = :id"),
            {"ts": base + timedelta(minutes=i), "id": UUID(cid)},
        )
    await db_session.commit()

    # Expected newest -> oldest: 4, 3, 2, 1, 0
    expected = list(reversed(conv_ids))

    page1 = await client.get("/api/v1/conversations?limit=2", headers=viewer_headers)
    assert page1.status_code == 200
    body1 = page1.json()
    assert [item["id"] for item in body1["items"]] == expected[0:2]
    assert body1["has_more"] is True
    assert isinstance(body1["next_cursor"], str)

    page2 = await client.get(
        f"/api/v1/conversations?limit=2&cursor={body1['next_cursor']}",
        headers=viewer_headers,
    )
    assert page2.status_code == 200
    body2 = page2.json()
    assert [item["id"] for item in body2["items"]] == expected[2:4]
    assert body2["has_more"] is True
    assert isinstance(body2["next_cursor"], str)

    page3 = await client.get(
        f"/api/v1/conversations?limit=2&cursor={body2['next_cursor']}",
        headers=viewer_headers,
    )
    assert page3.status_code == 200
    body3 = page3.json()
    assert [item["id"] for item in body3["items"]] == expected[4:5]
    assert body3["has_more"] is False
    assert body3["next_cursor"] is None

    bad_cursor = await client.get(
        "/api/v1/conversations?cursor=not-a-valid-cursor",
        headers=viewer_headers,
    )
    assert bad_cursor.status_code == 422


async def test_list_and_get_conversation_include_preview_unread_and_empty_dm_continuity(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Summary",
        username="alice_sum",
        email="alice_sum@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Summary",
        username="bob_sum",
        email="bob_sum@example.com",
    )
    carol = await _register_user(
        client,
        fake_email_sender,
        display_name="Carol Empty",
        username="carol_emp",
        email="carol_emp@example.com",
    )
    alice_headers = _auth_headers(alice)
    bob_headers = _auth_headers(bob)

    # Empty DM opened solely by Alice.
    empty_resp = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": _user_id(carol)},
        headers=alice_headers,
    )
    assert empty_resp.status_code == 201
    empty_id = empty_resp.json()["conversation"]["id"]

    # Active DM between Alice and Bob.
    dm_resp = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": _user_id(bob)},
        headers=alice_headers,
    )
    assert dm_resp.status_code == 201
    dm_id = dm_resp.json()["conversation"]["id"]

    # Alice sends 1 message; Bob has not read it yet.
    m1 = await client.post(
        f"/api/v1/conversations/{dm_id}/messages",
        json={"body": "First from Alice"},
        headers=alice_headers,
    )
    assert m1.status_code == 201
    m1_seq = m1.json()["seq"]

    # Bob sends a multi-line message exceeding 200 code points.
    long_line = "line1\r\nline2\n" + ("x" * 210)
    m2 = await client.post(
        f"/api/v1/conversations/{dm_id}/messages",
        json={"body": long_line},
        headers=bob_headers,
    )
    assert m2.status_code == 201
    m2_seq = m2.json()["seq"]

    # Alice's sidebar: dm_id on top (unread=1 from Bob, preview collapsed and
    # truncated to 200 chars + ellipsis), empty_id below (preview=None, unread=0, sender=None).
    alice_list = await client.get("/api/v1/conversations", headers=alice_headers)
    assert alice_list.status_code == 200
    items = alice_list.json()["items"]
    assert [item["id"] for item in items] == [dm_id, empty_id]

    dm_row = items[0]
    assert dm_row["title"] == "Bob Summary"
    assert dm_row["effective_activity_at"] == dm_row["last_message_at"]
    assert dm_row["last_message_sender_id"] == _user_id(bob)
    expected_preview = ("line1 line2 " + ("x" * 210))[:200] + "…"
    assert dm_row["last_message_preview"] == expected_preview
    assert dm_row["unread_count"] == 1
    assert dm_row["first_unread_seq"] == m2_seq
    assert dm_row["last_read_seq"] is None

    empty_row = items[1]
    assert empty_row["title"] == "Carol Empty"
    assert empty_row["last_message_at"] is None
    assert empty_row["effective_activity_at"] == empty_row["created_at"]
    assert empty_row["last_message_preview"] is None
    assert empty_row["last_message_sender_id"] is None
    assert empty_row["unread_count"] == 0
    assert empty_row["first_unread_seq"] is None
    assert empty_row["last_read_seq"] is None

    # Bob's sidebar sees Alice's message as unread (excludes Bob's own message).
    bob_detail = await client.get(f"/api/v1/conversations/{dm_id}", headers=bob_headers)
    assert bob_detail.status_code == 200
    bob_row = bob_detail.json()
    assert bob_row["unread_count"] == 1
    assert bob_row["first_unread_seq"] == m1_seq
    assert bob_row["last_message_sender_id"] == _user_id(bob)
    assert bob_row["last_message_preview"] == expected_preview

    # Carol does NOT see Alice's empty DM.
    carol_list = await client.get("/api/v1/conversations", headers=_auth_headers(carol))
    assert carol_list.status_code == 200
    assert carol_list.json() == {"items": [], "has_more": False, "next_cursor": None}


async def test_mark_conversation_read_monotonic_clamp_noop_and_event_publish(
    app: FastAPI,
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice Read",
        username="alice_rd",
        email="alice_rd@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob Read",
        username="bob_rd",
        email="bob_rd@example.com",
    )
    charlie = await _register_user(
        client,
        fake_email_sender,
        display_name="Charlie Outsider",
        username="charlie_out",
        email="charlie_out@example.com",
    )
    alice_headers = _auth_headers(alice)
    bob_headers = _auth_headers(bob)
    charlie_headers = _auth_headers(charlie)

    published: list[tuple[UUID, dict[str, Any]]] = []
    broker = app.state.realtime_broker
    original_publish = broker.publish_to_user

    async def _spy_publish(user_id: UUID, event: dict[str, Any]) -> None:
        published.append((user_id, event))
        await original_publish(user_id, event)

    broker.publish_to_user = _spy_publish

    dm_resp = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": _user_id(bob)},
        headers=alice_headers,
    )
    assert dm_resp.status_code == 201
    conv_id = dm_resp.json()["conversation"]["id"]

    # 0-message DM read is a no-op with zero event emission.
    empty_read = await client.post(
        f"/api/v1/conversations/{conv_id}/read",
        json={},
        headers=alice_headers,
    )
    assert empty_read.status_code == 200
    assert empty_read.json() == {
        "conversation_id": conv_id,
        "last_read_seq": None,
        "unread_count": 0,
        "first_unread_seq": None,
        "last_read_at": None,
    }
    assert published == []

    # Alice sends 3 messages.
    seqs: list[int] = []
    for i in range(3):
        msg_resp = await client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"body": f"Message {i + 1}"},
            headers=alice_headers,
        )
        assert msg_resp.status_code == 201
        seqs.append(msg_resp.json()["seq"])

    published.clear()

    # Non-participant gets neutral 404.
    outsider_resp = await client.post(
        f"/api/v1/conversations/{conv_id}/read",
        json={"last_read_seq": seqs[0]},
        headers=charlie_headers,
    )
    assert outsider_resp.status_code == 404
    assert outsider_resp.json()["error"]["code"] == "conversation_unavailable"
    assert published == []

    # Validation rejects negative seq and unknown fields.
    assert (
        await client.post(
            f"/api/v1/conversations/{conv_id}/read",
            json={"last_read_seq": -1},
            headers=bob_headers,
        )
    ).status_code == 422
    assert (
        await client.post(
            f"/api/v1/conversations/{conv_id}/read",
            json={"extra": 1},
            headers=bob_headers,
        )
    ).status_code == 422

    # Bob marks seq=0 -> no-op, no event emitted.
    zero_read = await client.post(
        f"/api/v1/conversations/{conv_id}/read",
        json={"last_read_seq": 0},
        headers=bob_headers,
    )
    assert zero_read.status_code == 200
    assert zero_read.json()["last_read_seq"] is None
    assert zero_read.json()["unread_count"] == 3
    assert zero_read.json()["first_unread_seq"] == seqs[0]
    assert zero_read.json()["last_read_at"] is None
    assert published == []

    # Bob advances to first message -> unread drops 3 -> 2, emits read_state_updated to Bob only.
    first_read = await client.post(
        f"/api/v1/conversations/{conv_id}/read",
        json={"last_read_seq": seqs[0]},
        headers=bob_headers,
    )
    assert first_read.status_code == 200
    first_body = first_read.json()
    assert first_body["last_read_seq"] == seqs[0]
    assert first_body["unread_count"] == 2
    assert first_body["first_unread_seq"] == seqs[1]
    assert first_body["last_read_at"] is not None
    assert len(published) == 1
    assert published[0][0] == UUID(_user_id(bob))
    assert published[0][1]["type"] == "read_state_updated"
    assert published[0][1]["payload"]["unread_count"] == 2

    published.clear()

    # Repeating or moving backward is monotonic and emits zero events.
    same_read = await client.post(
        f"/api/v1/conversations/{conv_id}/read",
        json={"last_read_seq": seqs[0]},
        headers=bob_headers,
    )
    assert same_read.status_code == 200
    assert same_read.json()["last_read_seq"] == seqs[0]
    assert same_read.json()["unread_count"] == 2
    assert published == []

    # Oversized seq clamps to current max seq (seqs[2]) and clears unread.
    clamp_read = await client.post(
        f"/api/v1/conversations/{conv_id}/read",
        json={"last_read_seq": 999_999},
        headers=bob_headers,
    )
    assert clamp_read.status_code == 200
    clamp_body = clamp_read.json()
    assert clamp_body["last_read_seq"] == seqs[2]
    assert clamp_body["unread_count"] == 0
    assert clamp_body["first_unread_seq"] is None
    assert clamp_body["last_read_at"] is not None
    assert len(published) == 1
    assert published[0][1]["type"] == "read_state_updated"
    assert published[0][1]["payload"]["last_read_seq"] == seqs[2]
    assert published[0][1]["payload"]["unread_count"] == 0


async def test_mark_conversation_read_enforces_rate_limit(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    alice = await _register_user(
        client,
        fake_email_sender,
        display_name="Alice RL",
        username="alice_rl",
        email="alice_rl@example.com",
    )
    bob = await _register_user(
        client,
        fake_email_sender,
        display_name="Bob RL",
        username="bob_rl",
        email="bob_rl@example.com",
    )
    alice_headers = _auth_headers(alice)

    dm_resp = await client.post(
        "/api/v1/conversations/dm",
        json={"recipient_id": _user_id(bob)},
        headers=alice_headers,
    )
    conv_id = dm_resp.json()["conversation"]["id"]

    for _ in range(CONVERSATION_READ_USER_RULE.max_attempts):
        resp = await client.post(
            f"/api/v1/conversations/{conv_id}/read",
            json={},
            headers=alice_headers,
        )
        assert resp.status_code == 200

    throttled = await client.post(
        f"/api/v1/conversations/{conv_id}/read",
        json={},
        headers=alice_headers,
    )
    assert throttled.status_code == 429
    assert throttled.headers.get("retry-after") is not None
    assert throttled.json()["error"]["code"] == "rate_limited"


async def test_list_conversations_filter_all_dm_groups_and_unread_full_set(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    db_session: AsyncSession,
    rate_limiter: InMemoryRateLimiter,
) -> None:
    viewer = await _register_user(
        client,
        fake_email_sender,
        display_name="Viewer Filter",
        username="viewer_flt",
        email="viewer_flt@example.com",
    )
    viewer_headers = _auth_headers(viewer)

    partners: list[dict[str, object]] = []
    conv_ids: list[str] = []
    for i in range(4):
        rate_limiter.reset_all()
        partner = await _register_user(
            client,
            fake_email_sender,
            display_name=f"Filter Partner {i}",
            username=f"flt_partner_{i}",
            email=f"flt_partner_{i}@example.com",
        )
        partners.append(partner)
        open_resp = await client.post(
            "/api/v1/conversations/dm",
            json={"recipient_id": _user_id(partner)},
            headers=viewer_headers,
        )
        assert open_resp.status_code == 201
        conv_ids.append(open_resp.json()["conversation"]["id"])

    # conv_0: oldest, UNREAD (partner 0 sends a message — sits beyond page 1 of all with limit=2)
    m0 = await client.post(
        f"/api/v1/conversations/{conv_ids[0]}/messages",
        json={"body": "Older unread"},
        headers=_auth_headers(partners[0]),
    )
    assert m0.status_code == 201

    # conv_1: empty 0-message DM opened by viewer (read / 0 unread)
    # conv_2: READ DM (partner 2 sends a message and viewer marks it read)
    m2 = await client.post(
        f"/api/v1/conversations/{conv_ids[2]}/messages",
        json={"body": "Already read"},
        headers=_auth_headers(partners[2]),
    )
    assert m2.status_code == 201
    mark_read_resp = await client.post(
        f"/api/v1/conversations/{conv_ids[2]}/read",
        json={"last_read_seq": m2.json()["seq"]},
        headers=viewer_headers,
    )
    assert mark_read_resp.status_code == 200

    # conv_3: newest, UNREAD (partner 3 sends a message)
    m3 = await client.post(
        f"/api/v1/conversations/{conv_ids[3]}/messages",
        json={"body": "Newest unread"},
        headers=_auth_headers(partners[3]),
    )
    assert m3.status_code == 201

    # Set deterministic activity order: conv_3 (newest) > conv_2 > conv_1 > conv_0 (oldest)
    base = datetime(2026, 12, 26, 14, 0, 0, tzinfo=UTC)
    created_base = base - timedelta(minutes=10)
    for idx, cid in enumerate(conv_ids):
        ts = base + timedelta(minutes=idx * 5)
        if idx == 1:
            await db_session.execute(
                text(
                    "UPDATE conversations SET created_at = :ts, last_message_at = NULL "
                    "WHERE id = :id"
                ),
                {"ts": ts, "id": UUID(cid)},
            )
        else:
            await db_session.execute(
                text(
                    "UPDATE conversations SET created_at = :created_ts, last_message_at = :ts "
                    "WHERE id = :id"
                ),
                {"created_ts": created_base, "ts": ts, "id": UUID(cid)},
            )
    await db_session.commit()

    expected_all = [conv_ids[3], conv_ids[2], conv_ids[1], conv_ids[0]]

    # filter=all returns full ordered set
    all_resp = await client.get("/api/v1/conversations?filter=all", headers=viewer_headers)
    assert all_resp.status_code == 200
    assert [item["id"] for item in all_resp.json()["items"]] == expected_all

    # filter=dm returns all DMs in DESC activity order
    dm_resp = await client.get("/api/v1/conversations?filter=dm", headers=viewer_headers)
    assert dm_resp.status_code == 200
    assert [item["id"] for item in dm_resp.json()["items"]] == expected_all

    # filter=groups returns empty page with zero synthetic groups
    groups_resp = await client.get("/api/v1/conversations?filter=groups", headers=viewer_headers)
    assert groups_resp.status_code == 200
    assert groups_resp.json() == {"items": [], "has_more": False, "next_cursor": None}

    # Confirm conv_0 sits beyond page 1 of all (limit=2)
    all_page1 = await client.get("/api/v1/conversations?limit=2", headers=viewer_headers)
    assert all_page1.status_code == 200
    assert [item["id"] for item in all_page1.json()["items"]] == [conv_ids[3], conv_ids[2]]

    # filter=unread queries full authorized set (includes conv_0 even beyond page 1 of all)
    unread_page1 = await client.get(
        "/api/v1/conversations?filter=unread&limit=1",
        headers=viewer_headers,
    )
    assert unread_page1.status_code == 200
    ubody1 = unread_page1.json()
    assert [item["id"] for item in ubody1["items"]] == [conv_ids[3]]
    assert ubody1["has_more"] is True
    assert isinstance(ubody1["next_cursor"], str)

    unread_page2 = await client.get(
        f"/api/v1/conversations?filter=unread&limit=1&cursor={ubody1['next_cursor']}",
        headers=viewer_headers,
    )
    assert unread_page2.status_code == 200
    ubody2 = unread_page2.json()
    assert [item["id"] for item in ubody2["items"]] == [conv_ids[0]]
    assert ubody2["has_more"] is False
    assert ubody2["next_cursor"] is None

    # After reading conv_3, filter=unread reflects change immediately
    mark_3 = await client.post(
        f"/api/v1/conversations/{conv_ids[3]}/read",
        json={"last_read_seq": m3.json()["seq"]},
        headers=viewer_headers,
    )
    assert mark_3.status_code == 200
    unread_after = await client.get("/api/v1/conversations?filter=unread", headers=viewer_headers)
    assert unread_after.status_code == 200
    assert [item["id"] for item in unread_after.json()["items"]] == [conv_ids[0]]


@pytest.mark.parametrize("bad_filter", ["invalid", "", "ALL", "group"])
async def test_list_conversations_rejects_invalid_filter_with_422(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    bad_filter: str,
) -> None:
    viewer = await _register_user(
        client,
        fake_email_sender,
        display_name="Viewer BadFlt",
        username="viewer_badflt",
        email="viewer_badflt@example.com",
    )
    resp = await client.get(
        f"/api/v1/conversations?filter={bad_filter}",
        headers=_auth_headers(viewer),
    )
    assert resp.status_code == 422
