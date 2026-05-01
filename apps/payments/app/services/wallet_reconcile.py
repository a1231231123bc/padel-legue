"""Wallet reconciliation: cross-check ``user_wallets.balance`` against
``SUM(wallet_transactions.amount)``.

Today the wallet keeps a mutable ``balance`` column and a separate transaction
log. They should always agree. This module provides a read-only audit so we
can:

  1. Detect any historical bugs that desynced them.
  2. Have a green-light signal before migrating to an append-only ledger
     (where balance is *derived* via SUM and the column goes away).

Usage from code:

    from app.services.wallet_reconcile import find_mismatches
    rows = await find_mismatches(db)
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.wallet import UserWallet, WalletTransaction


@dataclass
class WalletMismatch:
    user_id: int
    stored_balance: int
    computed_balance: int

    @property
    def diff(self) -> int:
        return self.stored_balance - self.computed_balance


async def find_mismatches(db: AsyncSession) -> list[WalletMismatch]:
    """Return all wallets where stored balance != sum of transactions.

    Includes wallets where one side is missing rows. Empty result == healthy.
    """
    sums_subq = (
        select(
            WalletTransaction.user_id.label("user_id"),
            func.coalesce(func.sum(WalletTransaction.amount), 0).label("computed"),
        )
        .group_by(WalletTransaction.user_id)
        .subquery()
    )

    # FULL OUTER JOIN catches: wallets with no transactions, transactions
    # without a wallet row.
    stmt = (
        select(
            func.coalesce(UserWallet.user_id, sums_subq.c.user_id).label("user_id"),
            func.coalesce(UserWallet.balance, 0).label("stored"),
            func.coalesce(sums_subq.c.computed, 0).label("computed"),
        )
        .select_from(
            UserWallet.__table__.outerjoin(
                sums_subq, UserWallet.user_id == sums_subq.c.user_id, full=True
            )
        )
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
    """Aggregate health snapshot — what to alert on."""
    total_wallets = (await db.execute(
        select(func.count(UserWallet.id))
    )).scalar_one() or 0

    mismatches = await find_mismatches(db)
    return {
        "total_wallets": int(total_wallets),
        "mismatches": len(mismatches),
        "abs_diff_total": sum(abs(m.diff) for m in mismatches),
    }
