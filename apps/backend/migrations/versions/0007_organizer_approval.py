"""add organizer approval and user role default

Revision ID: 0007
Revises: 0006
Create Date: 2026-02-24
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("organizer_approved", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute(
        """
        UPDATE users
        SET organizer_approved = TRUE
        WHERE role IN ('organizer', 'admin', 'superadmin')
        """
    )
    op.alter_column("users", "role", server_default="user")


def downgrade() -> None:
    op.alter_column("users", "role", server_default="organizer")
    op.drop_column("users", "organizer_approved")
