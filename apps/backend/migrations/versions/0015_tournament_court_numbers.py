"""add court_numbers to tournament and court_number to tournament_matches

Revision ID: 0015
Revises: 0014
Create Date: 2026-02-27

"""

from alembic import op
import sqlalchemy as sa


revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tournament_matches", sa.Column("court_number", sa.Integer(), nullable=True))
    op.add_column(
        "tournaments",
        sa.Column("court_numbers", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("tournaments", "court_numbers")
    op.drop_column("tournament_matches", "court_number")
