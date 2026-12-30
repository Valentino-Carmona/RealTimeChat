from __future__ import annotations

from datetime import datetime
from typing import cast
from uuid import UUID

from sqlalchemy import ColumnElement, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounts.domain.entities import (
    MAX_DIRECTORY_RESULTS,
    DeviceSession,
    DirectoryUserEntry,
    NormalizedDirectoryQuery,
    PasswordResetToken,
    RevocationReason,
    UserAccount,
)
from app.modules.accounts.infrastructure.models import (
    DeviceSessionModel,
    PasswordResetTokenModel,
    UserModel,
)


def _to_user_entity(model: UserModel) -> UserAccount:
    return UserAccount(
        id=model.id,
        display_name=model.display_name,
        username=model.username,
        username_normalized=model.username_normalized,
        email=model.email,
        email_normalized=model.email_normalized,
        password_hash=model.password_hash,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _to_session_entity(model: DeviceSessionModel) -> DeviceSession:
    return DeviceSession(
        id=model.id,
        user_id=model.user_id,
        refresh_token_hash=model.refresh_token_hash,
        previous_refresh_token_hash=model.previous_refresh_token_hash,
        last_rotated_at=model.last_rotated_at,
        created_at=model.created_at,
        last_activity_at=model.last_activity_at,
        expires_at=model.expires_at,
        revoked_at=model.revoked_at,
        revocation_reason=cast(RevocationReason | None, model.revocation_reason),
    )


def _to_reset_token_entity(model: PasswordResetTokenModel) -> PasswordResetToken:
    return PasswordResetToken(
        id=model.id,
        user_id=model.user_id,
        token_hash=model.token_hash,
        issued_at=model.issued_at,
        expires_at=model.expires_at,
        used_at=model.used_at,
        superseded_at=model.superseded_at,
    )


class AccountsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # --- Users ---

    async def get_user_by_id(self, user_id: UUID) -> UserAccount | None:
        stmt = select(UserModel).where(UserModel.id == user_id)
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_user_entity(model) if model is not None else None

    async def get_users_by_ids(
        self, user_ids: list[UUID] | set[UUID]
    ) -> dict[UUID, DirectoryUserEntry]:
        if not user_ids:
            return {}
        stmt = select(
            UserModel.id,
            UserModel.display_name,
            UserModel.username,
        ).where(UserModel.id.in_(user_ids))
        rows = (await self._session.execute(stmt)).all()
        return {
            row.id: DirectoryUserEntry(
                id=row.id,
                display_name=row.display_name,
                username=row.username,
            )
            for row in rows
        }

    async def search_directory_users(
        self,
        *,
        query: NormalizedDirectoryQuery,
        exclude_user_id: UUID,
        limit: int = MAX_DIRECTORY_RESULTS,
    ) -> list[DirectoryUserEntry]:
        username_match = UserModel.username_normalized.like(query.like_pattern, escape="\\")
        if query.username_only:
            match_clause: ColumnElement[bool] = username_match
        else:
            display_name_match = func.lower(UserModel.display_name).like(
                query.like_pattern, escape="\\"
            )
            match_clause = or_(username_match, display_name_match)

        stmt = (
            select(
                UserModel.id,
                UserModel.display_name,
                UserModel.username,
            )
            .where(UserModel.id != exclude_user_id, match_clause)
            .order_by(
                func.lower(UserModel.display_name).asc(),
                UserModel.username_normalized.asc(),
                UserModel.id.asc(),
            )
            .limit(limit)
        )
        rows = (await self._session.execute(stmt)).all()
        return [
            DirectoryUserEntry(
                id=row.id,
                display_name=row.display_name,
                username=row.username,
            )
            for row in rows
        ]

    async def get_user_by_id_for_update(self, user_id: UUID) -> UserAccount | None:
        stmt = select(UserModel).where(UserModel.id == user_id).with_for_update()
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_user_entity(model) if model is not None else None

    async def get_user_by_username_normalized(self, username_normalized: str) -> UserAccount | None:
        stmt = select(UserModel).where(UserModel.username_normalized == username_normalized)
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_user_entity(model) if model is not None else None

    async def get_user_by_email_normalized(self, email_normalized: str) -> UserAccount | None:
        stmt = select(UserModel).where(UserModel.email_normalized == email_normalized)
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_user_entity(model) if model is not None else None

    async def get_user_by_email_normalized_for_update(
        self, email_normalized: str
    ) -> UserAccount | None:
        stmt = (
            select(UserModel)
            .where(UserModel.email_normalized == email_normalized)
            .with_for_update()
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_user_entity(model) if model is not None else None

    async def get_user_by_identifier_normalized(
        self, identifier_normalized: str
    ) -> UserAccount | None:
        stmt = select(UserModel).where(
            or_(
                UserModel.username_normalized == identifier_normalized,
                UserModel.email_normalized == identifier_normalized,
            )
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_user_entity(model) if model is not None else None

    async def create_user(
        self,
        *,
        display_name: str,
        username: str,
        email: str,
        password_hash: str,
        now_utc: datetime,
    ) -> UserAccount:
        model = UserModel(
            display_name=display_name,
            username=username,
            username_normalized=username.lower(),
            email=email,
            email_normalized=email.lower(),
            password_hash=password_hash,
            created_at=now_utc,
            updated_at=now_utc,
        )
        self._session.add(model)
        await self._session.flush()
        return _to_user_entity(model)

    async def update_display_name(
        self,
        *,
        user_id: UUID,
        display_name: str,
        now_utc: datetime,
    ) -> UserAccount | None:
        stmt = (
            update(UserModel)
            .where(UserModel.id == user_id)
            .values(display_name=display_name, updated_at=now_utc)
            .returning(UserModel)
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_user_entity(model) if model is not None else None

    async def update_password_hash(
        self,
        *,
        user_id: UUID,
        password_hash: str,
        now_utc: datetime,
    ) -> UserAccount | None:
        stmt = (
            update(UserModel)
            .where(UserModel.id == user_id)
            .values(password_hash=password_hash, updated_at=now_utc)
            .returning(UserModel)
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_user_entity(model) if model is not None else None

    async def update_last_seen(
        self,
        *,
        user_id: UUID,
        now_utc: datetime,
    ) -> datetime | None:
        effective_ts = func.greatest(
            now_utc,
            UserModel.created_at,
            func.coalesce(UserModel.last_seen_at, UserModel.created_at),
        )
        stmt = (
            update(UserModel)
            .where(UserModel.id == user_id)
            .values(last_seen_at=effective_ts)
            .returning(UserModel.last_seen_at)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_last_seen_map(
        self,
        user_ids: list[UUID] | set[UUID],
    ) -> dict[UUID, datetime | None]:
        if not user_ids:
            return {}
        stmt = select(UserModel.id, UserModel.last_seen_at).where(UserModel.id.in_(user_ids))
        rows = (await self._session.execute(stmt)).all()
        return {row.id: row.last_seen_at for row in rows}

    # --- Device Sessions ---

    async def create_device_session(
        self,
        *,
        user_id: UUID,
        refresh_token_hash: str,
        now_utc: datetime,
        expires_at: datetime,
    ) -> DeviceSession:
        model = DeviceSessionModel(
            user_id=user_id,
            refresh_token_hash=refresh_token_hash,
            previous_refresh_token_hash=None,
            last_rotated_at=None,
            created_at=now_utc,
            last_activity_at=now_utc,
            expires_at=expires_at,
            revoked_at=None,
            revocation_reason=None,
        )
        self._session.add(model)
        await self._session.flush()
        return _to_session_entity(model)

    async def get_device_session_by_id(self, session_id: UUID) -> DeviceSession | None:
        stmt = select(DeviceSessionModel).where(DeviceSessionModel.id == session_id)
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_session_entity(model) if model is not None else None

    async def get_device_session_by_token_hash_for_update(
        self, token_hash: str
    ) -> DeviceSession | None:
        stmt = (
            select(DeviceSessionModel)
            .where(
                or_(
                    DeviceSessionModel.refresh_token_hash == token_hash,
                    DeviceSessionModel.previous_refresh_token_hash == token_hash,
                )
            )
            .with_for_update()
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_session_entity(model) if model is not None else None

    async def rotate_device_session(
        self,
        *,
        session_id: UUID,
        previous_token_hash: str,
        new_token_hash: str,
        now_utc: datetime,
        new_expires_at: datetime,
    ) -> DeviceSession | None:
        stmt = (
            update(DeviceSessionModel)
            .where(DeviceSessionModel.id == session_id)
            .values(
                refresh_token_hash=new_token_hash,
                previous_refresh_token_hash=previous_token_hash,
                last_rotated_at=now_utc,
                last_activity_at=now_utc,
                expires_at=new_expires_at,
            )
            .returning(DeviceSessionModel)
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_session_entity(model) if model is not None else None

    async def revoke_device_session(
        self,
        *,
        session_id: UUID,
        reason: RevocationReason,
        now_utc: datetime,
    ) -> bool:
        stmt = (
            update(DeviceSessionModel)
            .where(
                DeviceSessionModel.id == session_id,
                DeviceSessionModel.revoked_at.is_(None),
            )
            .values(revoked_at=now_utc, revocation_reason=reason)
            .returning(DeviceSessionModel.id)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none() is not None

    async def revoke_device_session_by_refresh_hash(
        self,
        *,
        token_hash: str,
        reason: RevocationReason,
        now_utc: datetime,
    ) -> bool:
        stmt = (
            update(DeviceSessionModel)
            .where(
                or_(
                    DeviceSessionModel.refresh_token_hash == token_hash,
                    DeviceSessionModel.previous_refresh_token_hash == token_hash,
                ),
                DeviceSessionModel.revoked_at.is_(None),
            )
            .values(revoked_at=now_utc, revocation_reason=reason)
            .returning(DeviceSessionModel.id)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none() is not None

    async def revoke_all_user_sessions(
        self,
        *,
        user_id: UUID,
        reason: RevocationReason,
        now_utc: datetime,
    ) -> int:
        stmt = (
            update(DeviceSessionModel)
            .where(
                DeviceSessionModel.user_id == user_id,
                DeviceSessionModel.revoked_at.is_(None),
            )
            .values(revoked_at=now_utc, revocation_reason=reason)
            .returning(DeviceSessionModel.id)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return len(rows)

    # --- Password Reset Tokens ---

    async def issue_password_reset_token(
        self,
        *,
        user_id: UUID,
        token_hash: str,
        issued_at: datetime,
        expires_at: datetime,
    ) -> PasswordResetToken:
        supersede_stmt = (
            update(PasswordResetTokenModel)
            .where(
                PasswordResetTokenModel.user_id == user_id,
                PasswordResetTokenModel.used_at.is_(None),
                PasswordResetTokenModel.superseded_at.is_(None),
            )
            .values(superseded_at=issued_at)
        )
        await self._session.execute(supersede_stmt)

        model = PasswordResetTokenModel(
            user_id=user_id,
            token_hash=token_hash,
            issued_at=issued_at,
            expires_at=expires_at,
            used_at=None,
            superseded_at=None,
        )
        self._session.add(model)
        await self._session.flush()
        return _to_reset_token_entity(model)

    async def get_password_reset_token_by_hash(self, token_hash: str) -> PasswordResetToken | None:
        stmt = select(PasswordResetTokenModel).where(
            PasswordResetTokenModel.token_hash == token_hash
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_reset_token_entity(model) if model is not None else None

    async def consume_password_reset_token_atomic(
        self,
        *,
        token_hash: str,
        now_utc: datetime,
    ) -> UUID | None:
        stmt = (
            update(PasswordResetTokenModel)
            .where(
                PasswordResetTokenModel.token_hash == token_hash,
                PasswordResetTokenModel.used_at.is_(None),
                PasswordResetTokenModel.superseded_at.is_(None),
                PasswordResetTokenModel.expires_at > now_utc,
            )
            .values(used_at=now_utc)
            .returning(PasswordResetTokenModel.user_id)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()
