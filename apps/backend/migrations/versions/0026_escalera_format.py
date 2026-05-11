"""Add escalera tournament format.

Team-ladder format described in the rules doc: 16 players = 8 fixed
pairs across 4 courts, winners climb / losers drop after each round.

Revision ID: 0026
Revises: 0025
Create Date: 2026-05-11
"""

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TYPE tournamentformat ADD VALUE IF NOT EXISTS 'escalera'"
    )


def downgrade() -> None:
    pass
