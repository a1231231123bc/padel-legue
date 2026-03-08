"""add wallet_debited_at for deferred wallet debit on success

Partial tournament payments: wallet is debited only on successful card payment,
not upfront. This column marks when we debited; refund on fail/cancel only if set.

Backfill: in-flight tournament payments with wallet_amount > 0 were debited
by the old flow — set wallet_debited_at so we can refund them if they fail.

Revision ID: pay_0006
Revises: pay_0005
Create Date: 2026-02-27

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "pay_0006"
down_revision: str | None = "pay_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "payments",
        sa.Column("wallet_debited_at", sa.DateTime(timezone=True), nullable=True),
    )
    # In-flight tournament payments with wallet_amount > 0 were debited upfront
    op.execute("""
        UPDATE payments
        SET wallet_debited_at = created_at
        WHERE tournament_id IS NOT NULL
          AND wallet_amount > 0
          AND status NOT IN ('completed', 'failed', 'cancelled', 'refunded')
    """)


def downgrade() -> None:
    op.drop_column("payments", "wallet_debited_at")
