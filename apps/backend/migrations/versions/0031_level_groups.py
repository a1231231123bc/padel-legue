"""Level groups inside one tournament.

``group_no`` on participants and matches: which group (its own courts,
format and leaderboard) the player / match belongs to. NULL = the
tournament is not split. Group settings are in
``tournaments.format_settings.level_groups``.

Revision ID: 0031_level_groups
Revises: 0030_accounting
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0031_level_groups"
down_revision = "0030_accounting"
branch_labels = None
depends_on = None

_TABLES = ("tournament_participants", "tournament_matches")


def upgrade() -> None:
    for table in _TABLES:
        op.add_column(table, sa.Column("group_no", sa.Integer(), nullable=True))


def downgrade() -> None:
    for table in _TABLES:
        op.drop_column(table, "group_no")
