"""Which admin took the player's cash.

Revision ID: 0050_cash_holder
Revises: 0049_paid_at_reception
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = "0050_cash_holder"
down_revision = "0049_paid_at_reception"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("accounting_entries", sa.Column("cash_holder_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("accounting_entries", "cash_holder_id")
