"""Wallet ledger reconciliation.

After the append-only migration (0023) there is no mutable balance column
to drift from the ledger. But ``balance_after`` snapshots stored on each
transaction must form a self-consistent chain — i.e. the latest tx's
``balance_after`` must equal the running ``SUM(amount)`` for that user.

A mismatch indicates one of:
  * Code that inserted a ``WalletTransaction`` outside the ``credit_wallet``/
    ``debit_wallet`` helpers
  * A historical bug from before append-only semantics

The function is intentionally cheap to run on demand — see the
``/api/v1/internal/wallet-reconcile/*`` endpoints.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.payments.models.wallet import UserWallet, WalletTransaction


@dataclass
class WalletMismatch:
    """A user whose stored ``balance_after`` chain disagrees with SUM(amount)."""

    user_id: int
    stored_balance: int   # the most recent balance_after for this user
    computed_balance: int  # SUM(amount) over all transactions for this user

    @property
    def diff(self) -> int:
        return self.stored_balance - self.computed_balance


async def find_mismatches(db: AsyncSession) -> list[WalletMismatch]:
    """Users whose latest transaction's ``balance_after`` ≠ ``SUM(amount)``.

    Healthy state: empty list. Anything in the list is forensic-worthy.
    """
    # Latest balance_after per user (from the transaction with the largest id)
    latest_subq = (
        select(
            WalletTransaction.user_id.label("user_id"),
            func.max(WalletTransaction.id).label("max_id"),
        )
        .group_by(WalletTransaction.user_id)
        .subquery()
    )

    sums_subq = (
        select(
            WalletTransaction.user_id.label("user_id"),
            func.coalesce(func.sum(WalletTransaction.amount), 0).label("computed"),
        )
        .group_by(WalletTransaction.user_id)
        .subquery()
    )

    # Outer-join sums onto latest tx's balance_after
    stmt = (
        select(
            latest_subq.c.user_id.label("user_id"),
            WalletTransaction.balance_after.label("stored"),
            sums_subq.c.computed.label("computed"),
        )
        .join(WalletTransaction, WalletTransaction.id == latest_subq.c.max_id)
        .join(sums_subq, sums_subq.c.user_id == latest_subq.c.user_id)
    )

    rows = (await db.execute(stmt)).mappings().all()
    return [
        WalletMismatch(
            user_id=int(r["user_id"]),
            stored_balance=int(r["stored"]),
            computed_balance=int(r["computed"]),
        )
        for r in rows
        if int(r["stored"]) != int(r["computed"])
    ]


async def summary(db: AsyncSession) -> dict[str, int]:
    total_wallets = (await db.execute(
        select(func.count(UserWallet.id))
    )).scalar_one() or 0

    mismatches = await find_mismatches(db)
    return {
        "total_wallets": int(total_wallets),
        "mismatches": len(mismatches),
        "abs_diff_total": sum(abs(m.diff) for m in mismatches),
    }
