from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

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
) -> None:
    viewer = await _register_user(
        client,
        fake_email_sender,
        display_name="Viewer Page",
        username="viewer_page",
        email="viewer_page@example.com",
    )
    viewer_headers = _auth_headers(viewer)

    # Bypass open-DM rate limit by creating 52 partners and inserting DMs directly via SQL?
    # Better: use app.state.rate_limiter reset or create 5 DMs for limit=2 + verify default=50.
    conv_ids: list[str] = []
    base = datetime(2026, 12, 26, 10, 0, 0, tzinfo=UTC)
    for i in range(5):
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
    m1_seq = m1.json()["message"]["seq"]

    # Bob sends a multi-line message exceeding 200 code points.
    long_line = "line1\r\nline2\n" + ("x" * 210)
    m2 = await client.post(
        f"/api/v1/conversations/{dm_id}/messages",
        json={"body": long_line},
        headers=bob_headers,
    )
    assert m2.status_code == 201
    m2_seq = m2.json()["message"]["seq"]

    # Alice's sidebar: dm_id on top (unread=1 from Bob, preview collapsed & truncated to 200 + ellipsis),
    # empty_id below (preview=None, unread=0, sender=None).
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
