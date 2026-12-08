"""Add clean_scopes_json column to report_settings for per-category auto-clean preferences.

Revision ID: 0016_report_clean_scopes
Revises: 0015_wallet_ledger
Create Date: 2026-12-08 10:15:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0016_report_clean_scopes"
down_revision: str | Sequence[str] | None = "0015_wallet_ledger"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table("report_settings"):
        return
    cols = {col.get("name") for col in insp.get_columns("report_settings")}
    if "clean_scopes_json" not in cols:
        with op.batch_alter_table("report_settings", schema=None) as batch_op:
            batch_op.add_column(sa.Column("clean_scopes_json", sa.Text(), nullable=True))


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table("report_settings"):
        return
    cols = {col.get("name") for col in insp.get_columns("report_settings")}
    if "clean_scopes_json" in cols:
        with op.batch_alter_table("report_settings", schema=None) as batch_op:
            batch_op.drop_column("clean_scopes_json")
