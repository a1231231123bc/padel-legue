"""The player chose to pay in cash on site instead of by the link.

Revision ID: 0045_pays_cash
Revises: 0044_game_reminder
Create Date: 2026-12-23
"""

import sqlalchemy as sa
from alembic import op

revision = "0045_pays_cash"
down_revision = "0044_game_reminder"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tournament_participants",
        sa.Column("pays_cash", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("tournament_participants", "pays_cash")
