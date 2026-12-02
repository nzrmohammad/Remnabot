"""Add reseller columns, multi-stage retention tracking, and per-account auto-renew preferences.

Revision ID: 0007_feature_suite
Revises: 0006_hourly_snapshot_country
Create Date: 2026-12-02 20:30:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_feature_suite"
down_revision: str | Sequence[str] | None = "0006_hourly_snapshot_country"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())

    if insp.has_table("users"):
        user_cols = {col.get("name") for col in insp.get_columns("users")}
        with op.batch_alter_table("users", schema=None) as batch_op:
            if "is_reseller" not in user_cols:
                batch_op.add_column(sa.Column("is_reseller", sa.Boolean(), nullable=False, server_default=sa.false()))
            if "reseller_discount_pct" not in user_cols:
                batch_op.add_column(
                    sa.Column("reseller_discount_pct", sa.Integer(), nullable=False, server_default=sa.text("0"))
                )
            if "reseller_brand_name" not in user_cols:
                batch_op.add_column(sa.Column("reseller_brand_name", sa.String(length=64), nullable=True))

    if insp.has_table("retention_state"):
        ret_cols = {col.get("name") for col in insp.get_columns("retention_state")}
        with op.batch_alter_table("retention_state", schema=None) as batch_op:
            if "stage" not in ret_cols:
                batch_op.add_column(sa.Column("stage", sa.Integer(), nullable=False, server_default=sa.text("1")))
            if "last_coupon_code" not in ret_cols:
                batch_op.add_column(sa.Column("last_coupon_code", sa.String(length=32), nullable=True))

    if not insp.has_table("account_auto_renews"):
        op.create_table(
            "account_auto_renews",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "telegram_id",
                sa.BigInteger(),
                sa.ForeignKey("users.telegram_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("panel_account_id", sa.String(length=64), nullable=False),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.UniqueConstraint("telegram_id", "panel_account_id", name="uq_account_auto_renew_user_acc"),
        )
        op.create_index("ix_account_auto_renews_telegram_id", "account_auto_renews", ["telegram_id"])
        op.create_index("ix_account_auto_renews_panel_account_id", "account_auto_renews", ["panel_account_id"])


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())

    if insp.has_table("account_auto_renews"):
        op.drop_table("account_auto_renews")

    if insp.has_table("retention_state"):
        ret_cols = {col.get("name") for col in insp.get_columns("retention_state")}
        with op.batch_alter_table("retention_state", schema=None) as batch_op:
            if "last_coupon_code" in ret_cols:
                batch_op.drop_column("last_coupon_code")
            if "stage" in ret_cols:
                batch_op.drop_column("stage")

    if insp.has_table("users"):
        user_cols = {col.get("name") for col in insp.get_columns("users")}
        with op.batch_alter_table("users", schema=None) as batch_op:
            if "reseller_brand_name" in user_cols:
                batch_op.drop_column("reseller_brand_name")
            if "reseller_discount_pct" in user_cols:
                batch_op.drop_column("reseller_discount_pct")
            if "is_reseller" in user_cols:
                batch_op.drop_column("is_reseller")
