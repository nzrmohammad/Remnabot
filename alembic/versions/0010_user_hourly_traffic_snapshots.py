"""Add user_hourly_traffic_snapshots table for per-user hourly chart telemetry.

Revision ID: 0010_user_hourly_snapshots
Revises: 0009_drop_subscription_freezes
Create Date: 2026-12-05 14:35:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010_user_hourly_snapshots"
down_revision: str | Sequence[str] | None = "0009_drop_subscription_freezes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if insp.has_table("user_hourly_traffic_snapshots"):
        return

    op.create_table(
        "user_hourly_traffic_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("panel_user_id", sa.Integer(), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("total_bytes", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("delta_bytes", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("top_country_code", sa.String(length=8), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("panel_user_id", "timestamp", name="uq_user_hourly_snapshot_user_ts"),
    )
    op.create_index("ix_user_hourly_traffic_snapshots_panel_user_id", "user_hourly_traffic_snapshots", ["panel_user_id"])
    op.create_index("ix_user_hourly_traffic_snapshots_timestamp", "user_hourly_traffic_snapshots", ["timestamp"])


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if insp.has_table("user_hourly_traffic_snapshots"):
        op.drop_table("user_hourly_traffic_snapshots")
