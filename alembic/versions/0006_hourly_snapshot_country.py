"""Add top_country_code to hourly_traffic_snapshots for usage bar flag rendering.

Revision ID: 0006_hourly_snapshot_country
Revises: 0005_gift_claim_resolution
Create Date: 2026-12-01 16:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006_hourly_snapshot_country"
down_revision: str | Sequence[str] | None = "0005_gift_claim_resolution"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table("hourly_traffic_snapshots"):
        return

    cols = {col.get("name") for col in insp.get_columns("hourly_traffic_snapshots")}
    if "top_country_code" in cols:
        return

    with op.batch_alter_table("hourly_traffic_snapshots", schema=None) as batch_op:
        batch_op.add_column(sa.Column("top_country_code", sa.String(length=8), nullable=True))


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table("hourly_traffic_snapshots"):
        return

    cols = {col.get("name") for col in insp.get_columns("hourly_traffic_snapshots")}
    if "top_country_code" not in cols:
        return

    with op.batch_alter_table("hourly_traffic_snapshots", schema=None) as batch_op:
        batch_op.drop_column("top_country_code")
