"""Wallet operations — append-only ledger.

Since migration 0023 (2026-05) the wallet has no mutable balance column.
Balance is derived from ``SUM(wallet_transactions.amount)`` for the user.

Concurrency: credit and debit lock the ``user_wallets`` row via
``SELECT ... FOR UPDATE`` *before* computing the current balance and
inserting a new transaction row. This is the only serialization point a
user's wallet has, and it's enough — two parallel debits on the same user
will run sequentially, so we can never spend money we no longer have.

This is the *only* place where ``WalletTransaction`` rows are produced.
Other domains (tournaments, bookings) call ``credit_wallet`` /
``debit_wallet`` here.
"""

from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.payments.models.wallet import (
    TransactionType,
    UserWallet,
    WalletTransaction,
)

logger = logging.getLogger(__name__)


async def _ensure_wallet_locked(db: AsyncSession, user_id: int) -> UserWallet:
    """Insert wallet row if missing, then lock it. Held until commit.

    Concurrency-safe: when many tasks call this for a brand-new user at
    once, they would all SELECT-miss and race to INSERT, causing 19/20
    UniqueViolations. Instead we ``INSERT ... ON CONFLICT DO NOTHING``
    first — exactly one row is created, the rest are no-ops — and then
    take the row-level lock with a single ``SELECT FOR UPDATE``.
    """
    # Idempotent insert. If row exists, this is a no-op.
    await db.execute(
        pg_insert(UserWallet)
        .values(user_id=user_id)
        .on_conflict_do_nothing(index_elements=[UserWallet.user_id])
    )
    # Now the row definitely exists; lock it.
    return (await db.execute(
        select(UserWallet).where(UserWallet.user_id == user_id).with_for_update()
    )).scalar_one()


async def get_balance(db: AsyncSession, user_id: int) -> int:
    """Compute current balance from the ledger. Read-only, no lock."""
    result = await db.execute(
        select(func.coalesce(func.sum(WalletTransaction.amount), 0)).where(
            WalletTransaction.user_id == user_id
        )
    )
    return int(result.scalar_one())


async def get_or_create_wallet(
    db: AsyncSession, user_id: int, *, for_update: bool = False
) -> UserWallet:
    """Get the wallet identity row for a user, creating it if missing.

    ``for_update=True`` locks the row for the rest of the transaction —
    callers that intend to mutate the ledger must use this.
    """
    if for_update:
        return await _ensure_wallet_locked(db, user_id)

    wallet = (await db.execute(
        select(UserWallet).where(UserWallet.user_id == user_id)
    )).scalar_one_or_none()
    if wallet is not None:
        return wallet
    wallet = UserWallet(user_id=user_id)
    db.add(wallet)
    await db.flush()
    return wallet


async def credit_wallet(
    db: AsyncSession,
    user_id: int,
    amount: int,
    tx_type: TransactionType,
    reference_type: str | None = None,
    reference_id: int | None = None,
    description: str | None = None,
) -> WalletTransaction:
    """Append a positive ledger entry. Caller controls the transaction."""
    if amount <= 0:
        raise ValueError(f"credit amount must be positive, got {amount}")

    await _ensure_wallet_locked(db, user_id)
    new_balance = await get_balance(db, user_id) + amount

    tx = WalletTransaction(
        user_id=user_id,
        amount=amount,
        type=tx_type,
        reference_type=reference_type,
        reference_id=reference_id,
        description=description,
        balance_after=new_balance,
    )
    db.add(tx)
    await db.flush()

    logger.info(
        "Wallet credit: user=%s amount=%s type=%s balance=%s",
        user_id, amount, tx_type, new_balance,
    )
    return tx


async def debit_wallet(
    db: AsyncSession,
    user_id: int,
    amount: int,
    tx_type: TransactionType,
    reference_type: str | None = None,
    reference_id: int | None = None,
    description: str | None = None,
) -> WalletTransaction:
    """Append a negative ledger entry. Raises ``ValueError`` if balance is short."""
    if amount <= 0:
        raise ValueError(f"debit amount must be positive, got {amount}")

    await _ensure_wallet_locked(db, user_id)
    current = await get_balance(db, user_id)
    if current < amount:
        raise ValueError(f"Insufficient balance: {current} < {amount}")

    new_balance = current - amount
    tx = WalletTransaction(
        user_id=user_id,
        amount=-amount,
        type=tx_type,
        reference_type=reference_type,
        reference_id=reference_id,
        description=description,
        balance_after=new_balance,
    )
    db.add(tx)
    await db.flush()

    logger.info(
        "Wallet debit: user=%s amount=%s type=%s balance=%s",
        user_id, amount, tx_type, new_balance,
    )
    return tx


def format_balance(amount_fils: int, currency: str) -> str:
    return f"{amount_fils / 100:.2f} {currency}"
