"""users.god_mode: an admin's switch between admin and regular player.

On for everybody, so nothing changes until an admin turns it off.

Revision ID: 0039_god_mode
Revises: 0038_level_from_rating
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0039_god_mode"
down_revision = "0038_level_from_rating"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("god_mode", sa.Boolean(), nullable=False, server_default=sa.true()),
    )


def downgrade() -> None:
    op.drop_column("users", "god_mode")
