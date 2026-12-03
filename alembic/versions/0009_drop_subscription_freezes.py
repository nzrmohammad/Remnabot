"""Drop unused subscription_freezes table and legacy freeze settings.

Revision ID: 0009_drop_subscription_freezes
Revises: 0008_wave3_features
Create Date: 2026-12-03 21:05:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009_drop_subscription_freezes"
down_revision: str | Sequence[str] | None = "0008_wave3_features"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LEGACY_FREEZE_KEYS = ("freeze_enabled", "freeze_monthly_limit", "freeze_max_days")


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if insp.has_table("subscription_freezes"):
        op.drop_table("subscription_freezes")
    if insp.has_table("app_settings"):
        app_settings = sa.table("app_settings", sa.column("key", sa.String))
        op.execute(app_settings.delete().where(app_settings.c.key.in_(_LEGACY_FREEZE_KEYS)))


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table("subscription_freezes"):
        op.create_table(
            "subscription_freezes",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "telegram_id",
                sa.BigInteger(),
                sa.ForeignKey("users.telegram_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("panel_account_id", sa.String(length=64), nullable=False),
            sa.Column("is_paused", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("frozen_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("remaining_seconds", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
            sa.Column("last_freeze_month", sa.String(length=7), nullable=True),
            sa.Column("freeze_count_month", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("total_freezes", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("telegram_id", "panel_account_id", name="uq_subscription_freeze_user_acc"),
        )
        op.create_index("ix_subscription_freezes_telegram_id", "subscription_freezes", ["telegram_id"])
        op.create_index("ix_subscription_freezes_panel_account_id", "subscription_freezes", ["panel_account_id"])
