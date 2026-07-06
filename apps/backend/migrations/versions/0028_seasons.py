"""Seasons domain: seasons, divisions, season_entries, standings.

Also links tournaments to a season+division (a "matchday"). All additive:
existing standalone tournaments keep ``season_id``/``division_id`` NULL.

Revision ID: 0028
Revises: 0027
Create Date: 2026-07-03
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "seasons",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("league_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default=sa.text("'upcoming'")),
        sa.Column("starts_on", sa.Date(), nullable=True),
        sa.Column("ends_on", sa.Date(), nullable=True),
        sa.Column("points_rules", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["league_id"], ["leagues.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_seasons_league_id", "seasons", ["league_id"])

    op.create_table(
        "divisions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("season_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("tier", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("promote_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("relegate_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.ForeignKeyConstraint(["season_id"], ["seasons.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_divisions_season_id", "divisions", ["season_id"])

    op.create_table(
        "season_entries",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("division_id", sa.Integer(), nullable=False),
        sa.Column("membership_id", sa.Integer(), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["division_id"], ["divisions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["membership_id"], ["league_memberships.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("division_id", "membership_id", name="uq_division_entry"),
    )
    op.create_index("ix_season_entries_division_id", "season_entries", ["division_id"])
    op.create_index("ix_season_entries_membership_id", "season_entries", ["membership_id"])

    op.create_table(
        "standings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("division_id", sa.Integer(), nullable=False),
        sa.Column("membership_id", sa.Integer(), nullable=False),
        sa.Column("played", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("won", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("points", sa.Float(), nullable=False, server_default=sa.text("0")),
        sa.Column("rank", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["division_id"], ["divisions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["membership_id"], ["league_memberships.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("division_id", "membership_id", name="uq_division_standing"),
    )
    op.create_index("ix_standings_division_id", "standings", ["division_id"])
    op.create_index("ix_standings_membership_id", "standings", ["membership_id"])

    # Link tournaments to a season+division (a "matchday").
    op.add_column("tournaments", sa.Column("season_id", sa.Integer(), nullable=True))
    op.add_column("tournaments", sa.Column("division_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_tournaments_season_id", "tournaments", "seasons", ["season_id"], ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_tournaments_division_id", "tournaments", "divisions", ["division_id"], ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_tournaments_season_id", "tournaments", ["season_id"])
    op.create_index("ix_tournaments_division_id", "tournaments", ["division_id"])


def downgrade() -> None:
    op.drop_index("ix_tournaments_division_id", table_name="tournaments")
    op.drop_index("ix_tournaments_season_id", table_name="tournaments")
    op.drop_constraint("fk_tournaments_division_id", "tournaments", type_="foreignkey")
    op.drop_constraint("fk_tournaments_season_id", "tournaments", type_="foreignkey")
    op.drop_column("tournaments", "division_id")
    op.drop_column("tournaments", "season_id")

    for idx, tbl in [
        ("ix_standings_membership_id", "standings"),
        ("ix_standings_division_id", "standings"),
    ]:
        op.drop_index(idx, table_name=tbl)
    op.drop_table("standings")
    op.drop_index("ix_season_entries_membership_id", table_name="season_entries")
    op.drop_index("ix_season_entries_division_id", table_name="season_entries")
    op.drop_table("season_entries")
    op.drop_index("ix_divisions_season_id", table_name="divisions")
    op.drop_table("divisions")
    op.drop_index("ix_seasons_league_id", table_name="seasons")
    op.drop_table("seasons")
