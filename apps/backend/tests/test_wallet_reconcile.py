"""Wallet ledger reconciliation invariants.

After the append-only migration (0023) the invariant being checked is:
``latest_transaction.balance_after == SUM(transactions.amount)`` for each user.
"""

from __future__ import annotations

import pytest

from app.domains.payments.models.wallet import (
    TransactionType,
    UserWallet,
    WalletTransaction,
)
from app.domains.payments.services.wallet import credit_wallet, debit_wallet
from app.domains.payments.services.wallet_reconcile import find_mismatches, summary


@pytest.mark.asyncio
async def test_healthy_ledger_has_no_mismatches(db):
    await credit_wallet(db, user_id=1, amount=500, tx_type=TransactionType.manual_credit)
    await credit_wallet(db, user_id=1, amount=200, tx_type=TransactionType.manual_credit)
    await debit_wallet(db, user_id=1, amount=100, tx_type=TransactionType.booking_debit)
    await db.commit()

    mismatches = await find_mismatches(db)
    assert mismatches == []

    s = await summary(db)
    assert s["total_wallets"] == 1
    assert s["mismatches"] == 0
    assert s["abs_diff_total"] == 0


@pytest.mark.asyncio
async def test_detects_corrupt_balance_after(db):
    """Insert a hand-crafted ledger row whose balance_after lies — reconcile catches it."""
    db.add(UserWallet(user_id=42))
    db.add(WalletTransaction(
        user_id=42,
        amount=300,
        type=TransactionType.manual_credit,
        balance_after=300,  # honest
    ))
    db.add(WalletTransaction(
        user_id=42,
        amount=200,
        type=TransactionType.manual_credit,
        balance_after=999,  # LIE — should be 500
    ))
    await db.commit()

    mismatches = await find_mismatches(db)
    assert len(mismatches) == 1
    m = mismatches[0]
    assert m.user_id == 42
    assert m.stored_balance == 999
    assert m.computed_balance == 500
    assert m.diff == 499


@pytest.mark.asyncio
async def test_wallet_with_no_transactions_does_not_appear(db):
    """An empty wallet has nothing to reconcile (no last balance_after)."""
    db.add(UserWallet(user_id=7))
    await db.commit()
    assert await find_mismatches(db) == []
