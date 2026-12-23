"""Two Ziina accounts: which one a payment and a book entry belong to.

Revision ID: 0042_ziina_accounts
Revises: 0041_accounting_changes
Create Date: 2026-12-23
"""

import sqlalchemy as sa
from alembic import op

revision = "0042_ziina_accounts"
down_revision = "0041_accounting_changes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "payments", sa.Column("ziina_account", sa.Integer, nullable=False, server_default="1")
    )
    op.add_column("accounting_entries", sa.Column("ziina_account", sa.Integer, nullable=True))


def downgrade() -> None:
    op.drop_column("accounting_entries", "ziina_account")
    op.drop_column("payments", "ziina_account")
