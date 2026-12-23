from __future__ import annotations

import asyncio
import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any
from uuid import UUID

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

ARGON2_TIME_COST = 2
ARGON2_MEMORY_COST = 19456
ARGON2_PARALLELISM = 1
ACCESS_TOKEN_TTL_SECONDS = 900
_JWT_ALGORITHM = "HS256"

_password_hasher = PasswordHash(
    (
        Argon2Hasher(
            time_cost=ARGON2_TIME_COST,
            memory_cost=ARGON2_MEMORY_COST,
            parallelism=ARGON2_PARALLELISM,
        ),
    )
)


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    user_id: UUID
    session_id: UUID
    issued_at: int
    expires_at: int


def _hash_password_sync(password: str) -> str:
    return _password_hasher.hash(password)


def _verify_password_sync(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password, password_hash)
    except Exception:
        return False


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_hash_password_sync, password)


async def verify_password(password: str, password_hash: str) -> bool:
    return await asyncio.to_thread(_verify_password_sync, password, password_hash)


@lru_cache(maxsize=1)
def get_dummy_password_hash() -> str:
    return _hash_password_sync("dummy-anti-enumeration-secret-!A1")


async def verify_dummy_password(password: str) -> bool:
    dummy_hash = get_dummy_password_hash()
    await verify_password(password, dummy_hash)
    return False


def create_access_token(
    *,
    user_id: UUID,
    session_id: UUID,
    secret_key: str,
    ttl_seconds: int = ACCESS_TOKEN_TTL_SECONDS,
    now_utc: datetime | None = None,
) -> str:
    now = now_utc or datetime.now(UTC)
    iat = int(now.timestamp())
    exp = iat + ttl_seconds
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "sid": str(session_id),
        "iat": iat,
        "exp": exp,
        "typ": "access",
    }
    return jwt.encode(payload, secret_key, algorithm=_JWT_ALGORITHM)


def decode_access_token(
    token: str,
    *,
    secret_key: str,
    now_utc: datetime | None = None,
) -> AccessTokenClaims:
    now = now_utc or datetime.now(UTC)
    try:
        payload = jwt.decode(
            token,
            secret_key,
            algorithms=[_JWT_ALGORITHM],
            options={
                "require": ["sub", "sid", "iat", "exp", "typ"],
                "verify_exp": False,
            },
        )
    except jwt.PyJWTError as exc:
        raise ValueError("Invalid access token.") from exc

    if payload.get("typ") != "access":
        raise ValueError("Invalid access token type.")

    try:
        iat = int(payload["iat"])
        exp = int(payload["exp"])
        user_id = UUID(str(payload["sub"]))
        session_id = UUID(str(payload["sid"]))
    except (TypeError, ValueError) as exc:
        raise ValueError("Malformed access token claims.") from exc

    if int(now.timestamp()) >= exp:
        raise ValueError("Access token expired.")

    return AccessTokenClaims(
        user_id=user_id,
        session_id=session_id,
        issued_at=iat,
        expires_at=exp,
    )


def generate_opaque_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
