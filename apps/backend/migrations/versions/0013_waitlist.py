"""add waitlist fields to tournament_participants

Revision ID: 0013
Revises: 0012
Create Date: 2026-02-27
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tournament_participants",
        sa.Column("status", sa.String(16), nullable=False, server_default="confirmed"),
    )
    op.add_column(
        "tournament_participants",
        sa.Column("waitlisted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.alter_column("tournament_participants", "status", server_default=None)


def downgrade() -> None:
    op.drop_column("tournament_participants", "waitlisted_at")
    op.drop_column("tournament_participants", "status")
