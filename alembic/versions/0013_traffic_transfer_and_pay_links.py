"""Add shared_payment_links and traffic_transfers tables.

Revision ID: 0013_traffic_transfer_and_pay_links
Revises: 0012_scheduled_giveaways
Create Date: 2026-12-07 08:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013_traffic_transfer_and_pay_links"
down_revision: str | Sequence[str] | None = "0012_scheduled_giveaways"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table("shared_payment_links"):
        op.create_table(
            "shared_payment_links",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("code", sa.String(length=32), nullable=False),
            sa.Column(
                "creator_telegram_id",
                sa.BigInteger(),
                sa.ForeignKey("users.telegram_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "service_id",
                sa.Integer(),
                sa.ForeignKey("services.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("service_name", sa.String(length=128), nullable=False),
            sa.Column("target_account_id", sa.String(length=64), nullable=True),
            sa.Column("target_username", sa.String(length=64), nullable=True),
            sa.Column("custom_username", sa.String(length=64), nullable=True),
            sa.Column("amount", sa.BigInteger(), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
            sa.Column("payer_telegram_id", sa.BigInteger(), nullable=True),
            sa.Column("order_id", sa.Integer(), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
            sa.UniqueConstraint("code", name="uq_shared_payment_links_code"),
        )
        op.create_index("ix_shared_payment_links_code", "shared_payment_links", ["code"], unique=True)
        op.create_index("ix_shared_payment_links_creator_telegram_id", "shared_payment_links", ["creator_telegram_id"])
        op.create_index("ix_shared_payment_links_status", "shared_payment_links", ["status"])
        op.create_index("ix_shared_payment_links_payer_telegram_id", "shared_payment_links", ["payer_telegram_id"])
        op.create_index("ix_shared_payment_links_expires_at", "shared_payment_links", ["expires_at"])

    if not insp.has_table("traffic_transfers"):
        op.create_table(
            "traffic_transfers",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "telegram_id",
                sa.BigInteger(),
                sa.ForeignKey("users.telegram_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("from_account_id", sa.String(length=64), nullable=False),
            sa.Column("from_username", sa.String(length=64), nullable=False),
            sa.Column("to_account_id", sa.String(length=64), nullable=False),
            sa.Column("to_username", sa.String(length=64), nullable=False),
            sa.Column("transfer_gb", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        )
        op.create_index("ix_traffic_transfers_telegram_id", "traffic_transfers", ["telegram_id"])


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if insp.has_table("traffic_transfers"):
        op.drop_table("traffic_transfers")
    if insp.has_table("shared_payment_links"):
        op.drop_table("shared_payment_links")
