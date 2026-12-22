"""Tournament accounting and browser login through the Telegram bot.

Revision ID: 0030_accounting
Revises: 0029
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0030_accounting"
down_revision = "0029"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "accounting_entries",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("tournament_id", sa.Integer, nullable=True),
        sa.Column("category", sa.String(16), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("amount", sa.Integer, nullable=False),
        sa.Column("player_id", sa.Integer, nullable=True),
        sa.Column("is_paid", sa.Boolean, nullable=False),
        sa.Column("occurred_on", sa.Date, nullable=False),
        sa.Column("due_on", sa.Date, nullable=True),
        sa.Column("has_receipt", sa.Boolean, nullable=False),
        sa.Column("created_by_id", sa.Integer, nullable=False),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", TS, nullable=True),
        sa.Column("deleted_by_id", sa.Integer, nullable=True),
    )
    op.create_index("ix_accounting_entries_tournament_id", "accounting_entries", ["tournament_id"])
    op.create_index(
        "uq_accounting_fee",
        "accounting_entries",
        ["tournament_id", "player_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'fee' AND deleted_at IS NULL"),
    )
    op.create_table(
        "accounting_books",
        sa.Column("tournament_id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("plan", sa.JSON, nullable=True),
        sa.Column("plan_saved_at", TS, nullable=True),
        sa.Column("reminded_at", TS, nullable=True),
        sa.Column("closed_at", TS, nullable=True),
        sa.Column("closed_by_id", sa.Integer, nullable=True),
    )
    op.create_table(
        "web_sessions",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("browser_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("link_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("code", sa.String(2), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("user_id", sa.Integer, nullable=True),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", TS, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("web_sessions")
    op.drop_table("accounting_books")
    op.drop_table("accounting_entries")
