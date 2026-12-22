"""users.language: language of the bot's messages ('ru' | 'en').

Revision ID: 0033_user_language
Revises: 0032_assistant
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0033_user_language"
down_revision = "0032_assistant"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("language", sa.String(2), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "language")
