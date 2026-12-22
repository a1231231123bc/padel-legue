"""accounting_changes: history of corrections; a fee may be paid in parts.

Revision ID: 0041_accounting_changes
Revises: 0040_late_leaves
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0041_accounting_changes"
down_revision = "0040_late_leaves"
branch_labels = None
depends_on = None

LIVE_FEE = sa.text("kind = 'fee' AND deleted_at IS NULL")


def upgrade() -> None:
    op.create_table(
        "accounting_changes",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("entry_id", sa.Integer, nullable=True),
        sa.Column("before", sa.JSON, nullable=False),
        sa.Column("after", sa.JSON, nullable=True),
        sa.Column("actor_id", sa.Integer, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.drop_index("uq_accounting_fee", table_name="accounting_entries")
    op.create_index(
        "ix_accounting_fee", "accounting_entries", ["tournament_id", "player_id"],
        postgresql_where=LIVE_FEE,
    )


def downgrade() -> None:
    # Fails if some fee was paid in parts: such entries have to be joined by hand first.
    op.create_index(
        "uq_accounting_fee", "accounting_entries", ["tournament_id", "player_id"],
        unique=True, postgresql_where=LIVE_FEE,
    )
    op.drop_index("ix_accounting_fee", table_name="accounting_entries")
    op.drop_table("accounting_changes")
