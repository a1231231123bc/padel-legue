"""Wallet reconciliation invariants."""

from __future__ import annotations

import pytest

from app.models.wallet import TransactionType, UserWallet, WalletTransaction
from app.routers.wallet import credit_wallet, debit_wallet
from app.services.wallet_reconcile import find_mismatches, summary


@pytest.mark.asyncio
async def test_healthy_wallet_has_no_mismatches(db):
    await credit_wallet(db, user_id=1, amount=500, tx_type=TransactionType.refund)
    await credit_wallet(db, user_id=1, amount=200, tx_type=TransactionType.refund)
    await debit_wallet(db, user_id=1, amount=100, tx_type=TransactionType.booking_debit)
    await db.commit()

    mismatches = await find_mismatches(db)
    assert mismatches == []

    s = await summary(db)
    assert s == {"total_wallets": 1, "mismatches": 0, "abs_diff_total": 0}


@pytest.mark.asyncio
async def test_detects_drift_between_balance_and_transactions(db):
    """Simulate a historical bug: balance column drifted from transactions."""
    wallet = UserWallet(user_id=42, balance=1000, currency="AED")
    db.add(wallet)
    db.add(WalletTransaction(
        user_id=42, amount=300, type=TransactionType.refund,
        balance_after=300,
    ))
    await db.commit()

    mismatches = await find_mismatches(db)
    assert len(mismatches) == 1
    m = mismatches[0]
    assert m.user_id == 42
    assert m.stored_balance == 1000
    assert m.computed_balance == 300
    assert m.diff == 700


@pytest.mark.asyncio
async def test_orphan_wallet_with_no_transactions_is_only_a_mismatch_if_nonzero(db):
    db.add(UserWallet(user_id=7, balance=0))
    db.add(UserWallet(user_id=8, balance=50))
    await db.commit()

    mismatches = {m.user_id for m in await find_mismatches(db)}
    # user 7 has stored=0 and computed=0 → fine
    # user 8 has stored=50 but no transactions → mismatch
    assert mismatches == {8}
