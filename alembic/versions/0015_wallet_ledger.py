"""Add append-only wallet_ledger table and financial check constraints.

Revision ID: 0015_wallet_ledger
Revises: 0014_created_at_indexes
Create Date: 2026-12-07 18:35:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0015_wallet_ledger"
down_revision: str | Sequence[str] | None = "0014_created_at_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PG_CHECK_CONSTRAINTS: tuple[tuple[str, str, str], ...] = (
    ("wallets", "ck_wallets_balance_non_negative", "balance >= 0"),
    ("topups", "ck_topups_amount_positive", "amount > 0"),
    ("orders", "ck_orders_amount_non_negative", "amount >= 0"),
    ("red_packets", "ck_red_packets_total_positive", "total_amount > 0"),
    ("red_packets", "ck_red_packets_remaining_non_negative", "remaining_amount >= 0"),
)


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if not insp.has_table("wallet_ledger"):
        op.create_table(
            "wallet_ledger",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "telegram_id",
                sa.BigInteger(),
                sa.ForeignKey("users.telegram_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("amount", sa.BigInteger(), nullable=False),
            sa.Column("balance_after", sa.BigInteger(), nullable=False),
            sa.Column("reason", sa.String(48), nullable=False),
            sa.Column("reference", sa.String(128), nullable=True),
            sa.Column("idempotency_key", sa.String(128), nullable=True, unique=True),
            sa.Column("note", sa.String(256), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.CheckConstraint("balance_after >= 0", name="ck_wallet_ledger_balance_non_negative"),
        )
        op.create_index("ix_wallet_ledger_telegram_id", "wallet_ledger", ["telegram_id"])
        op.create_index("ix_wallet_ledger_reason", "wallet_ledger", ["reason"])
        op.create_index("ix_wallet_ledger_reference", "wallet_ledger", ["reference"])
        op.create_index("ix_wallet_ledger_created_at", "wallet_ledger", ["created_at"])
        op.create_index("ix_wallet_ledger_tg_created", "wallet_ledger", ["telegram_id", "created_at"])

    if bind.dialect.name != "sqlite":
        for tbl, ck_name, expr in _PG_CHECK_CONSTRAINTS:
            if not insp.has_table(tbl):
                continue
            existing = {c["name"] for c in insp.get_check_constraints(tbl)}
            if ck_name not in existing:
                op.create_check_constraint(ck_name, tbl, expr)


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if bind.dialect.name != "sqlite":
        for tbl, ck_name, _ in reversed(_PG_CHECK_CONSTRAINTS):
            if not insp.has_table(tbl):
                continue
            existing = {c["name"] for c in insp.get_check_constraints(tbl)}
            if ck_name in existing:
                op.drop_constraint(ck_name, tbl, type_="check")

    if insp.has_table("wallet_ledger"):
        op.drop_table("wallet_ledger")
