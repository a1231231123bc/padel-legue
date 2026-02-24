"""add tournament format settings and extra formats

Revision ID: 0008
Revises: 0007
Create Date: 2026-02-24
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DO $$ BEGIN
            ALTER TYPE tournamentformat ADD VALUE IF NOT EXISTS 'americano';
            ALTER TYPE tournamentformat ADD VALUE IF NOT EXISTS 'mexicano';
            ALTER TYPE tournamentformat ADD VALUE IF NOT EXISTS 'king_of_court';
            ALTER TYPE tournamentformat ADD VALUE IF NOT EXISTS 'doubles_matches';
        END $$;
        """
    )
    op.add_column(
        "tournaments",
        sa.Column(
            "format_settings",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("tournaments", "format_settings")
