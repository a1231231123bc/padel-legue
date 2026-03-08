"""add social_games tournament format

Revision ID: 0014
Revises: 0013
Create Date: 2026-02-27

"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TYPE tournamentformat ADD VALUE IF NOT EXISTS 'social_games'"
    )


def downgrade() -> None:
    pass
