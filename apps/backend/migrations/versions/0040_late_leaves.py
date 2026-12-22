"""late_leaves: who gave up a place too late and still owes the fee.

Revision ID: 0040_late_leaves
Revises: 0039_god_mode
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0040_late_leaves"
down_revision = "0039_god_mode"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "late_leaves",
        sa.Column("tournament_id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("user_id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("left_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("late_leaves")
