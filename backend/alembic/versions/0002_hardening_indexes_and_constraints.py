"""add non-partial FK/expiry indexes, users updated_at trigger, and temporal checks

Revision ID: 0002_hardening_idx_and_checks
Revises: 0001_accounts_and_sessions
Create Date: 2026-12-25 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0002_hardening_idx_and_checks"
down_revision: str | None = "0001_accounts_and_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # DATA-004: non-partial B-tree indexes covering ON DELETE CASCADE and expiry retention.
    op.create_index("idx_device_sessions_user_id", "device_sessions", ["user_id"], unique=False)
    op.create_index(
        "idx_device_sessions_expires_at", "device_sessions", ["expires_at"], unique=False
    )
    op.create_index(
        "idx_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"], unique=False
    )
    op.create_index(
        "idx_password_reset_tokens_expires_at",
        "password_reset_tokens",
        ["expires_at"],
        unique=False,
    )

    # DATA-005: automatic users.updated_at trigger.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION set_users_updated_at()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at := GREATEST(clock_timestamp(), NEW.created_at, OLD.updated_at);
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_users_set_updated_at
        BEFORE UPDATE ON users
        FOR EACH ROW
        EXECUTE FUNCTION set_users_updated_at();
        """
    )

    # DATA-005: temporal consistency CHECK constraints.
    op.create_check_constraint(
        "ck_users_updated_after_created",
        "users",
        "updated_at >= created_at",
    )
    op.create_check_constraint(
        "ck_device_sessions_expiry_after_create",
        "device_sessions",
        "expires_at > created_at",
    )
    op.create_check_constraint(
        "ck_device_sessions_last_activity_after_create",
        "device_sessions",
        "last_activity_at >= created_at",
    )
    op.create_check_constraint(
        "ck_device_sessions_revoked_after_create",
        "device_sessions",
        "revoked_at IS NULL OR revoked_at >= created_at",
    )
    op.create_check_constraint(
        "ck_device_sessions_rotated_after_create",
        "device_sessions",
        "last_rotated_at IS NULL OR last_rotated_at >= created_at",
    )
    op.create_check_constraint(
        "ck_password_reset_tokens_used_after_issue",
        "password_reset_tokens",
        "used_at IS NULL OR used_at >= issued_at",
    )
    op.create_check_constraint(
        "ck_password_reset_tokens_superseded_after_issue",
        "password_reset_tokens",
        "superseded_at IS NULL OR superseded_at >= issued_at",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_password_reset_tokens_superseded_after_issue",
        "password_reset_tokens",
        type_="check",
    )
    op.drop_constraint(
        "ck_password_reset_tokens_used_after_issue",
        "password_reset_tokens",
        type_="check",
    )
    op.drop_constraint(
        "ck_device_sessions_rotated_after_create",
        "device_sessions",
        type_="check",
    )
    op.drop_constraint(
        "ck_device_sessions_revoked_after_create",
        "device_sessions",
        type_="check",
    )
    op.drop_constraint(
        "ck_device_sessions_last_activity_after_create",
        "device_sessions",
        type_="check",
    )
    op.drop_constraint(
        "ck_device_sessions_expiry_after_create",
        "device_sessions",
        type_="check",
    )
    op.drop_constraint(
        "ck_users_updated_after_created",
        "users",
        type_="check",
    )

    op.execute("DROP TRIGGER IF EXISTS trg_users_set_updated_at ON users;")
    op.execute("DROP FUNCTION IF EXISTS set_users_updated_at();")

    op.drop_index("idx_password_reset_tokens_expires_at", table_name="password_reset_tokens")
    op.drop_index("idx_password_reset_tokens_user_id", table_name="password_reset_tokens")
    op.drop_index("idx_device_sessions_expires_at", table_name="device_sessions")
    op.drop_index("idx_device_sessions_user_id", table_name="device_sessions")
