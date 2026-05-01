"""Wallet concurrency tests.

Pre-fix, ``credit_wallet`` and ``debit_wallet`` read the wallet row without
locking. Two concurrent debits on the same user could each observe balance
N, both write N - amount, losing one debit. The ``with_for_update()``
serializes them.
"""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import select

from app.models.wallet import TransactionType, UserWallet
from app.routers.wallet import credit_wallet, debit_wallet, get_or_create_wallet


@pytest.mark.asyncio
async def test_credit_persists_balance(db):
    await credit_wallet(
        db, user_id=1, amount=10_000, tx_type=TransactionType.refund
    )
    await db.commit()
    wallet = (await db.execute(
        select(UserWallet).where(UserWallet.user_id == 1)
    )).scalar_one()
    assert wallet.balance == 10_000


@pytest.mark.asyncio
async def test_debit_below_zero_raises(db):
    await credit_wallet(db, user_id=1, amount=100, tx_type=TransactionType.refund)
    await db.commit()
    with pytest.raises(ValueError, match="Insufficient"):
        await debit_wallet(
            db, user_id=1, amount=1_000, tx_type=TransactionType.booking_debit
        )


async def _seed_wallet(session_factory, user_id: int, balance: int) -> None:
    async with session_factory() as s:
        await credit_wallet(
            s, user_id=user_id, amount=balance, tx_type=TransactionType.refund
        )
        await s.commit()


async def _try_debit(session_factory, user_id: int, amount: int) -> str:
    async with session_factory() as s:
        try:
            await debit_wallet(
                s, user_id=user_id, amount=amount,
                tx_type=TransactionType.booking_debit,
            )
            await s.commit()
            return "ok"
        except ValueError:
            await s.rollback()
            return "insufficient"
        except Exception as exc:  # noqa: BLE001
            await s.rollback()
            return f"error:{type(exc).__name__}"


@pytest.mark.asyncio
async def test_no_double_spend_under_concurrent_debits(session_factory):
    """Pre-fix this test would let final balance go below zero or
    inconsistently track transactions. With the lock, exactly one of the
    debits should succeed and final balance == 0."""
    user_id = 42
    await _seed_wallet(session_factory, user_id, balance=5_000)

    # Two concurrent attempts to debit the full balance
    results = await asyncio.gather(
        _try_debit(session_factory, user_id, 5_000),
        _try_debit(session_factory, user_id, 5_000),
    )

    successes = [r for r in results if r == "ok"]
    failures = [r for r in results if r == "insufficient"]
    assert len(successes) == 1, f"expected exactly 1 success, got {results}"
    assert len(failures) == 1

    # Final balance is exactly 0, never negative
    async with session_factory() as s:
        wallet = await get_or_create_wallet(s, user_id)
        assert wallet.balance == 0


@pytest.mark.asyncio
async def test_concurrent_credits_sum_correctly(session_factory):
    """20 parallel credits of 100 fils → balance == 2000 fils.
    Pre-fix lost-update bug would make this < 2000."""
    user_id = 99

    async def _credit():
        async with session_factory() as s:
            await credit_wallet(
                s, user_id=user_id, amount=100, tx_type=TransactionType.refund
            )
            await s.commit()

    await asyncio.gather(*[_credit() for _ in range(20)])

    async with session_factory() as s:
        wallet = await get_or_create_wallet(s, user_id)
        assert wallet.balance == 2_000
