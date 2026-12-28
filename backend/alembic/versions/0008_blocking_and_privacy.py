"""add blocking and privacy schema

Revision ID: 0008_blocking_and_privacy
Revises: 0007_dm_hide_and_clear
Create Date: 2026-12-27 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0008_blocking_and_privacy"
down_revision: str | None = "0007_dm_hide_and_clear"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_blocks",
        sa.Column(
            "blocker_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "blocked_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("blocker_user_id", "blocked_user_id", name="pk_user_blocks"),
        sa.CheckConstraint(
            "blocker_user_id <> blocked_user_id",
            name="ck_user_blocks_no_self_block",
        ),
    )
    op.create_index(
        "idx_user_blocks_blocker_created",
        "user_blocks",
        ["blocker_user_id", sa.text("created_at DESC"), sa.text("blocked_user_id ASC")],
    )
    op.create_index(
        "idx_user_blocks_blocked_user_id",
        "user_blocks",
        ["blocked_user_id", "blocker_user_id"],
    )

    op.add_column(
        "messages",
        sa.Column(
            "visible_only_to_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.create_index(
        "idx_messages_visible_only_to_user_id",
        "messages",
        ["visible_only_to_user_id"],
        postgresql_where=sa.text("visible_only_to_user_id IS NOT NULL"),
    )
    op.execute(
        """
        ALTER TABLE messages
        ADD CONSTRAINT ck_messages_visible_only_to_sender
        CHECK (visible_only_to_user_id IS NULL OR visible_only_to_user_id = sender_id) NOT VALID
        """
    )

    op.add_column(
        "conversation_members",
        sa.Column("last_isolated_message_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        ADD CONSTRAINT ck_conversation_members_isolated_after_join
        CHECK (last_isolated_message_at IS NULL OR last_isolated_message_at >= joined_at) NOT VALID
        """
    )
    with op.get_context().autocommit_block():
        op.execute(
            """
            ALTER TABLE messages
            VALIDATE CONSTRAINT ck_messages_visible_only_to_sender
            """
        )
        op.execute(
            """
            ALTER TABLE conversation_members
            VALIDATE CONSTRAINT ck_conversation_members_isolated_after_join
            """
        )


def downgrade() -> None:
    op.drop_constraint(
        "ck_conversation_members_isolated_after_join",
        "conversation_members",
        type_="check",
    )
    op.drop_column("conversation_members", "last_isolated_message_at")

    op.execute("DELETE FROM messages WHERE visible_only_to_user_id IS NOT NULL")
    op.drop_constraint(
        "ck_messages_visible_only_to_sender",
        "messages",
        type_="check",
    )
    op.drop_index(
        "idx_messages_visible_only_to_user_id",
        table_name="messages",
        if_exists=True,
    )
    op.drop_column("messages", "visible_only_to_user_id")

    op.drop_index("idx_user_blocks_blocked_user_id", table_name="user_blocks")
    op.drop_index("idx_user_blocks_blocker_created", table_name="user_blocks")
    op.drop_table("user_blocks")
