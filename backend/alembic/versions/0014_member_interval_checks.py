"""add CHECK constraints for departed member role/name and discarded intervals

Revision ID: 0014_member_interval_checks
Revises: 0013_creator_fk_set_null
Create Date: 2026-12-29 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0014_member_interval_checks"
down_revision: str | None = "0013_creator_fk_set_null"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE conversation_members
        ADD CONSTRAINT ck_conversation_members_departed_role_member
        CHECK (status = 'active' OR role = 'member')
        NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE conversation_members
        ADD CONSTRAINT ck_conversation_members_departed_name_nonblank
        CHECK (
            departed_group_name_snapshot IS NULL
            OR btrim(departed_group_name_snapshot) <> ''
        )
        NOT VALID
        """
    )
    op.execute(
        """
        ALTER TABLE group_membership_intervals
        ADD CONSTRAINT ck_gmi_discarded_requires_closed
        CHECK (NOT (is_discarded = TRUE AND end_seq IS NULL))
        NOT VALID
        """
    )

    with op.get_context().autocommit_block():
        op.execute(
            "ALTER TABLE conversation_members VALIDATE CONSTRAINT "
            "ck_conversation_members_departed_role_member"
        )
        op.execute(
            "ALTER TABLE conversation_members VALIDATE CONSTRAINT "
            "ck_conversation_members_departed_name_nonblank"
        )
        op.execute(
            "ALTER TABLE group_membership_intervals VALIDATE CONSTRAINT "
            "ck_gmi_discarded_requires_closed"
        )


def downgrade() -> None:
    op.drop_constraint(
        "ck_gmi_discarded_requires_closed",
        "group_membership_intervals",
        type_="check",
    )
    op.drop_constraint(
        "ck_conversation_members_departed_name_nonblank",
        "conversation_members",
        type_="check",
    )
    op.drop_constraint(
        "ck_conversation_members_departed_role_member",
        "conversation_members",
        type_="check",
    )
