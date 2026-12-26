from __future__ import annotations

import httpx
import pytest

from app.core.rate_limit import InMemoryRateLimiter
from app.modules.accounts.infrastructure.fake_email import FakeEmailSender


async def _register_user(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    *,
    display_name: str,
    username: str,
    email: str,
    password: str = "Strong!Pass1",
) -> dict[str, object]:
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
    return resp.json()  # type: ignore[no-any-return]


def _auth_headers(session: dict[str, object]) -> dict[str, str]:
    return {"Authorization": f"Bearer {session['access_token']}"}


async def test_directory_search_matches_display_name_and_username_case_insensitively(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    viewer = await _register_user(
        client,
        fake_email_sender,
        display_name="Alex Viewer",
        username="alex_v",
        email="alex@example.com",
    )
    marco = await _register_user(
        client,
        fake_email_sender,
        display_name="Marco Diaz",
        username="marco_d",
        email="marco@example.com",
    )
    maria = await _register_user(
        client,
        fake_email_sender,
        display_name="Maria Lopez",
        username="mlopez",
        email="maria@example.com",
    )
    sofia = await _register_user(
        client,
        fake_email_sender,
        display_name="Sofia  Rios",
        username="Sofia_2026",
        email="sofia@example.com",
    )

    headers = _auth_headers(viewer)

    mar_resp = await client.get("/api/v1/users/search", params={"q": "mar"}, headers=headers)
    assert mar_resp.status_code == 200
    assert mar_resp.headers.get("cache-control") == "no-store"
    assert mar_resp.headers.get("pragma") == "no-cache"

    mar_items = mar_resp.json()["items"]
    assert [item["username"] for item in mar_items] == ["marco_d", "mlopez"]
    assert [item["id"] for item in mar_items] == [
        marco["user"]["id"],  # type: ignore[index]
        maria["user"]["id"],  # type: ignore[index]
    ]
    for item in mar_items:
        assert set(item.keys()) == {"id", "display_name", "username"}
        assert "email" not in item
        assert "password_hash" not in item

    sofia_resp = await client.get("/api/v1/users/search", params={"q": "sofia"}, headers=headers)
    assert sofia_resp.status_code == 200
    assert sofia_resp.json()["items"] == [
        {
            "id": sofia["user"]["id"],  # type: ignore[index]
            "display_name": "Sofia  Rios",
            "username": "Sofia_2026",
        }
    ]

    at_sofia_resp = await client.get(
        "/api/v1/users/search", params={"q": "@sofia"}, headers=headers
    )
    assert at_sofia_resp.status_code == 200
    assert at_sofia_resp.json()["items"] == [
        {
            "id": sofia["user"]["id"],  # type: ignore[index]
            "display_name": "Sofia  Rios",
            "username": "Sofia_2026",
        }
    ]

    # Leading @ matches username only, not display_name.
    at_rios_resp = await client.get("/api/v1/users/search", params={"q": "@rios"}, headers=headers)
    assert at_rios_resp.status_code == 200
    assert at_rios_resp.json()["items"] == []


async def test_directory_search_escapes_literal_wildcards(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    viewer = await _register_user(
        client,
        fake_email_sender,
        display_name="Viewer",
        username="viewer_user",
        email="viewer@example.com",
    )
    await _register_user(
        client,
        fake_email_sender,
        display_name="Normal Person",
        username="normaluser",
        email="normal@example.com",
    )
    underscore_user = await _register_user(
        client,
        fake_email_sender,
        display_name="Under Score",
        username="under_score",
        email="under@example.com",
    )
    percent_user = await _register_user(
        client,
        fake_email_sender,
        display_name="100% Real",
        username="hundredpct",
        email="percent@example.com",
    )
    backslash_user = await _register_user(
        client,
        fake_email_sender,
        display_name="Path\\User",
        username="pathuser",
        email="path@example.com",
    )

    headers = _auth_headers(viewer)

    underscore_resp = await client.get("/api/v1/users/search", params={"q": "_"}, headers=headers)
    assert underscore_resp.status_code == 200
    assert [u["id"] for u in underscore_resp.json()["items"]] == [
        underscore_user["user"]["id"]  # type: ignore[index]
    ]

    percent_resp = await client.get("/api/v1/users/search", params={"q": "%"}, headers=headers)
    assert percent_resp.status_code == 200
    assert [u["id"] for u in percent_resp.json()["items"]] == [
        percent_user["user"]["id"]  # type: ignore[index]
    ]

    backslash_resp = await client.get("/api/v1/users/search", params={"q": "\\"}, headers=headers)
    assert backslash_resp.status_code == 200
    assert [u["id"] for u in backslash_resp.json()["items"]] == [
        backslash_user["user"]["id"]  # type: ignore[index]
    ]


@pytest.mark.parametrize("query", ["", "   ", "@", "  @  "])
async def test_directory_search_empty_or_lone_at_returns_empty_without_dump(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    query: str,
) -> None:
    viewer = await _register_user(
        client,
        fake_email_sender,
        display_name="Viewer",
        username="viewer_one",
        email="viewer1@example.com",
    )
    await _register_user(
        client,
        fake_email_sender,
        display_name="Other User",
        username="other_one",
        email="other1@example.com",
    )

    resp = await client.get(
        "/api/v1/users/search", params={"q": query}, headers=_auth_headers(viewer)
    )
    assert resp.status_code == 200
    assert resp.json() == {"items": []}


async def test_directory_search_excludes_self(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    viewer = await _register_user(
        client,
        fake_email_sender,
        display_name="Unique Self Name",
        username="uniqueself",
        email="self@example.com",
    )
    headers = _auth_headers(viewer)

    by_name = await client.get("/api/v1/users/search", params={"q": "Unique Self"}, headers=headers)
    assert by_name.status_code == 200
    assert by_name.json() == {"items": []}

    by_username = await client.get(
        "/api/v1/users/search", params={"q": "@uniqueself"}, headers=headers
    )
    assert by_username.status_code == 200
    assert by_username.json() == {"items": []}


async def test_directory_search_caps_results_at_20_deterministically(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    rate_limiter: InMemoryRateLimiter,
) -> None:
    viewer = await _register_user(
        client,
        fake_email_sender,
        display_name="Cap Viewer",
        username="capviewer",
        email="capviewer@example.com",
    )
    for idx in range(25):
        rate_limiter.reset_all()
        await _register_user(
            client,
            fake_email_sender,
            display_name=f"Member {idx:02d}",
            username=f"member_{idx:02d}",
            email=f"member{idx:02d}@example.com",
        )

    resp = await client.get(
        "/api/v1/users/search", params={"q": "member"}, headers=_auth_headers(viewer)
    )
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 20
    assert [item["display_name"] for item in items] == [f"Member {idx:02d}" for idx in range(20)]


async def test_directory_search_validates_max_length_and_auth(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    unauth = await client.get("/api/v1/users/search", params={"q": "mar"})
    assert unauth.status_code == 401
    assert unauth.headers.get("cache-control") == "no-store"

    session = await _register_user(
        client,
        fake_email_sender,
        display_name="Auth Tester",
        username="authtester",
        email="authtester@example.com",
    )
    headers = _auth_headers(session)

    too_long = await client.get("/api/v1/users/search", params={"q": "a" * 101}, headers=headers)
    assert too_long.status_code == 422

    logout_resp = await client.post("/api/v1/auth/logout", headers=headers)
    assert logout_resp.status_code == 204

    revoked = await client.get("/api/v1/users/search", params={"q": "mar"}, headers=headers)
    assert revoked.status_code == 401


async def test_directory_search_rate_limits_30_per_60s(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    session = await _register_user(
        client,
        fake_email_sender,
        display_name="Rate Tester",
        username="ratetester",
        email="ratetester@example.com",
    )
    headers = _auth_headers(session)

    for _ in range(30):
        resp = await client.get("/api/v1/users/search", params={"q": ""}, headers=headers)
        assert resp.status_code == 200

    throttled = await client.get("/api/v1/users/search", params={"q": ""}, headers=headers)
    assert throttled.status_code == 429
    assert int(throttled.headers["retry-after"]) >= 1
    body = throttled.json()
    assert body["error"]["code"] == "rate_limited"
    assert body["error"]["message"] == "Too many attempts. Please wait a moment and try again."
