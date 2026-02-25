"""add user level

Revision ID: 0009
Revises: 0008
Create Date: 2026-02-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("level", sa.String(length=4), nullable=False, server_default="C"),
    )


def downgrade() -> None:
    op.drop_column("users", "level")
