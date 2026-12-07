"""Add scheduled_giveaways and scheduled_giveaway_entries tables.

Revision ID: 0012_scheduled_giveaways
Revises: 0011_user_email
Create Date: 2026-12-07 07:25:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012_scheduled_giveaways"
down_revision: str | Sequence[str] | None = "0011_user_email"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table("scheduled_giveaways"):
        op.create_table(
            "scheduled_giveaways",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("code", sa.String(length=32), nullable=False),
            sa.Column("title", sa.String(length=128), nullable=False),
            sa.Column("prize_type", sa.String(length=24), nullable=False, server_default="spin_ticket"),
            sa.Column("prize_value", sa.BigInteger(), nullable=False, server_default="1"),
            sa.Column("max_winners", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("entries_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
            sa.Column("winners_json", sa.Text(), nullable=True),
            sa.Column("created_by_id", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("drawn_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
            sa.UniqueConstraint("code", name="uq_scheduled_giveaways_code"),
        )
        op.create_index("ix_scheduled_giveaways_code", "scheduled_giveaways", ["code"], unique=True)
        op.create_index("ix_scheduled_giveaways_status", "scheduled_giveaways", ["status"])
        op.create_index("ix_scheduled_giveaways_ends_at", "scheduled_giveaways", ["ends_at"])

    if not insp.has_table("scheduled_giveaway_entries"):
        op.create_table(
            "scheduled_giveaway_entries",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "giveaway_id",
                sa.Integer(),
                sa.ForeignKey("scheduled_giveaways.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "telegram_id",
                sa.BigInteger(),
                sa.ForeignKey("users.telegram_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("display_name", sa.String(length=128), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
            sa.UniqueConstraint("giveaway_id", "telegram_id", name="uq_giveaway_entry_user"),
        )
        op.create_index("ix_scheduled_giveaway_entries_giveaway_id", "scheduled_giveaway_entries", ["giveaway_id"])
        op.create_index("ix_scheduled_giveaway_entries_telegram_id", "scheduled_giveaway_entries", ["telegram_id"])


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if insp.has_table("scheduled_giveaway_entries"):
        op.drop_table("scheduled_giveaway_entries")
    if insp.has_table("scheduled_giveaways"):
        op.drop_table("scheduled_giveaways")
