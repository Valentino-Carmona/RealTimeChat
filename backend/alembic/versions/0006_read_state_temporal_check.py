"""add temporal check constraint on conversation_members.last_read_at

Revision ID: 0006_read_state_temporal_check
Revises: 0005_user_search_trgm_indexes
Create Date: 2026-12-27 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0006_read_state_temporal_check"
down_revision: str | None = "0005_user_search_trgm_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE conversation_members
        ADD CONSTRAINT ck_conversation_members_last_read_after_join
        CHECK (last_read_at IS NULL OR last_read_at >= joined_at) NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        VALIDATE CONSTRAINT ck_conversation_members_last_read_after_join
        """
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_conversation_members_last_read_after_join",
        "conversation_members",
        type_="check",
    )
