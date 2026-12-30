"""add users.last_seen_at, messages.receipt_status, and message_receipts table

Revision ID: 0015_presence_and_receipts
Revises: 0014_member_interval_checks
Create Date: 2026-12-30 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0015_presence_and_receipts"
down_revision: str | None = "0014_member_interval_checks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        """
        ALTER TABLE users
        ADD CONSTRAINT ck_users_last_seen_after_created
        CHECK (last_seen_at IS NULL OR last_seen_at >= created_at)
        NOT VALID
        """
    )

    op.add_column(
        "messages",
        sa.Column(
            "receipt_status",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'sent'"),
        ),
    )
    op.execute(
        """
        ALTER TABLE messages
        ADD CONSTRAINT ck_messages_receipt_status_valid
        CHECK (receipt_status IN ('sent', 'delivered', 'read'))
        NOT VALID
        """
    )

    op.create_table(
        "message_receipts",
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recipient_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "delivered_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "read_at IS NULL OR read_at >= delivered_at",
            name="ck_message_receipts_read_after_delivered",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["messages.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["recipient_user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("message_id", "recipient_user_id"),
    )
    op.create_index(
        "idx_message_receipts_recipient_msg",
        "message_receipts",
        ["recipient_user_id", "message_id"],
    )

    with op.get_context().autocommit_block():
        op.execute(
            "ALTER TABLE users VALIDATE CONSTRAINT ck_users_last_seen_after_created"
        )
        op.execute(
            "ALTER TABLE messages VALIDATE CONSTRAINT ck_messages_receipt_status_valid"
        )
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_messages_conv_pending_receipts
            ON messages (conversation_id, seq)
            WHERE kind = 'user_message'
              AND deleted_at IS NULL
              AND visible_only_to_user_id IS NULL
              AND receipt_status <> 'read'
            """
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_messages_conv_pending_receipts")
    op.drop_index("idx_message_receipts_recipient_msg", table_name="message_receipts")
    op.drop_table("message_receipts")
    op.drop_constraint("ck_messages_receipt_status_valid", "messages", type_="check")
    op.drop_column("messages", "receipt_status")
    op.drop_constraint("ck_users_last_seen_after_created", "users", type_="check")
    op.drop_column("users", "last_seen_at")
