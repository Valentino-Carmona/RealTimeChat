from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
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
        CheckConstraint("type = 'dm'", name="ck_conversations_type_dm"),
        CheckConstraint(
            "dm_user_low_id < dm_user_high_id",
            name="ck_conversations_dm_pair_ordered",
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
    dm_user_low_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    dm_user_high_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_by_user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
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
            "last_read_at IS NULL OR last_read_at >= joined_at",
            name="ck_conversation_members_last_read_after_join",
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
