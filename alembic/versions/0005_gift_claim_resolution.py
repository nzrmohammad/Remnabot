"""Add claim_resolution and claimed_order_id to gift_cards to prevent balance-conversion reclaim.

Revision ID: 0005_gift_claim_resolution
Revises: 0004_engagement_features
Create Date: 2026-11-29 08:45:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_gift_claim_resolution"
down_revision: str | Sequence[str] | None = "0004_engagement_features"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table("gift_cards"):
        return

    cols = {col.get("name") for col in insp.get_columns("gift_cards")}
    indexes = {idx.get("name") for idx in insp.get_indexes("gift_cards")}

    with op.batch_alter_table("gift_cards", schema=None) as batch_op:
        if "claim_resolution" not in cols:
            batch_op.add_column(sa.Column("claim_resolution", sa.String(length=24), nullable=True))
        if "claimed_order_id" not in cols:
            batch_op.add_column(sa.Column("claimed_order_id", sa.Integer(), nullable=True))

    if "ix_gift_cards_claim_resolution" not in indexes:
        op.create_index("ix_gift_cards_claim_resolution", "gift_cards", ["claim_resolution"])


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table("gift_cards"):
        return

    cols = {col.get("name") for col in insp.get_columns("gift_cards")}
    indexes = {idx.get("name") for idx in insp.get_indexes("gift_cards")}

    if "ix_gift_cards_claim_resolution" in indexes:
        op.drop_index("ix_gift_cards_claim_resolution", table_name="gift_cards")

    with op.batch_alter_table("gift_cards", schema=None) as batch_op:
        if "claimed_order_id" in cols:
            batch_op.drop_column("claimed_order_id")
        if "claim_resolution" in cols:
            batch_op.drop_column("claim_resolution")
