"""Free games an admin gives to a player.

Revision ID: 0045_free_games
Revises: 0044_game_reminder
Create Date: 2026-12-23
"""

import sqlalchemy as sa
from alembic import op

revision = "0045_free_games"
down_revision = "0044_game_reminder"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "free_game_grants",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("games", sa.Integer(), nullable=False),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.Column("granted_by_id", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.String(36), nullable=True, unique=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_id", sa.Integer(), nullable=True),
    )
    op.create_index("ix_free_game_grants_user_id", "free_game_grants", ["user_id"])
    op.add_column("accounting_entries", sa.Column("free_grant_id", sa.Integer(), nullable=True))
    op.create_index("ix_accounting_entries_free_grant_id", "accounting_entries", ["free_grant_id"])


def downgrade() -> None:
    op.drop_index("ix_accounting_entries_free_grant_id", table_name="accounting_entries")
    op.drop_column("accounting_entries", "free_grant_id")
    op.drop_table("free_game_grants")
