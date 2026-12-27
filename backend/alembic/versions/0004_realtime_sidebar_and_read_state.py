"""add conversation read cursor and sidebar activity indexes

Revision ID: 0004_realtime_sidebar_read
Revises: 0003_direct_messages_messages
Create Date: 2026-12-26 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_realtime_sidebar_read"
down_revision: str | None = "0003_direct_messages_messages"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "conversation_members",
        sa.Column("last_read_seq", sa.BigInteger(), nullable=True),
    )
    op.add_column(
        "conversation_members",
        sa.Column("last_read_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        ADD CONSTRAINT ck_conversation_members_last_read_seq_nonneg
        CHECK (last_read_seq IS NULL OR last_read_seq >= 0) NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        VALIDATE CONSTRAINT ck_conversation_members_last_read_seq_nonneg
        """
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        ADD CONSTRAINT ck_conversation_members_last_read_at_requires_seq
        CHECK (last_read_at IS NULL OR last_read_seq IS NOT NULL) NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        VALIDATE CONSTRAINT ck_conversation_members_last_read_at_requires_seq
        """
    )
    with op.get_context().autocommit_block():
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_conversations_effective_activity
            ON conversations (COALESCE(last_message_at, created_at) DESC, id ASC)
            """
        )
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_messages_conversation_seq_sender
            ON messages (conversation_id, seq DESC, sender_id)
            """
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_messages_conversation_seq_sender")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_conversations_effective_activity")
    op.drop_constraint(
        "ck_conversation_members_last_read_at_requires_seq",
        "conversation_members",
        type_="check",
    )
    op.drop_constraint(
        "ck_conversation_members_last_read_seq_nonneg",
        "conversation_members",
        type_="check",
    )
    op.drop_column("conversation_members", "last_read_at")
    op.drop_column("conversation_members", "last_read_seq")
