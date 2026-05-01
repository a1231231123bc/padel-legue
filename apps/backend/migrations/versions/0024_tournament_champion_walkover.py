"""Tournament champion + match walkover.

Adds:
* ``tournaments.champion_user_ids`` (JSON, nullable) — winning team after
  a bracket-style tournament finishes. ``[player_id, partner_id]`` for
  team formats, ``[player_id]`` for solo, NULL while in progress / for
  league formats that don't pick a single winner.
* ``tournaments.completed_at`` (timestamptz, nullable).
* ``tournament_matches.is_walkover`` (boolean, default false) — flag set
  when a match is decided because one side didn't show up.

Revision ID: 0024
Revises: 0023
Create Date: 2026-05-01
"""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tournaments",
        sa.Column("champion_user_ids", sa.JSON(), nullable=True),
    )
    op.add_column(
        "tournaments",
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "tournament_matches",
        sa.Column(
            "is_walkover",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade() -> None:
    op.drop_column("tournament_matches", "is_walkover")
    op.drop_column("tournaments", "completed_at")
    op.drop_column("tournaments", "champion_user_ids")
