from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class UserModel(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("username_normalized", name="uq_users_username_normalized"),
        UniqueConstraint("email_normalized", name="uq_users_email_normalized"),
        CheckConstraint(
            "char_length(display_name) BETWEEN 1 AND 50",
            name="ck_users_display_name_len",
        ),
        CheckConstraint(
            "username ~ '^[A-Za-z0-9_-]{3,30}$'",
            name="ck_users_username_format",
        ),
        CheckConstraint(
            "username_normalized = lower(username)",
            name="ck_users_username_normalized_lower",
        ),
        CheckConstraint(
            "email_normalized = lower(email)",
            name="ck_users_email_normalized_lower",
        ),
        CheckConstraint(
            "char_length(email) BETWEEN 3 AND 254",
            name="ck_users_email_len",
        ),
        CheckConstraint(
            "updated_at >= created_at",
            name="ck_users_updated_after_created",
        ),
        CheckConstraint(
            "last_seen_at IS NULL OR last_seen_at >= created_at",
            name="ck_users_last_seen_after_created",
        ),
        Index(
            "idx_users_username_norm_trgm",
            text("username_normalized gin_trgm_ops"),
            postgresql_using="gin",
        ),
        Index(
            "idx_users_display_name_lower_trgm",
            text("lower(display_name) gin_trgm_ops"),
            postgresql_using="gin",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    display_name: Mapped[str] = mapped_column(String(50), nullable=False)
    username: Mapped[str] = mapped_column(String(30), nullable=False)
    username_normalized: Mapped[str] = mapped_column(String(30), nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    email_normalized: Mapped[str] = mapped_column(String(254), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
        onupdate=func.now(),
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class DeviceSessionModel(Base):
    __tablename__ = "device_sessions"
    __table_args__ = (
        UniqueConstraint("refresh_token_hash", name="uq_device_sessions_refresh_token_hash"),
        Index(
            "idx_device_sessions_previous_refresh_token_hash",
            "previous_refresh_token_hash",
            postgresql_where=text("previous_refresh_token_hash IS NOT NULL"),
        ),
        Index(
            "idx_device_sessions_user_active",
            "user_id",
            postgresql_where=text("revoked_at IS NULL"),
        ),
        Index("idx_device_sessions_user_id", "user_id"),
        Index("idx_device_sessions_expires_at", "expires_at"),
        CheckConstraint(
            "revocation_reason IS NULL OR "
            "revocation_reason IN ('logout', 'password_reset', 'token_reuse')",
            name="ck_device_sessions_revocation_reason",
        ),
        CheckConstraint(
            "(revoked_at IS NULL) = (revocation_reason IS NULL)",
            name="ck_device_sessions_revoked_consistency",
        ),
        CheckConstraint(
            "expires_at > created_at",
            name="ck_device_sessions_expiry_after_create",
        ),
        CheckConstraint(
            "last_activity_at >= created_at",
            name="ck_device_sessions_last_activity_after_create",
        ),
        CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= created_at",
            name="ck_device_sessions_revoked_after_create",
        ),
        CheckConstraint(
            "last_rotated_at IS NULL OR last_rotated_at >= created_at",
            name="ck_device_sessions_rotated_after_create",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    refresh_token_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    previous_refresh_token_hash: Mapped[str | None] = mapped_column(CHAR(64), nullable=True)
    last_rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revocation_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)


class PasswordResetTokenModel(Base):
    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_password_reset_tokens_token_hash"),
        Index(
            "uq_password_reset_tokens_active_user",
            "user_id",
            unique=True,
            postgresql_where=text("used_at IS NULL AND superseded_at IS NULL"),
        ),
        Index("idx_password_reset_tokens_user_id", "user_id"),
        Index("idx_password_reset_tokens_expires_at", "expires_at"),
        CheckConstraint(
            "expires_at > issued_at",
            name="ck_password_reset_tokens_expiry_after_issue",
        ),
        CheckConstraint(
            "NOT (used_at IS NOT NULL AND superseded_at IS NOT NULL)",
            name="ck_password_reset_tokens_not_both_used_and_superseded",
        ),
        CheckConstraint(
            "used_at IS NULL OR used_at >= issued_at",
            name="ck_password_reset_tokens_used_after_issue",
        ),
        CheckConstraint(
            "superseded_at IS NULL OR superseded_at >= issued_at",
            name="ck_password_reset_tokens_superseded_after_issue",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
