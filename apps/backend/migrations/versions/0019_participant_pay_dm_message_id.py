"""add pay_dm_message_id to tournament_participants for editing pay DM after payment

Revision ID: 0019
Revises: 0018
Create Date: 2026-03-12

"""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tournament_participants",
        sa.Column("pay_dm_message_id", sa.BigInteger(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("tournament_participants", "pay_dm_message_id")
