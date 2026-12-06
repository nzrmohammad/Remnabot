"""Add nullable unique email column to users table.

Revision ID: 0011_user_email
Revises: 0010_user_hourly_snapshots
Create Date: 2026-12-06 21:06:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011_user_email"
down_revision: str | Sequence[str] | None = "0010_user_hourly_snapshots"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table("users"):
        return

    user_cols = {col.get("name") for col in insp.get_columns("users")}
    user_indexes = {idx.get("name") for idx in insp.get_indexes("users")}
    with op.batch_alter_table("users", schema=None) as batch_op:
        if "email" not in user_cols:
            batch_op.add_column(sa.Column("email", sa.String(length=254), nullable=True))
        if "ix_users_email" not in user_indexes:
            batch_op.create_index("ix_users_email", ["email"], unique=True)


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table("users"):
        return

    user_cols = {col.get("name") for col in insp.get_columns("users")}
    user_indexes = {idx.get("name") for idx in insp.get_indexes("users")}
    with op.batch_alter_table("users", schema=None) as batch_op:
        if "ix_users_email" in user_indexes:
            batch_op.drop_index("ix_users_email")
        if "email" in user_cols:
            batch_op.drop_column("email")
