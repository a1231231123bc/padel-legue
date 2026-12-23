"""A player's own price for one game: a discount.

Revision ID: 0048_player_prices
Revises: 0047_journal
Create Date: 2026-12-23
"""

import sqlalchemy as sa
from alembic import op

revision = "0048_player_prices"
down_revision = "0047_journal"
branch_labels = None
depends_on = None

# Also read by the tests, which build the tables without migrations.
TRIGGER = (
    "CREATE TRIGGER journal_row AFTER INSERT OR UPDATE OR DELETE ON player_prices "
    "FOR EACH ROW EXECUTE FUNCTION journal_row()"
)


def upgrade() -> None:
    op.create_table(
        "player_prices",
        sa.Column(
            "tournament_id", sa.Integer(),
            sa.ForeignKey("tournaments.id", ondelete="CASCADE"), primary_key=True,
        ),
        sa.Column(
            "user_id", sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True,
        ),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("set_by_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.execute(TRIGGER)


def downgrade() -> None:
    op.drop_table("player_prices")
