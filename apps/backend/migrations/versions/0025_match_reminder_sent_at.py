"""Match reminder idempotency column.

``tournament_matches.reminder_sent_at`` (timestamptz, nullable). Set by
the scheduler when a "match in 15 min" DM has been enqueued for that
match, so we don't send it twice.

Revision ID: 0025
Revises: 0024
Create Date: 2026-05-01
"""

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tournament_matches",
        sa.Column("reminder_sent_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("tournament_matches", "reminder_sent_at")
