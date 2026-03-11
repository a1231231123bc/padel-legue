"""add community_announcement_message_id to tournaments for editing announcement when participants change

Revision ID: 0018
Revises: 0017
Create Date: 2026-03-12

"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tournaments",
        sa.Column("community_announcement_message_id", sa.BigInteger(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("tournaments", "community_announcement_message_id")
