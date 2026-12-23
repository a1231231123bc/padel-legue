"""When the players were reminded of the game, a couple of hours before it.

Revision ID: 0044_game_reminder
Revises: 0043_payment_receipts
Create Date: 2026-12-23
"""

import sqlalchemy as sa
from alembic import op

revision = "0044_game_reminder"
down_revision = "0043_payment_receipts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tournaments", sa.Column("reminded_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("tournaments", "reminded_at")
