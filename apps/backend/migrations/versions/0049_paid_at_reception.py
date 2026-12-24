"""Fees paid at the reception of the club where the game is played.

Revision ID: 0049_paid_at_reception
Revises: 0048_player_prices
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = "0049_paid_at_reception"
down_revision = "0048_player_prices"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "accounting_entries",
        sa.Column("at_reception", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("accounting_entries", "at_reception")
