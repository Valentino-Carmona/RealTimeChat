"""add qa integrity constraints and message search trigram index

Revision ID: 0010_qa_integrity_search
Revises: 0009_message_actions_and_search
Create Date: 2026-12-28 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0010_qa_integrity_search"
down_revision: str | None = "0009_message_actions_and_search"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_messages_conversation_id_id",
        "messages",
        ["conversation_id", "id"],
    )
    op.execute(
        "ALTER TABLE messages DROP CONSTRAINT IF EXISTS messages_quoted_message_id_fkey"
    )
    op.execute(
        """
        ALTER TABLE messages
        ADD CONSTRAINT fk_messages_quoted_same_conversation
        FOREIGN KEY (conversation_id, quoted_message_id)
        REFERENCES messages (conversation_id, id)
        ON DELETE SET NULL (quoted_message_id)
        NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE messages
        ADD CONSTRAINT ck_messages_not_edited_and_deleted
        CHECK (deleted_at IS NULL OR edited_at IS NULL)
        NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        ADD CONSTRAINT ck_conversation_members_cleared_after_join
        CHECK (cleared_at IS NULL OR cleared_at >= joined_at)
        NOT VALID
        """
    )

    with op.get_context().autocommit_block():
        op.execute(
            "ALTER TABLE messages VALIDATE CONSTRAINT fk_messages_quoted_same_conversation"
        )
        op.execute(
            "ALTER TABLE messages VALIDATE CONSTRAINT ck_messages_not_edited_and_deleted"
        )
        op.execute(
            "ALTER TABLE conversation_members VALIDATE CONSTRAINT "
            "ck_conversation_members_cleared_after_join"
        )
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_messages_body_lower_trgm
            ON messages USING gin (lower(body) gin_trgm_ops)
            WHERE deleted_at IS NULL
            """
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_messages_body_lower_trgm")
    op.execute(
        "ALTER TABLE conversation_members DROP CONSTRAINT IF EXISTS "
        "ck_conversation_members_cleared_after_join"
    )
    op.execute(
        "ALTER TABLE messages DROP CONSTRAINT IF EXISTS ck_messages_not_edited_and_deleted"
    )
    op.execute(
        "ALTER TABLE messages DROP CONSTRAINT IF EXISTS fk_messages_quoted_same_conversation"
    )
    op.execute(
        """
        ALTER TABLE messages
        ADD CONSTRAINT messages_quoted_message_id_fkey
        FOREIGN KEY (quoted_message_id)
        REFERENCES messages (id)
        ON DELETE SET NULL
        NOT VALID
        """
    )
    op.drop_constraint("uq_messages_conversation_id_id", "messages", type_="unique")
    with op.get_context().autocommit_block():
        op.execute(
            "ALTER TABLE messages VALIDATE CONSTRAINT messages_quoted_message_id_fkey"
        )
