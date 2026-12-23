from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest

from app.modules.accounts.infrastructure.security import (
    ACCESS_TOKEN_TTL_SECONDS,
    ARGON2_MEMORY_COST,
    ARGON2_PARALLELISM,
    ARGON2_TIME_COST,
    create_access_token,
    decode_access_token,
    generate_opaque_token,
    get_dummy_password_hash,
    hash_password,
    hash_token,
    verify_dummy_password,
    verify_password,
)


async def test_argon2id_hash_parameters_and_verification() -> None:
    hashed = await hash_password(" Str0ng!Pass1 ")
    assert hashed.startswith("$argon2id$")
    assert f"m={ARGON2_MEMORY_COST},t={ARGON2_TIME_COST},p={ARGON2_PARALLELISM}" in hashed
    assert ARGON2_TIME_COST == 2
    assert ARGON2_MEMORY_COST == 19456
    assert ARGON2_PARALLELISM == 1

    # Untrimmed whitespace sensitivity (INV-4)
    assert await verify_password(" Str0ng!Pass1 ", hashed) is True
    assert await verify_password("Str0ng!Pass1", hashed) is False
    assert await verify_password("wrong", hashed) is False


async def test_dummy_password_hash_is_cached_and_returns_false() -> None:
    first = get_dummy_password_hash()
    second = get_dummy_password_hash()
    assert first == second
    assert first.startswith("$argon2id$")
    assert await verify_dummy_password("anything") is False


def test_access_token_roundtrip_and_ttl() -> None:
    user_id = uuid4()
    session_id = uuid4()
    secret = "s" * 32
    now = datetime(2026, 12, 23, 12, 0, 0, tzinfo=UTC)

    token = create_access_token(
        user_id=user_id,
        session_id=session_id,
        secret_key=secret,
        now_utc=now,
    )
    claims = decode_access_token(token, secret_key=secret, now_utc=now + timedelta(minutes=14))
    assert claims.user_id == user_id
    assert claims.session_id == session_id
    assert claims.expires_at - claims.issued_at == ACCESS_TOKEN_TTL_SECONDS
    assert ACCESS_TOKEN_TTL_SECONDS == 900


def test_access_token_rejects_expired_tampered_and_wrong_typ() -> None:
    user_id = uuid4()
    session_id = uuid4()
    secret = "s" * 32
    now = datetime(2026, 12, 23, 12, 0, 0, tzinfo=UTC)

    token = create_access_token(
        user_id=user_id,
        session_id=session_id,
        secret_key=secret,
        now_utc=now,
    )

    with pytest.raises(ValueError):
        decode_access_token(token, secret_key=secret, now_utc=now + timedelta(minutes=15))

    with pytest.raises(ValueError):
        decode_access_token(token, secret_key="wrong-secret-" + "x" * 20, now_utc=now)

    wrong_typ = jwt.encode(
        {
            "sub": str(user_id),
            "sid": str(session_id),
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=15)).timestamp()),
            "typ": "refresh",
        },
        secret,
        algorithm="HS256",
    )
    with pytest.raises(ValueError):
        decode_access_token(wrong_typ, secret_key=secret, now_utc=now)


def test_opaque_token_and_sha256_digest() -> None:
    t1 = generate_opaque_token()
    t2 = generate_opaque_token()
    assert t1 != t2
    assert len(t1) >= 43

    digest = hash_token(t1)
    assert len(digest) == 64
    assert digest == hashlib.sha256(t1.encode("utf-8")).hexdigest()
