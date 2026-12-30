from __future__ import annotations

from typing import cast

import pytest
from sqlalchemy import CheckConstraint, DefaultClause, Index, PrimaryKeyConstraint, Table

from app.modules.accounts.infrastructure.models import UserModel
from app.modules.messaging.domain import entities as messaging_entities
from app.modules.messaging.infrastructure import models as messaging_models


class TestUserModelLastSeen:
    def test_user_model_defines_nullable_last_seen_at_column(self) -> None:
        table = cast(Table, UserModel.__table__)
        col = table.c.get("last_seen_at")
        assert col is not None
        assert col.nullable is True
        assert col.type.python_type.__name__ == "datetime"

    def test_user_model_has_last_seen_after_created_check_constraint(self) -> None:
        table = cast(Table, UserModel.__table__)
        constraint_names = {c.name for c in table.constraints if isinstance(c, CheckConstraint)}
        assert "ck_users_last_seen_after_created" in constraint_names


class TestMessageModelReceiptStatus:
    def test_message_model_defines_non_null_receipt_status_default_sent(self) -> None:
        table = cast(Table, messaging_models.MessageModel.__table__)
        col = table.c.get("receipt_status")
        assert col is not None
        assert col.nullable is False
        assert isinstance(col.server_default, DefaultClause)
        assert "'sent'" in str(col.server_default.arg)

    def test_message_model_has_receipt_status_check_constraint_and_partial_index(self) -> None:
        table = cast(Table, messaging_models.MessageModel.__table__)
        constraint_names = {c.name for c in table.constraints if isinstance(c, CheckConstraint)}
        assert "ck_messages_receipt_status_valid" in constraint_names

        index_names = {idx.name for idx in table.indexes if isinstance(idx, Index)}
        assert "idx_messages_conv_pending_receipts" in index_names


class TestMessageReceiptModel:
    def test_message_receipt_model_schema_and_constraints(self) -> None:
        model = getattr(messaging_models, "MessageReceiptModel", None)
        assert model is not None

        table = model.__table__
        assert table.name == "message_receipts"
        assert {"message_id", "recipient_user_id", "delivered_at", "read_at"}.issubset(
            table.c.keys()
        )
        assert table.c["message_id"].nullable is False
        assert table.c["recipient_user_id"].nullable is False
        assert table.c["delivered_at"].nullable is False
        assert table.c["read_at"].nullable is True

        pk_cols = [
            col.name
            for c in table.constraints
            if isinstance(c, PrimaryKeyConstraint)
            for col in c.columns
        ]
        assert pk_cols == ["message_id", "recipient_user_id"]

        constraint_names = {c.name for c in table.constraints if isinstance(c, CheckConstraint)}
        assert "ck_message_receipts_read_after_delivered" in constraint_names

        index_names = {idx.name for idx in table.indexes if isinstance(idx, Index)}
        assert "idx_message_receipts_recipient_msg" in index_names


class TestReceiptStatusLattice:
    def test_receipt_status_order_is_strictly_monotonic(self) -> None:
        rank = getattr(messaging_entities, "RECEIPT_STATUS_RANK", None)
        assert rank is not None
        assert rank["sent"] < rank["delivered"] < rank["read"]

    @pytest.mark.parametrize(
        ("current", "candidate", "expected"),
        [
            ("sent", "sent", "sent"),
            ("sent", "delivered", "delivered"),
            ("sent", "read", "read"),
            ("delivered", "sent", "delivered"),
            ("delivered", "delivered", "delivered"),
            ("delivered", "read", "read"),
            ("read", "sent", "read"),
            ("read", "delivered", "read"),
            ("read", "read", "read"),
        ],
    )
    def test_max_receipt_status_never_regresses(
        self,
        current: str,
        candidate: str,
        expected: str,
    ) -> None:
        max_fn = getattr(messaging_entities, "max_receipt_status", None)
        assert max_fn is not None
        assert max_fn(current, candidate) == expected
