"""users.gender for mixed-pairs tournaments.

Nullable, no default: existing users simply have it unset. Only
tournaments with ``format_settings.mixed_pairs = true`` read it.

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-21
"""

import sqlalchemy as sa
from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("gender", sa.String(length=8), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "gender")
