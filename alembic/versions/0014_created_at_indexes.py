"""Add created_at indexes on high-volume billing and audit log tables.

Revision ID: 0014_created_at_indexes
Revises: 0013_traffic_and_pay_links
Create Date: 2026-12-07 17:15:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014_created_at_indexes"
down_revision: str | Sequence[str] | None = "0013_traffic_and_pay_links"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_INDEX_TARGETS: tuple[tuple[str, str], ...] = (
    ("topups", "ix_topups_created_at"),
    ("orders", "ix_orders_created_at"),
    ("crypto_invoices", "ix_crypto_invoices_created_at"),
    ("card_auto_invoices", "ix_card_auto_invoices_created_at"),
    ("bank_sms_logs", "ix_bank_sms_logs_created_at"),
    ("admin_logs", "ix_admin_logs_created_at"),
)


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    for table_name, index_name in _INDEX_TARGETS:
        if not insp.has_table(table_name):
            continue
        existing = {ix["name"] for ix in insp.get_indexes(table_name)}
        if index_name not in existing:
            op.create_index(index_name, table_name, ["created_at"])


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    for table_name, index_name in reversed(_INDEX_TARGETS):
        if not insp.has_table(table_name):
            continue
        existing = {ix["name"] for ix in insp.get_indexes(table_name)}
        if index_name in existing:
            op.drop_index(index_name, table_name=table_name)
