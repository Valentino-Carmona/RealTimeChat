from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.rate_limit import (
    DIRECTORY_SEARCH_USER_RULE,
    LOGIN_FAIL_KEY_RULE,
    LOGIN_IP_RULE,
    PROFILE_UPDATE_USER_RULE,
    RECOVERY_CONFIRM_IP_RULE,
    RECOVERY_REQUEST_EMAIL_RULE,
    RECOVERY_REQUEST_IP_RULE,
    RECOVERY_VALIDATE_IP_RULE,
    REFRESH_IP_RULE,
    REGISTER_IP_RULE,
    RateLimiter,
)
from app.modules.accounts.application.schemas import (
    AuthSessionResponse,
    LoginRequest,
    MessageResponse,
    PasswordRecoveryConfirmPayload,
    PasswordRecoveryRequestPayload,
    PasswordRecoveryValidatePayload,
    RecoveryTokenValidResponse,
    RefreshRequest,
    RegisterRequest,
    UpdateDisplayNameRequest,
    UserProfile,
)
from app.modules.accounts.domain.entities import (
    MAX_DIRECTORY_RESULTS,
    DirectoryUserEntry,
    EmailMessage,
    normalize_directory_query,
)
from app.modules.accounts.domain.errors import (
    AccountConflictError,
    AccountValidationError,
    EmailTakenError,
    InvalidCredentialsError,
    InvalidOrExpiredResetTokenError,
    RateLimitedError,
    RefreshInProgressError,
    SessionInvalidError,
    UsernameTakenError,
)
from app.modules.accounts.domain.ports import SessionDisconnector
from app.modules.accounts.domain.validators import (
    validate_display_name,
    validate_email,
    validate_password,
    validate_username,
)
from app.modules.accounts.infrastructure.email_templates import (
    build_password_changed_email,
    build_password_recovery_email,
    build_sign_in_alert_email,
    build_welcome_email,
)
from app.modules.accounts.infrastructure.repository import AccountsRepository
from app.modules.accounts.infrastructure.security import (
    create_access_token,
    decode_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_dummy_password,
    verify_password,
)

REFRESH_ROTATION_GRACE_WINDOW = timedelta(seconds=15)
PASSWORD_RECOVERY_TOKEN_TTL = timedelta(minutes=30)
NEUTRAL_RECOVERY_REQUEST_MESSAGE = (
    "If an account exists for that email address, we have sent a password recovery link. "
    "Please check your inbox."
)
PASSWORD_RESET_SUCCESS_MESSAGE = (
    "Your password has been updated. Please sign in with your new password."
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
        session_disconnector: SessionDisconnector | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._rate_limiter = rate_limiter
        self._session_disconnector = session_disconnector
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

        # Close the read transaction before running Argon2id so connections are not held idle.
        await self._session.rollback()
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

        access_ttl = self._settings.jwt_access_token_ttl_seconds
        access_token = create_access_token(
            user_id=user.id,
            session_id=device_session.id,
            secret_key=self._settings.jwt_secret_key,
            ttl_seconds=access_ttl,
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
            expires_in=access_ttl,
            user=UserProfile.from_entity(user),
        )
        return response, welcome_email

    async def login(
        self,
        payload: LoginRequest,
        *,
        client_ip: str,
    ) -> tuple[AuthSessionResponse, EmailMessage]:
        ip_decision = self._rate_limiter.check(f"login:ip:{client_ip}", LOGIN_IP_RULE)
        if not ip_decision.allowed:
            raise RateLimitedError(ip_decision.retry_after_seconds)

        field_errors: dict[str, list[str]] = {}
        identifier = payload.identifier.strip()
        if not identifier:
            field_errors["identifier"] = ["Please enter your username or email address."]
        if len(payload.password) == 0:
            field_errors["password"] = ["Please enter your password."]
        if field_errors:
            raise AccountValidationError(
                field_errors,
                message="Please enter both your username or email address and your password.",
            )

        identifier_normalized = identifier.lower()
        fail_key = f"login:fail:{client_ip}:{identifier_normalized}"
        fail_decision = self._rate_limiter.peek(fail_key, LOGIN_FAIL_KEY_RULE)
        if not fail_decision.allowed:
            raise RateLimitedError(fail_decision.retry_after_seconds)

        user = await self._repo.get_user_by_identifier_normalized(identifier_normalized)
        # Release the read transaction before Argon2id verification to avoid idle-in-transaction.
        await self._session.rollback()
        if user is None:
            await verify_dummy_password(payload.password)
            self._rate_limiter.record_hit(fail_key, LOGIN_FAIL_KEY_RULE)
            raise InvalidCredentialsError()

        password_valid = await verify_password(payload.password, user.password_hash)
        if not password_valid:
            self._rate_limiter.record_hit(fail_key, LOGIN_FAIL_KEY_RULE)
            raise InvalidCredentialsError()

        # Re-lock user (global order: users -> device_sessions) and confirm password_hash did not
        # change during Argon2id verification (prevents login vs password-reset TOCTOU race).
        locked_user = await self._repo.get_user_by_id_for_update(user.id)
        if locked_user is None or locked_user.password_hash != user.password_hash:
            await self._session.rollback()
            self._rate_limiter.record_hit(fail_key, LOGIN_FAIL_KEY_RULE)
            raise InvalidCredentialsError()

        self._rate_limiter.reset(fail_key)
        now_utc = datetime.now(UTC)
        expires_at = now_utc + timedelta(days=self._settings.session_inactivity_days)
        raw_refresh_token = generate_opaque_token()
        refresh_token_hash = hash_token(raw_refresh_token)

        device_session = await self._repo.create_device_session(
            user_id=locked_user.id,
            refresh_token_hash=refresh_token_hash,
            now_utc=now_utc,
            expires_at=expires_at,
        )
        await self._session.commit()

        access_ttl = self._settings.jwt_access_token_ttl_seconds
        access_token = create_access_token(
            user_id=locked_user.id,
            session_id=device_session.id,
            secret_key=self._settings.jwt_secret_key,
            ttl_seconds=access_ttl,
            now_utc=now_utc,
        )
        sign_in_alert_email = build_sign_in_alert_email(
            to_email=locked_user.email,
            display_name=locked_user.display_name,
            signed_in_at=now_utc,
            frontend_base_url=self._settings.frontend_base_url,
        )
        response = AuthSessionResponse(
            access_token=access_token,
            refresh_token=raw_refresh_token,
            token_type="bearer",
            expires_in=access_ttl,
            user=UserProfile.from_entity(locked_user),
        )
        return response, sign_in_alert_email

    async def logout(
        self,
        *,
        bearer_token: str | None,
        refresh_token: str | None,
    ) -> None:
        now_utc = datetime.now(UTC)
        if bearer_token:
            try:
                claims = decode_access_token(
                    bearer_token,
                    secret_key=self._settings.jwt_secret_key,
                    now_utc=now_utc,
                )
            except ValueError:
                claims = None

            if claims is not None:
                device_session = await self._repo.get_device_session_by_id(claims.session_id)
                if device_session is not None and device_session.user_id == claims.user_id:
                    if device_session.status_at(now_utc) == "active":
                        await self._repo.revoke_device_session(
                            session_id=device_session.id,
                            reason="logout",
                            now_utc=now_utc,
                        )
                        await self._session.commit()
                        if self._session_disconnector is not None:
                            await self._session_disconnector.disconnect_sessions(
                                [device_session.id]
                            )
                    # Do not fall back to the body refresh token when a valid Bearer JWT
                    # already resolved to a session, preventing accidental cross-device revocation.
                    return

        if refresh_token and refresh_token.strip():
            token_hash = hash_token(refresh_token)
            device_session = await self._repo.get_device_session_by_token_hash_for_update(
                token_hash
            )
            if device_session is not None and device_session.status_at(now_utc) == "active":
                await self._repo.revoke_device_session(
                    session_id=device_session.id,
                    reason="logout",
                    now_utc=now_utc,
                )
                await self._session.commit()
                if self._session_disconnector is not None:
                    await self._session_disconnector.disconnect_sessions([device_session.id])

    async def refresh(
        self,
        payload: RefreshRequest,
        *,
        client_ip: str,
    ) -> AuthSessionResponse:
        ip_decision = self._rate_limiter.check(f"refresh:ip:{client_ip}", REFRESH_IP_RULE)
        if not ip_decision.allowed:
            raise RateLimitedError(ip_decision.retry_after_seconds)

        if not payload.refresh_token.strip():
            raise AccountValidationError(
                {"refresh_token": ["Refresh token is required."]},
            )

        token_hash = hash_token(payload.refresh_token)
        device_session = await self._repo.get_device_session_by_token_hash_for_update(token_hash)
        if device_session is None:
            raise SessionInvalidError()

        now_utc = datetime.now(UTC)
        if device_session.status_at(now_utc) != "active":
            raise SessionInvalidError()

        if token_hash == device_session.previous_refresh_token_hash:
            if (
                device_session.last_rotated_at is not None
                and (now_utc - device_session.last_rotated_at) <= REFRESH_ROTATION_GRACE_WINDOW
            ):
                raise RefreshInProgressError()
            await self._repo.revoke_device_session(
                session_id=device_session.id,
                reason="token_reuse",
                now_utc=now_utc,
            )
            await self._session.commit()
            if self._session_disconnector is not None:
                await self._session_disconnector.disconnect_sessions([device_session.id])
            raise SessionInvalidError()

        raw_refresh_token = generate_opaque_token()
        new_refresh_token_hash = hash_token(raw_refresh_token)
        new_expires_at = now_utc + timedelta(days=self._settings.session_inactivity_days)

        rotated = await self._repo.rotate_device_session(
            session_id=device_session.id,
            previous_token_hash=token_hash,
            new_token_hash=new_refresh_token_hash,
            now_utc=now_utc,
            new_expires_at=new_expires_at,
        )
        user = await self._repo.get_user_by_id(device_session.user_id)
        if rotated is None or user is None:
            await self._session.rollback()
            raise SessionInvalidError()

        await self._session.commit()
        if self._session_disconnector is not None:
            await self._session_disconnector.update_session_expiry(
                rotated.id,
                new_expires_at,
            )

        access_ttl = self._settings.jwt_access_token_ttl_seconds
        access_token = create_access_token(
            user_id=user.id,
            session_id=rotated.id,
            secret_key=self._settings.jwt_secret_key,
            ttl_seconds=access_ttl,
            now_utc=now_utc,
        )
        return AuthSessionResponse(
            access_token=access_token,
            refresh_token=raw_refresh_token,
            token_type="bearer",
            expires_in=access_ttl,
            user=UserProfile.from_entity(user),
        )

    async def request_password_recovery(
        self,
        payload: PasswordRecoveryRequestPayload,
        *,
        client_ip: str,
    ) -> tuple[MessageResponse, EmailMessage | None]:
        ip_decision = self._rate_limiter.check(
            f"recovery:request:ip:{client_ip}",
            RECOVERY_REQUEST_IP_RULE,
        )
        if not ip_decision.allowed:
            raise RateLimitedError(ip_decision.retry_after_seconds)

        email, email_errors = validate_email(payload.email)
        if email_errors:
            raise AccountValidationError({"email": email_errors})

        email_normalized = email.lower()
        email_decision = self._rate_limiter.check(
            f"recovery:request:email:{email_normalized}",
            RECOVERY_REQUEST_EMAIL_RULE,
        )
        if not email_decision.allowed:
            raise RateLimitedError(email_decision.retry_after_seconds)

        user = await self._repo.get_user_by_email_normalized_for_update(email_normalized)
        response = MessageResponse(message=NEUTRAL_RECOVERY_REQUEST_MESSAGE)
        if user is None:
            return response, None

        now_utc = datetime.now(UTC)
        expires_at = now_utc + PASSWORD_RECOVERY_TOKEN_TTL
        raw_token = generate_opaque_token()
        token_hash = hash_token(raw_token)

        await self._repo.issue_password_reset_token(
            user_id=user.id,
            token_hash=token_hash,
            issued_at=now_utc,
            expires_at=expires_at,
        )
        await self._session.commit()

        recovery_email = build_password_recovery_email(
            to_email=user.email,
            display_name=user.display_name,
            raw_token=raw_token,
            frontend_base_url=self._settings.frontend_base_url,
        )
        return response, recovery_email

    async def validate_password_recovery(
        self,
        payload: PasswordRecoveryValidatePayload,
        *,
        client_ip: str,
    ) -> RecoveryTokenValidResponse:
        ip_decision = self._rate_limiter.check(
            f"recovery:validate:ip:{client_ip}",
            RECOVERY_VALIDATE_IP_RULE,
        )
        if not ip_decision.allowed:
            raise RateLimitedError(ip_decision.retry_after_seconds)

        if not payload.token.strip():
            raise AccountValidationError({"token": ["Recovery token is required."]})

        token_hash = hash_token(payload.token)
        token_record = await self._repo.get_password_reset_token_by_hash(token_hash)
        if token_record is None or token_record.status_at(datetime.now(UTC)) != "active":
            raise InvalidOrExpiredResetTokenError()

        return RecoveryTokenValidResponse(valid=True)

    async def confirm_password_recovery(
        self,
        payload: PasswordRecoveryConfirmPayload,
        *,
        client_ip: str,
    ) -> tuple[MessageResponse, EmailMessage]:
        ip_decision = self._rate_limiter.check(
            f"recovery:confirm:ip:{client_ip}",
            RECOVERY_CONFIRM_IP_RULE,
        )
        if not ip_decision.allowed:
            raise RateLimitedError(ip_decision.retry_after_seconds)

        field_errors: dict[str, list[str]] = {}
        if not payload.token.strip():
            field_errors["token"] = ["Recovery token is required."]

        password_errors = validate_password(payload.new_password)
        if password_errors:
            field_errors["new_password"] = password_errors

        if payload.confirm_password != payload.new_password:
            field_errors["confirm_password"] = ["Passwords do not match."]

        if field_errors:
            raise AccountValidationError(field_errors)

        # Compute Argon2id outside the write lock so DB contention stays minimal.
        new_password_hash = await hash_password(payload.new_password)
        token_hash = hash_token(payload.token)

        # Read user_id without locking, then lock users FIRST to enforce global lock ordering
        # (users -> password_reset_tokens -> device_sessions) and prevent AB-BA deadlocks with
        # request_password_recovery.
        token_record = await self._repo.get_password_reset_token_by_hash(token_hash)
        if token_record is None:
            await self._session.rollback()
            raise InvalidOrExpiredResetTokenError()

        locked_user = await self._repo.get_user_by_id_for_update(token_record.user_id)
        if locked_user is None:
            await self._session.rollback()
            raise InvalidOrExpiredResetTokenError()

        now_utc = datetime.now(UTC)
        user_id = await self._repo.consume_password_reset_token_atomic(
            token_hash=token_hash,
            now_utc=now_utc,
        )
        if user_id is None:
            await self._session.rollback()
            raise InvalidOrExpiredResetTokenError()

        user = await self._repo.update_password_hash(
            user_id=user_id,
            password_hash=new_password_hash,
            now_utc=now_utc,
        )
        if user is None:
            await self._session.rollback()
            raise InvalidOrExpiredResetTokenError()

        await self._repo.revoke_all_user_sessions(
            user_id=user_id,
            reason="password_reset",
            now_utc=now_utc,
        )
        await self._session.commit()
        if self._session_disconnector is not None:
            await self._session_disconnector.disconnect_user(user_id)

        changed_email = build_password_changed_email(
            to_email=user.email,
            display_name=user.display_name,
            changed_at=now_utc,
            frontend_base_url=self._settings.frontend_base_url,
        )
        return MessageResponse(message=PASSWORD_RESET_SUCCESS_MESSAGE), changed_email

    async def update_display_name(
        self,
        *,
        user_id: UUID,
        payload: UpdateDisplayNameRequest,
    ) -> UserProfile:
        decision = self._rate_limiter.check(
            f"profile_update:user:{user_id}",
            PROFILE_UPDATE_USER_RULE,
        )
        if not decision.allowed:
            raise RateLimitedError(decision.retry_after_seconds)

        trimmed, errors = validate_display_name(payload.display_name)
        if errors:
            raise AccountValidationError({"display_name": errors})

        updated = await self._repo.update_display_name(
            user_id=user_id,
            display_name=trimmed,
            now_utc=datetime.now(UTC),
        )
        if updated is None:
            await self._session.rollback()
            raise SessionInvalidError()

        await self._session.commit()
        return UserProfile.from_entity(updated)

    async def search_directory(
        self,
        *,
        current_user_id: UUID,
        raw_query: str,
    ) -> list[DirectoryUserEntry]:
        decision = self._rate_limiter.check(
            f"dir_search:user:{current_user_id}",
            DIRECTORY_SEARCH_USER_RULE,
        )
        if not decision.allowed:
            raise RateLimitedError(decision.retry_after_seconds)

        normalized = normalize_directory_query(raw_query)
        if normalized is None:
            return []

        return await self._repo.search_directory_users(
            query=normalized,
            exclude_user_id=current_user_id,
            limit=MAX_DIRECTORY_RESULTS,
        )
