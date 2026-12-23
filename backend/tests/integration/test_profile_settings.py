from __future__ import annotations

import httpx
import pytest

from app.modules.accounts.infrastructure.fake_email import FakeEmailSender


async def _register_user(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    *,
    display_name: str = "Alex R.",
    username: str = "Alex_Rivera",
    email: str = "Alex@Example.com",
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
    assert resp.status_code == 201
    fake_email_sender.clear()
    return resp.json()  # type: ignore[no-any-return]


async def _login_user(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    *,
    identifier: str = "Alex_Rivera",
    password: str = "Strong!Pass1",
) -> dict[str, object]:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": identifier, "password": password},
    )
    assert resp.status_code == 200
    fake_email_sender.clear()
    return resp.json()  # type: ignore[no-any-return]


async def test_patch_me_trims_outer_whitespace_preserves_internal_spaces_and_casing(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    session_a = await _register_user(client, fake_email_sender)
    session_b = await _login_user(client, fake_email_sender)
    access_a = str(session_a["access_token"])
    access_b = str(session_b["access_token"])

    resp = await client.patch(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {access_a}"},
        json={"display_name": "  Alex  Rivera  "},
    )
    assert resp.status_code == 200
    assert resp.headers.get("cache-control") == "no-store"
    assert resp.headers.get("pragma") == "no-cache"

    updated = resp.json()
    assert updated["display_name"] == "Alex  Rivera"
    assert updated["username"] == "Alex_Rivera"
    assert updated["email"] == "Alex@Example.com"
    assert updated["id"] == session_a["user"]["id"]  # type: ignore[index]

    get_a = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {access_a}"},
    )
    assert get_a.status_code == 200
    assert get_a.json()["display_name"] == "Alex  Rivera"
    assert get_a.json()["username"] == "Alex_Rivera"
    assert get_a.json()["email"] == "Alex@Example.com"

    get_b = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {access_b}"},
    )
    assert get_b.status_code == 200
    assert get_b.json()["display_name"] == "Alex  Rivera"


async def test_patch_me_accepts_unicode_emojis_and_boundary_lengths(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    session = await _register_user(client, fake_email_sender)
    headers = {"Authorization": f"Bearer {session['access_token']}"}

    for raw, expected in [
        ("A", "A"),
        ("  " + ("x" * 50) + "  ", "x" * 50),
        ("  Sofía Méndez 👋  ", "Sofía Méndez 👋"),
    ]:
        resp = await client.patch("/api/v1/users/me", headers=headers, json={"display_name": raw})
        assert resp.status_code == 200, f"failed for {raw!r}: {resp.text}"
        assert resp.json()["display_name"] == expected


async def test_patch_me_noop_save_returns_200_and_preserves_identity(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    session = await _register_user(client, fake_email_sender, display_name="Alex Rivera")
    headers = {"Authorization": f"Bearer {session['access_token']}"}

    exact_resp = await client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={"display_name": "Alex Rivera"},
    )
    assert exact_resp.status_code == 200
    assert exact_resp.json()["display_name"] == "Alex Rivera"
    assert exact_resp.json()["username"] == "Alex_Rivera"
    assert exact_resp.json()["email"] == "Alex@Example.com"

    padded_resp = await client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={"display_name": "  Alex Rivera  "},
    )
    assert padded_resp.status_code == 200
    assert padded_resp.json()["display_name"] == "Alex Rivera"


@pytest.mark.parametrize(
    "invalid_name",
    [
        "",
        "   ",
        "a" * 51,
        "Alex\nRivera",
        "Alex\rRivera",
        "Alex\tRivera",
        "Alex\u200bRivera",
        "\u200d\ufe0f",
    ],
)
async def test_patch_me_rejects_invalid_display_names_without_changing_prior_value(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    invalid_name: str,
) -> None:
    session = await _register_user(client, fake_email_sender, display_name="Alex Rivera")
    headers = {"Authorization": f"Bearer {session['access_token']}"}

    resp = await client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={"display_name": invalid_name},
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["field_errors"]["display_name"]

    get_resp = await client.get("/api/v1/users/me", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["display_name"] == "Alex Rivera"


@pytest.mark.parametrize(
    "payload,extra_field",
    [
        ({"display_name": "Alex Rivera", "username": "new_name"}, "username"),
        ({"display_name": "Alex Rivera", "email": "new@example.com"}, "email"),
    ],
)
async def test_patch_me_rejects_extra_fields_username_and_email(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
    payload: dict[str, str],
    extra_field: str,
) -> None:
    session = await _register_user(client, fake_email_sender, display_name="Alex R.")
    headers = {"Authorization": f"Bearer {session['access_token']}"}

    resp = await client.patch("/api/v1/users/me", headers=headers, json=payload)
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["field_errors"][extra_field] == ["This field cannot be modified."]

    get_resp = await client.get("/api/v1/users/me", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["display_name"] == "Alex R."
    assert get_resp.json()["username"] == "Alex_Rivera"
    assert get_resp.json()["email"] == "Alex@Example.com"


async def test_patch_me_requires_active_authentication(
    client: httpx.AsyncClient,
    fake_email_sender: FakeEmailSender,
) -> None:
    expected_error = {
        "error": {
            "code": "session_invalid",
            "message": "Your session has ended. Please sign in again.",
            "field_errors": {},
        }
    }

    unauth = await client.patch("/api/v1/users/me", json={"display_name": "Alex Rivera"})
    assert unauth.status_code == 401
    assert unauth.json() == expected_error

    malformed = await client.patch(
        "/api/v1/users/me",
        headers={"Authorization": "Bearer not-a-jwt"},
        json={"display_name": "Alex Rivera"},
    )
    assert malformed.status_code == 401
    assert malformed.json() == expected_error

    session = await _register_user(client, fake_email_sender)
    access_token = str(session["access_token"])
    refresh_token = str(session["refresh_token"])

    logout = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"refresh_token": refresh_token},
    )
    assert logout.status_code == 204

    revoked = await client.patch(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"display_name": "Alex Rivera"},
    )
    assert revoked.status_code == 401
    assert revoked.json() == expected_error
