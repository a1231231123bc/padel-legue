"""Pictures for game announcements.

Revision ID: 0034_announcement_images
Revises: 0033_user_language
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0034_announcement_images"
down_revision = "0033_user_language"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "announcement_images",
        sa.Column("token", sa.String(32), primary_key=True),
        sa.Column("data", sa.LargeBinary, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )


def downgrade() -> None:
    op.drop_table("announcement_images")
