from __future__ import annotations

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict

from app.core.errors import (
    AppError,
    _http_status_code_name,
    build_error_payload,
    register_exception_handlers,
)


class _StrictPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str


def _build_test_app() -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/app-error")
    async def route_app_error() -> None:
        raise AppError(
            status_code=409,
            code="conflict",
            message="Resource already exists.",
            field_errors={"name": ["Already taken."]},
            headers={"X-Custom": "1"},
        )

    @app.post("/validate")
    async def route_validate(payload: _StrictPayload) -> dict[str, str]:
        return {"name": payload.name}

    @app.get("/http-error/{code}")
    async def route_http_error(code: int) -> None:
        raise HTTPException(status_code=code, detail="Boom", headers={"Retry-After": "10"})

    @app.get("/unexpected")
    async def route_unexpected() -> None:
        raise RuntimeError("secret-internal-failure")

    return app


def test_build_error_payload_copies_field_errors() -> None:
    payload = build_error_payload(code="err", message="msg", field_errors={"a": ["x"]})
    assert payload == {"error": {"code": "err", "message": "msg", "field_errors": {"a": ["x"]}}}


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (401, "session_invalid"),
        (403, "forbidden"),
        (404, "not_found"),
        (429, "rate_limited"),
        (418, "http_418"),
    ],
)
def test_http_status_code_name(code: int, expected: str) -> None:
    assert _http_status_code_name(code) == expected


async def test_exception_handlers_return_uniform_contract() -> None:
    app = _build_test_app()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://testserver",
    ) as client:
        r_app = await client.get("/app-error")
        assert r_app.status_code == 409
        assert r_app.headers["x-custom"] == "1"
        assert r_app.json() == {
            "error": {
                "code": "conflict",
                "message": "Resource already exists.",
                "field_errors": {"name": ["Already taken."]},
            }
        }

        r_missing = await client.post("/validate", json={})
        assert r_missing.status_code == 422
        assert r_missing.json()["error"]["field_errors"]["name"] == ["This field is required."]

        r_extra = await client.post("/validate", json={"name": "ok", "extra_field": "no"})
        assert r_extra.status_code == 422
        assert r_extra.json()["error"]["field_errors"]["extra_field"] == [
            "This field cannot be modified."
        ]

        r_http = await client.get("/http-error/429")
        assert r_http.status_code == 429
        assert r_http.headers["retry-after"] == "10"
        assert r_http.json()["error"]["code"] == "rate_limited"

        r_unexp = await client.get("/unexpected")
        assert r_unexp.status_code == 500
        assert r_unexp.json()["error"]["code"] == "internal_error"
        assert "secret-internal-failure" not in r_unexp.text
