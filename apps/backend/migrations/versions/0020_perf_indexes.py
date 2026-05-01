"""Add performance indexes for tournament participants lookup.

Revision ID: 0020
Revises: 0019
Create Date: 2026-05-01

The unique constraint (tournament_id, user_id) on tournament_participants is
helpful for uniqueness, but Postgres can use it only for queries that filter
by both columns. Many of our reads filter by tournament_id alone (count
participants, list waitlist). Add a dedicated single-column index.

Also add an index on tournament_participants.status for the waitlist promotion
query that filters by (tournament_id, status) and orders by waitlisted_at.
"""

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_tournament_participants_tournament_id",
        "tournament_participants",
        ["tournament_id"],
    )
    op.create_index(
        "ix_tournament_participants_status_waitlisted_at",
        "tournament_participants",
        ["tournament_id", "status", "waitlisted_at"],
    )
    op.create_index(
        "ix_bookings_organizer_id",
        "bookings",
        ["organizer_id"],
        if_not_exists=True,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_bookings_organizer_id",
        table_name="bookings",
        if_exists=True,
    )
    op.drop_index(
        "ix_tournament_participants_status_waitlisted_at",
        table_name="tournament_participants",
    )
    op.drop_index(
        "ix_tournament_participants_tournament_id",
        table_name="tournament_participants",
    )
