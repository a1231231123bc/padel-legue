"""Attendance confirmation before a tournament.

``tournament_participants.attendance_requested_at`` — the player was asked
"are you coming?"; ``attendance_confirmed_at`` — they said yes (or signed
up when the question was already due). ``tournaments.attendance_reported_at``
— the list of unconfirmed players was posted (idempotency).

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for column in ("attendance_requested_at", "attendance_confirmed_at"):
        op.add_column(
            "tournament_participants",
            sa.Column(column, sa.DateTime(timezone=True), nullable=True),
        )
    op.add_column(
        "tournaments",
        sa.Column("attendance_reported_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("tournaments", "attendance_reported_at")
    op.drop_column("tournament_participants", "attendance_confirmed_at")
    op.drop_column("tournament_participants", "attendance_requested_at")
