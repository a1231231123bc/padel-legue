"""Player balance: cash deposits in the accounting journal.

Revision ID: 0037_player_balance
Revises: 0036_site_texts
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0037_player_balance"
down_revision = "0036_site_texts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "accounting_entries",
        sa.Column("from_balance", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.add_column("accounting_entries", sa.Column("request_id", sa.String(36), nullable=True))
    op.create_unique_constraint(
        "uq_accounting_request", "accounting_entries", ["request_id"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_accounting_request", "accounting_entries", type_="unique")
    op.drop_column("accounting_entries", "request_id")
    op.drop_column("accounting_entries", "from_balance")
