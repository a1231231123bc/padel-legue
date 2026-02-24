"""add user role column

Revision ID: 0006
Revises: 0005
Create Date: 2026-02-24
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("role", sa.String(length=20), nullable=False, server_default="organizer"),
    )


def downgrade() -> None:
    op.drop_column("users", "role")
