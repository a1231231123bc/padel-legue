"""add wallet_amount to payments for partial tournament payments

When user pays part from wallet and part by card, we store the wallet portion
so we can credit it back if the card payment fails or is cancelled.

Revision ID: pay_0005
Revises: pay_0004
Create Date: 2026-02-27

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "pay_0005"
down_revision: str | None = "pay_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "payments",
        sa.Column("wallet_amount", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("payments", "wallet_amount")
