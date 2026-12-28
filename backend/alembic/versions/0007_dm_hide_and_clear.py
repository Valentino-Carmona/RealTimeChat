"""add per-user dm hide and clear columns and constraints

Revision ID: 0007_dm_hide_and_clear
Revises: 0006_read_state_temporal_check
Create Date: 2026-12-27 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_dm_hide_and_clear"
down_revision: str | None = "0006_read_state_temporal_check"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "conversation_members",
        sa.Column("is_hidden", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "conversation_members",
        sa.Column("cleared_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "conversation_members",
        sa.Column("cleared_before_seq", sa.BigInteger(), nullable=True),
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        ADD CONSTRAINT ck_conversation_members_cleared_before_seq_nonneg
        CHECK (cleared_before_seq IS NULL OR cleared_before_seq >= 0) NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        VALIDATE CONSTRAINT ck_conversation_members_cleared_before_seq_nonneg
        """
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        ADD CONSTRAINT ck_conversation_members_cleared_pair
        CHECK (
            (cleared_at IS NULL AND cleared_before_seq IS NULL)
            OR (cleared_at IS NOT NULL AND cleared_before_seq IS NOT NULL)
        ) NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        VALIDATE CONSTRAINT ck_conversation_members_cleared_pair
        """
    )
    with op.get_context().autocommit_block():
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_conversation_members_user_visible
            ON conversation_members (user_id, conversation_id)
            WHERE is_hidden = FALSE
            """
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_conversation_members_user_visible")
    op.drop_constraint(
        "ck_conversation_members_cleared_pair",
        "conversation_members",
        type_="check",
    )
    op.drop_constraint(
        "ck_conversation_members_cleared_before_seq_nonneg",
        "conversation_members",
        type_="check",
    )
    op.drop_column("conversation_members", "cleared_before_seq")
    op.drop_column("conversation_members", "cleared_at")
    op.drop_column("conversation_members", "is_hidden")
