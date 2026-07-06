"""Leagues (multi-tenancy foundation) + per-league memberships.

Additive & non-destructive. Introduces the tenant concept:

* ``leagues`` — one row per tenant (club / coach / federation).
* ``league_memberships`` — per-league identity (role/level/rating/stats).
* ``league_id`` on ``courts`` / ``tournaments`` / ``bookings``.

Everything that existed before the pivot is backfilled into a single
default league (slug ``padelbook``) so the live Telegram product keeps
working unchanged. Platform baseline currency is ``RUB`` (RF market);
currency stays a per-league field so a Dubai league can set its own later.

Revision ID: 0027
Revises: 0026
Create Date: 2026-07-03
"""

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None

DEFAULT_SLUG = "padelbook"
_SCOPED_TABLES = ("courts", "tournaments", "bookings")


def upgrade() -> None:
    # ── leagues ────────────────────────────────────────────────
    op.create_table(
        "leagues",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("slug", sa.String(64), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("sport", sa.String(32), nullable=False, server_default=sa.text("'padel'")),
        sa.Column("currency", sa.String(8), nullable=False, server_default=sa.text("'RUB'")),
        sa.Column("status", sa.String(16), nullable=False, server_default=sa.text("'draft'")),
        sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("branding", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("feature_flags", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("payment_config", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("custom_domain", sa.String(255), nullable=True),
        sa.Column("rules_md", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_leagues_slug", "leagues", ["slug"], unique=True)

    # ── league_memberships ─────────────────────────────────────
    op.create_table(
        "league_memberships",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("league_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(16), nullable=False, server_default=sa.text("'player'")),
        sa.Column("status", sa.String(16), nullable=False, server_default=sa.text("'active'")),
        sa.Column("level", sa.String(4), nullable=False, server_default=sa.text("'C'")),
        sa.Column("rating", sa.Float(), nullable=False, server_default=sa.text("5.0")),
        sa.Column("games_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("wins_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["league_id"], ["leagues.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("league_id", "user_id", name="uq_league_member"),
    )
    op.create_index("ix_league_memberships_league_id", "league_memberships", ["league_id"])
    op.create_index("ix_league_memberships_user_id", "league_memberships", ["user_id"])

    # ── default tenant (pre-pivot reality) ─────────────────────
    op.execute(
        sa.text(
            """
            INSERT INTO leagues (slug, name, description, sport, currency, status, is_public)
            VALUES (:slug, 'PadelBook', 'Default league (pre-pivot data)',
                    'padel', 'RUB', 'active', false)
            """
        ).bindparams(slug=DEFAULT_SLUG)
    )

    # Backfill a membership for every existing user, carrying their
    # role/level/rating/stats into the default league.
    op.execute(
        sa.text(
            """
            INSERT INTO league_memberships
                (league_id, user_id, role, status, level, rating, games_count, wins_count)
            SELECT
                (SELECT id FROM leagues WHERE slug = :slug),
                u.id,
                CASE
                    WHEN u.role IN ('admin', 'superadmin') THEN 'admin'
                    WHEN u.role = 'organizer' THEN 'organizer'
                    ELSE 'player'
                END,
                'active',
                u.level,
                u.rating,
                u.games_count,
                u.wins_count
            FROM users u
            """
        ).bindparams(slug=DEFAULT_SLUG)
    )

    # ── league_id on scoped tables (expand phase) ──────────────
    # Nullable for now: existing rows are backfilled to the default league,
    # but write-paths don't set league_id yet. A later migration tightens
    # these to NOT NULL once every create-path is tenant-aware.
    for table in _SCOPED_TABLES:
        op.add_column(table, sa.Column("league_id", sa.Integer(), nullable=True))
        op.execute(
            sa.text(
                f"UPDATE {table} SET league_id = "
                "(SELECT id FROM leagues WHERE slug = :slug)"
            ).bindparams(slug=DEFAULT_SLUG)
        )
        op.create_foreign_key(
            f"fk_{table}_league_id", table, "leagues", ["league_id"], ["id"],
            ondelete="RESTRICT",
        )
        op.create_index(f"ix_{table}_league_id", table, ["league_id"])


def downgrade() -> None:
    for table in _SCOPED_TABLES:
        op.drop_index(f"ix_{table}_league_id", table_name=table)
        op.drop_constraint(f"fk_{table}_league_id", table, type_="foreignkey")
        op.drop_column(table, "league_id")

    op.drop_index("ix_league_memberships_user_id", table_name="league_memberships")
    op.drop_index("ix_league_memberships_league_id", table_name="league_memberships")
    op.drop_table("league_memberships")
    op.drop_index("ix_leagues_slug", table_name="leagues")
    op.drop_table("leagues")
