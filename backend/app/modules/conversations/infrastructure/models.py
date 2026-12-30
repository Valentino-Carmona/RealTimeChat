from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    String,
    UniqueConstraint,
    asc,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ConversationModel(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint("dm_user_low_id", "dm_user_high_id", name="uq_conversations_dm_pair"),
        CheckConstraint("type IN ('dm', 'group')", name="ck_conversations_type_valid"),
        CheckConstraint(
            "(type <> 'dm') OR ("
            "dm_user_low_id IS NOT NULL AND dm_user_high_id IS NOT NULL "
            "AND dm_user_low_id < dm_user_high_id "
            "AND group_name IS NULL AND group_description IS NULL)",
            name="ck_conversations_dm_fields",
        ),
        CheckConstraint(
            "(type <> 'group') OR ("
            "dm_user_low_id IS NULL AND dm_user_high_id IS NULL "
            "AND group_name IS NOT NULL AND char_length(group_name) BETWEEN 1 AND 100 "
            "AND btrim(group_name) <> '' "
            "AND (group_description IS NULL OR "
            "(char_length(group_description) BETWEEN 1 AND 500 "
            "AND btrim(group_description) <> '')))",
            name="ck_conversations_group_fields",
        ),
        CheckConstraint(
            "last_message_at IS NULL OR last_message_at >= created_at",
            name="ck_conversations_last_msg_after_create",
        ),
        Index("idx_conversations_dm_user_low_id", "dm_user_low_id"),
        Index("idx_conversations_dm_user_high_id", "dm_user_high_id"),
        Index("idx_conversations_created_by_user_id", "created_by_user_id"),
        Index(
            "idx_conversations_effective_activity",
            text("COALESCE(last_message_at, created_at) DESC"),
            asc("id"),
        ),
        Index(
            "idx_conversations_group_name_lower_trgm",
            text("lower(group_name) gin_trgm_ops"),
            postgresql_using="gin",
            postgresql_where=text("type = 'group'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'dm'"),
    )
    dm_user_low_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
    )
    dm_user_high_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
    )
    group_name: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    group_description: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    last_message_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class ConversationMemberModel(Base):
    __tablename__ = "conversation_members"
    __table_args__ = (
        Index("idx_conversation_members_user_id", "user_id", "conversation_id"),
        Index(
            "idx_conversation_members_user_visible",
            "user_id",
            "conversation_id",
            postgresql_where=text("is_hidden = FALSE"),
        ),
        Index(
            "idx_conversation_members_active_conv",
            "conversation_id",
            "user_id",
            postgresql_where=text("status = 'active'"),
        ),
        CheckConstraint(
            "opened_at IS NULL OR opened_at >= joined_at",
            name="ck_conversation_members_opened_after_join",
        ),
        CheckConstraint(
            "last_read_seq IS NULL OR last_read_seq >= 0",
            name="ck_conversation_members_last_read_seq_nonneg",
        ),
        CheckConstraint(
            "last_read_at IS NULL OR last_read_seq IS NOT NULL",
            name="ck_conversation_members_last_read_at_requires_seq",
        ),
        CheckConstraint(
            "cleared_before_seq IS NULL OR cleared_before_seq >= 0",
            name="ck_conversation_members_cleared_before_seq_nonneg",
        ),
        CheckConstraint(
            "(cleared_at IS NULL AND cleared_before_seq IS NULL) "
            "OR (cleared_at IS NOT NULL AND cleared_before_seq IS NOT NULL)",
            name="ck_conversation_members_cleared_pair",
        ),
        CheckConstraint(
            "cleared_at IS NULL OR cleared_at >= joined_at",
            name="ck_conversation_members_cleared_after_join",
        ),
        CheckConstraint(
            "last_isolated_message_at IS NULL OR last_isolated_message_at >= joined_at",
            name="ck_conversation_members_isolated_after_join",
        ),
        CheckConstraint(
            "role IN ('admin', 'member')",
            name="ck_conversation_members_role_valid",
        ),
        CheckConstraint(
            "status IN ('active', 'left', 'removed')",
            name="ck_conversation_members_status_valid",
        ),
        CheckConstraint(
            "(status = 'active' AND left_at IS NULL) "
            "OR (status IN ('left', 'removed') AND left_at IS NOT NULL AND left_at >= joined_at)",
            name="ck_conversation_members_left_at_status",
        ),
        CheckConstraint(
            "joined_after_seq IS NULL OR joined_after_seq >= 0",
            name="ck_conversation_members_joined_after_seq_nonneg",
        ),
        CheckConstraint(
            "joined_order_seq > 0",
            name="ck_conversation_members_joined_order_seq_pos",
        ),
        CheckConstraint(
            "(status = 'active' "
            "AND departed_group_name_snapshot IS NULL "
            "AND departed_last_activity_at IS NULL "
            "AND sidebar_removed_at IS NULL) "
            "OR (status IN ('left', 'removed'))",
            name="ck_conversation_members_departed_snapshot_status",
        ),
        CheckConstraint(
            "sidebar_removed_at IS NULL OR (left_at IS NOT NULL AND sidebar_removed_at >= left_at)",
            name="ck_conversation_members_sidebar_removed_after_left",
        ),
        CheckConstraint(
            "departed_last_activity_at IS NULL OR departed_last_activity_at >= joined_at",
            name="ck_conversation_members_departed_activity_after_join",
        ),
        CheckConstraint(
            "status = 'active' OR role = 'member'",
            name="ck_conversation_members_departed_role_member",
        ),
        CheckConstraint(
            "departed_group_name_snapshot IS NULL OR btrim(departed_group_name_snapshot) <> ''",
            name="ck_conversation_members_departed_name_nonblank",
        ),
    )

    conversation_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    opened_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_read_seq: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )
    last_read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    is_hidden: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    cleared_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    cleared_before_seq: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )
    last_isolated_message_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    role: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'member'"),
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'active'"),
    )
    left_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    joined_after_seq: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )
    joined_order_seq: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        server_default=text("nextval('conversation_members_joined_order_seq')"),
    )
    departed_group_name_snapshot: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    departed_last_activity_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    sidebar_removed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class GroupMembershipIntervalModel(Base):
    __tablename__ = "group_membership_intervals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["conversation_id", "user_id"],
            ["conversation_members.conversation_id", "conversation_members.user_id"],
            ondelete="CASCADE",
            name="fk_gmi_conversation_member",
        ),
        CheckConstraint("start_seq >= 0", name="ck_gmi_start_seq_nonneg"),
        CheckConstraint(
            "(end_seq IS NULL AND end_at IS NULL) "
            "OR (end_seq IS NOT NULL AND end_at IS NOT NULL "
            "AND end_seq >= start_seq AND end_at >= start_at)",
            name="ck_gmi_end_pair",
        ),
        CheckConstraint(
            "NOT (is_discarded = TRUE AND end_seq IS NULL)",
            name="ck_gmi_discarded_requires_closed",
        ),
        Index(
            "uq_gmi_one_open_interval",
            "conversation_id",
            "user_id",
            unique=True,
            postgresql_where=text("end_seq IS NULL AND is_discarded = FALSE"),
        ),
        Index(
            "idx_gmi_conv_user_visible",
            "conversation_id",
            "user_id",
            "start_seq",
            postgresql_where=text("is_discarded = FALSE"),
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    conversation_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=False,
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=False,
    )
    start_seq: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        server_default=text("0"),
    )
    start_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    end_seq: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )
    end_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    is_discarded: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
