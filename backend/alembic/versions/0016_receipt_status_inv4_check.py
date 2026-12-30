"""enforce INV-4 CHECK constraint on messages.receipt_status

Revision ID: 0016_receipt_status_inv4_check
Revises: 0015_presence_and_receipts
Create Date: 2026-12-30 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0016_receipt_status_inv4_check"
down_revision: str | None = "0015_presence_and_receipts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE messages
        ADD CONSTRAINT ck_messages_receipt_status_inv4
        CHECK (
            (kind = 'user_message' AND visible_only_to_user_id IS NULL)
            OR receipt_status = 'sent'
        )
        NOT VALID
        """
    )

    with op.get_context().autocommit_block():
        op.execute(
            "ALTER TABLE messages VALIDATE CONSTRAINT ck_messages_receipt_status_inv4"
        )


def downgrade() -> None:
    op.drop_constraint("ck_messages_receipt_status_inv4", "messages", type_="check")
