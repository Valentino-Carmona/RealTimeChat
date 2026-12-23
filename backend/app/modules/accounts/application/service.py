from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.rate_limit import REGISTER_IP_RULE, RateLimiter
from app.modules.accounts.api.schemas import AuthSessionResponse, RegisterRequest, UserProfile
from app.modules.accounts.domain.entities import EmailMessage
from app.modules.accounts.domain.errors import (
    AccountConflictError,
    AccountValidationError,
    EmailTakenError,
    RateLimitedError,
    UsernameTakenError,
)
from app.modules.accounts.domain.validators import (
    validate_display_name,
    validate_email,
    validate_password,
    validate_username,
)
from app.modules.accounts.infrastructure.email_templates import build_welcome_email
from app.modules.accounts.infrastructure.repository import AccountsRepository
from app.modules.accounts.infrastructure.security import (
    ACCESS_TOKEN_TTL_SECONDS,
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
)


def _extract_pg_error_info(exc: IntegrityError) -> tuple[str | None, str, str]:
    orig = exc.orig
    cause = getattr(orig, "__cause__", None)
    pgcode = getattr(orig, "pgcode", None) or getattr(cause, "pgcode", None)
    constraint_name = (
        getattr(orig, "constraint_name", None) or getattr(cause, "constraint_name", None) or ""
    )
    detail = str(orig)
    return pgcode, str(constraint_name), detail


def _translate_unique_violation(exc: IntegrityError) -> UsernameTakenError | EmailTakenError | None:
    pgcode, constraint_name, detail = _extract_pg_error_info(exc)
    if pgcode != "23505" and "unique constraint" not in detail.lower():
        return None

    combined = f"{constraint_name} {detail}"
    if "uq_users_username_normalized" in combined:
        return UsernameTakenError()
    if "uq_users_email_normalized" in combined:
        return EmailTakenError()
    return None


class AccountsService:
    def __init__(
        self,
        *,
        session: AsyncSession,
        settings: Settings,
        rate_limiter: RateLimiter,
    ) -> None:
        self._session = session
        self._settings = settings
        self._rate_limiter = rate_limiter
        self._repo = AccountsRepository(session)

    async def register(
        self,
        payload: RegisterRequest,
        *,
        client_ip: str,
    ) -> tuple[AuthSessionResponse, EmailMessage]:
        decision = self._rate_limiter.check(f"register:ip:{client_ip}", REGISTER_IP_RULE)
        if not decision.allowed:
            raise RateLimitedError(decision.retry_after_seconds)

        field_errors: dict[str, list[str]] = {}
        display_name, display_name_errors = validate_display_name(payload.display_name)
        if display_name_errors:
            field_errors["display_name"] = display_name_errors

        username, username_errors = validate_username(payload.username)
        if username_errors:
            field_errors["username"] = username_errors

        email, email_errors = validate_email(payload.email)
        if email_errors:
            field_errors["email"] = email_errors

        password_errors = validate_password(payload.password)
        if password_errors:
            field_errors["password"] = password_errors

        if field_errors:
            raise AccountValidationError(field_errors)

        existing_username = await self._repo.get_user_by_username_normalized(username.lower())
        existing_email = await self._repo.get_user_by_email_normalized(email.lower())
        if existing_username is not None and existing_email is not None:
            raise AccountConflictError(
                {
                    "username": ["This username is already taken."],
                    "email": ["This email address is already registered."],
                }
            )
        if existing_username is not None:
            raise UsernameTakenError()
        if existing_email is not None:
            raise EmailTakenError()

        password_hash = await hash_password(payload.password)
        now_utc = datetime.now(UTC)
        expires_at = now_utc + timedelta(days=self._settings.session_inactivity_days)
        raw_refresh_token = generate_opaque_token()
        refresh_token_hash = hash_token(raw_refresh_token)

        try:
            user = await self._repo.create_user(
                display_name=display_name,
                username=username,
                email=email,
                password_hash=password_hash,
                now_utc=now_utc,
            )
            device_session = await self._repo.create_device_session(
                user_id=user.id,
                refresh_token_hash=refresh_token_hash,
                now_utc=now_utc,
                expires_at=expires_at,
            )
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            translated = _translate_unique_violation(exc)
            if translated is not None:
                raise translated from exc
            raise

        access_token = create_access_token(
            user_id=user.id,
            session_id=device_session.id,
            secret_key=self._settings.jwt_secret_key,
            ttl_seconds=ACCESS_TOKEN_TTL_SECONDS,
            now_utc=now_utc,
        )
        welcome_email = build_welcome_email(
            to_email=user.email,
            display_name=user.display_name,
            username=user.username,
        )
        response = AuthSessionResponse(
            access_token=access_token,
            refresh_token=raw_refresh_token,
            token_type="bearer",
            expires_in=ACCESS_TOKEN_TTL_SECONDS,
            user=UserProfile.from_entity(user),
        )
        return response, welcome_email
