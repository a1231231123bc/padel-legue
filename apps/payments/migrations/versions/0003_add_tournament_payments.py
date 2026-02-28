"""add tournament payments support

Revision ID: pay_0003
Revises: pay_0002
Create Date: 2026-02-28
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "pay_0003"
down_revision: str | None = "pay_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("payments", "booking_id", nullable=True)
    op.add_column("payments", sa.Column("tournament_id", sa.Integer(), nullable=True))
    op.add_column("payments", sa.Column("user_id", sa.Integer(), nullable=True))
    op.create_index("ix_payments_tournament_id", "payments", ["tournament_id"])
    op.create_index("ix_payments_user_id", "payments", ["user_id"])

    op.execute("ALTER TYPE transactiontype ADD VALUE IF NOT EXISTS 'tournament_debit'")
    op.execute("ALTER TYPE transactiontype ADD VALUE IF NOT EXISTS 'tournament_refund_credit'")


def downgrade() -> None:
    op.drop_index("ix_payments_user_id", table_name="payments")
    op.drop_index("ix_payments_tournament_id", table_name="payments")
    op.drop_column("payments", "user_id")
    op.drop_column("payments", "tournament_id")
    op.alter_column("payments", "booking_id", nullable=False)
