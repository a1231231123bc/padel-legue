"""Add composite indexes to speed up tournament_checkout lookups.

Revision ID: pay_0007
Revises: pay_0006
Create Date: 2026-05-01

`tournament_checkout` filters payments by (tournament_id, user_id, status).
Without an index this is a seq-scan that gets worse as the table grows.

Also add an index for refund flows that scan completed payments by tournament.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "pay_0007"
down_revision: str | None = "pay_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_payments_tournament_user_status",
        "payments",
        ["tournament_id", "user_id", "status"],
    )
    op.create_index(
        "ix_payments_user_id",
        "payments",
        ["user_id"],
    )
    op.create_index(
        "ix_wallet_transactions_user_created",
        "wallet_transactions",
        ["user_id", "created_at"],
    )
    op.create_index(
        "ix_wallet_transactions_reference",
        "wallet_transactions",
        ["reference_type", "reference_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_wallet_transactions_reference", table_name="wallet_transactions")
    op.drop_index("ix_wallet_transactions_user_created", table_name="wallet_transactions")
    op.drop_index("ix_payments_user_id", table_name="payments")
    op.drop_index("ix_payments_tournament_user_status", table_name="payments")
