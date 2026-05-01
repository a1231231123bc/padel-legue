"""Make the wallet ledger append-only by dropping ``user_wallets.balance``.

Until 2026-05 the wallet kept both a mutable ``balance`` column and the
append-only ``wallet_transactions`` log. The column was just a cache —
and a bug magnet (any write that bypassed the credit/debit helpers
silently desynced it).

This migration:
1. Backfills ``balance_after`` consistency for any drift (defensive).
2. Drops the ``balance`` column from ``user_wallets``.

After this, balance is **derived** from ``SUM(wallet_transactions.amount)``
on every read. The wallet row keeps ``user_id``, ``currency``, and
``updated_at`` to anchor identity and serve as the lock target for
concurrent credit/debit serialization.

Revision ID: 0023
Revises: 0022
Create Date: 2026-05-01
"""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Defensive: bring `balance` in line with SUM(transactions) before dropping
    # — preserves the invariant for any older snapshot/restore, and means the
    # next deploy doesn't see a frozen-stale balance leaking into UI.
    op.execute(
        """
        UPDATE user_wallets uw
        SET balance = COALESCE((
            SELECT SUM(wt.amount)::int
            FROM wallet_transactions wt
            WHERE wt.user_id = uw.user_id
        ), 0)
        """
    )

    op.drop_column("user_wallets", "balance")


def downgrade() -> None:
    op.add_column(
        "user_wallets",
        sa.Column(
            "balance", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
    )
    # Restore from sum on downgrade so behaviour is consistent
    op.execute(
        """
        UPDATE user_wallets uw
        SET balance = COALESCE((
            SELECT SUM(wt.amount)::int
            FROM wallet_transactions wt
            WHERE wt.user_id = uw.user_id
        ), 0)
        """
    )
