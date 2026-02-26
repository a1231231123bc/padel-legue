"""add maps url to courts

Revision ID: 0012
Revises: 0011
Create Date: 2026-02-26
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("courts", sa.Column("maps_url", sa.String(length=512), nullable=True))


def downgrade() -> None:
    op.drop_column("courts", "maps_url")

