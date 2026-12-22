"""Texts the admins edit in the app (club rules).

Revision ID: 0036_site_texts
Revises: 0034_announcement_images
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0036_site_texts"
down_revision = "0034_announcement_images"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "site_texts",
        sa.Column("key", sa.String(32), primary_key=True),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )


def downgrade() -> None:
    op.drop_table("site_texts")
