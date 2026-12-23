"""create accounts and sessions schema

Revision ID: 0001_accounts_and_sessions
Revises:
Create Date: 2026-12-23 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_accounts_and_sessions"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("display_name", sa.String(length=50), nullable=False),
        sa.Column("username", sa.String(length=30), nullable=False),
        sa.Column("username_normalized", sa.String(length=30), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("email_normalized", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "char_length(display_name) BETWEEN 1 AND 50",
            name="ck_users_display_name_len",
        ),
        sa.CheckConstraint(
            "username ~ '^[A-Za-z0-9_-]{3,30}$'",
            name="ck_users_username_format",
        ),
        sa.CheckConstraint(
            "username_normalized = lower(username)",
            name="ck_users_username_normalized_lower",
        ),
        sa.CheckConstraint(
            "email_normalized = lower(email)",
            name="ck_users_email_normalized_lower",
        ),
        sa.CheckConstraint(
            "char_length(email) BETWEEN 3 AND 254",
            name="ck_users_email_len",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email_normalized", name="uq_users_email_normalized"),
        sa.UniqueConstraint("username_normalized", name="uq_users_username_normalized"),
    )

    op.create_table(
        "device_sessions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("refresh_token_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("previous_refresh_token_hash", sa.CHAR(length=64), nullable=True),
        sa.Column("last_rotated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_activity_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revocation_reason", sa.String(length=32), nullable=True),
        sa.CheckConstraint(
            "revocation_reason IS NULL OR "
            "revocation_reason IN ('logout', 'password_reset', 'token_reuse')",
            name="ck_device_sessions_revocation_reason",
        ),
        sa.CheckConstraint(
            "(revoked_at IS NULL) = (revocation_reason IS NULL)",
            name="ck_device_sessions_revoked_consistency",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("refresh_token_hash", name="uq_device_sessions_refresh_token_hash"),
    )
    op.create_index(
        "idx_device_sessions_previous_refresh_token_hash",
        "device_sessions",
        ["previous_refresh_token_hash"],
        unique=False,
        postgresql_where=sa.text("previous_refresh_token_hash IS NOT NULL"),
    )
    op.create_index(
        "idx_device_sessions_user_active",
        "device_sessions",
        ["user_id"],
        unique=False,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )

    op.create_table(
        "password_reset_tokens",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.CHAR(length=64), nullable=False),
        sa.Column(
            "issued_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "expires_at > issued_at",
            name="ck_password_reset_tokens_expiry_after_issue",
        ),
        sa.CheckConstraint(
            "NOT (used_at IS NOT NULL AND superseded_at IS NOT NULL)",
            name="ck_password_reset_tokens_not_both_used_and_superseded",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_password_reset_tokens_token_hash"),
    )
    op.create_index(
        "uq_password_reset_tokens_active_user",
        "password_reset_tokens",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("used_at IS NULL AND superseded_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_password_reset_tokens_active_user",
        table_name="password_reset_tokens",
        postgresql_where=sa.text("used_at IS NULL AND superseded_at IS NULL"),
    )
    op.drop_table("password_reset_tokens")
    op.drop_index(
        "idx_device_sessions_user_active",
        table_name="device_sessions",
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.drop_index(
        "idx_device_sessions_previous_refresh_token_hash",
        table_name="device_sessions",
        postgresql_where=sa.text("previous_refresh_token_hash IS NOT NULL"),
    )
    op.drop_table("device_sessions")
    op.drop_table("users")
