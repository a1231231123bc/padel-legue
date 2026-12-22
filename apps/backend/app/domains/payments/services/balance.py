"""The player's balance and the common cash box, moved together.

A player hands the club cash in advance: it goes into the cash box and onto
the player's balance (the wallet). It is still the player's money, so it is not
income. It becomes income when an entry fee is taken from the balance, and
then nothing enters the cash box a second time.

Lock order: accounting book, payment, wallet. The caller commits.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.accounting.models import AccountingEntry, EntryKind
from app.domains.accounting.service import lock_book, today
from app.domains.payments.models.payment import Payment, PaymentStatus
from app.domains.payments.models.wallet import TransactionType
from app.domains.payments.services.wallet import (
    credit_wallet,
    debit_wallet,
    get_balance,
    get_or_create_wallet,
)
from app.i18n import tr
from app.models.user import User


class BalanceError(Exception):
    """The money can't be moved; the text is for the person who tried."""


async def _completed_payment(db: AsyncSession, tournament_id: int, user_id: int) -> Payment | None:
    return await db.scalar(
        select(Payment)
        .where(
            Payment.tournament_id == tournament_id,
            Payment.user_id == user_id,
            Payment.status == PaymentStatus.completed,
        )
        .limit(1)
    )


async def _fee_entry(db: AsyncSession, tournament_id: int, user_id: int) -> AccountingEntry | None:
    return await db.scalar(
        select(AccountingEntry).where(
            AccountingEntry.tournament_id == tournament_id,
            AccountingEntry.player_id == user_id,
            AccountingEntry.kind == EntryKind.fee.value,
            AccountingEntry.deleted_at.is_(None),
        )
    )


async def fee_is_settled(db: AsyncSession, tournament_id: int, user_id: int) -> bool:
    """Paid in any way, or waived."""
    return (
        await _completed_payment(db, tournament_id, user_id) is not None
        or await _fee_entry(db, tournament_id, user_id) is not None
    )


async def pay_fee_from_balance(
    db: AsyncSession, *, tournament_id: int, player: User, amount: int, actor_id: int,
    currency: str = "AED",
) -> tuple[Payment, bool]:
    """Take an entry fee from the balance. False: it had been paid before."""
    book = await lock_book(db, tournament_id)
    await get_or_create_wallet(db, player.id, for_update=True)
    paid = await _completed_payment(db, tournament_id, player.id)
    if paid:
        return paid, False
    if book.closed_at:
        raise BalanceError(tr("Учёт этого турнира закрыт, списать взнос нельзя"))
    if await _fee_entry(db, tournament_id, player.id):
        raise BalanceError(tr("Взнос этого игрока уже отмечен"))
    if await get_balance(db, player.id) < amount:
        raise BalanceError(tr("На балансе не хватает денег"))
    await debit_wallet(
        db, player.id, amount,
        tx_type=TransactionType.tournament_debit,
        reference_type="tournament",
        reference_id=tournament_id,
        description=f"Payment for tournament #{tournament_id}",
    )
    payment = Payment(
        tournament_id=tournament_id,
        user_id=player.id,
        ziina_intent_id=f"wallet-tournament-{tournament_id}-{player.id}-{uuid4().hex[:8]}",
        amount=amount,
        wallet_amount=amount,
        currency=currency,
        status=PaymentStatus.completed,
        paid_at=datetime.now(UTC),
    )
    db.add(payment)
    db.add(AccountingEntry(
        kind=EntryKind.fee.value,
        tournament_id=tournament_id,
        category="other",
        title=player.full_name,
        amount=amount,
        player_id=player.id,
        is_paid=True,
        from_balance=True,
        occurred_on=today(),
        created_by_id=actor_id,
    ))
    await db.flush()
    return payment, True


async def refund_to_balance(
    db: AsyncSession, payment: Payment, description: str, actor_id: int | None = None
) -> None:
    """Return a completed tournament payment (locked by the caller) to the balance."""
    assert payment.user_id is not None and payment.tournament_id is not None
    await credit_wallet(
        db, payment.user_id, payment.amount,
        tx_type=TransactionType.tournament_refund_credit,
        reference_type="tournament",
        reference_id=payment.tournament_id,
        description=description,
    )
    now = datetime.now(UTC)
    payment.status = PaymentStatus.refunded
    payment.refunded_at = now
    entry = await _fee_entry(db, payment.tournament_id, payment.user_id)
    if entry and entry.from_balance:
        entry.deleted_at = now
        entry.deleted_by_id = actor_id or payment.user_id
    await db.flush()


async def cash_fee_to_balance(
    db: AsyncSession, *, tournament_id: int, player: User, description: str, actor_id: int
) -> int:
    """Return a fee handed over in cash: the money stays in the box, now as the
    player's own. Returns the amount. The caller holds the tournament's book.
    """
    fee = await _fee_entry(db, tournament_id, player.id)
    if fee is None or fee.from_balance or not fee.amount:
        return 0
    fee.deleted_at = datetime.now(UTC)
    fee.deleted_by_id = actor_id
    db.add(AccountingEntry(
        kind=EntryKind.deposit.value,
        category="other",
        title=player.full_name,
        amount=fee.amount,
        player_id=player.id,
        is_paid=True,
        occurred_on=fee.occurred_on,  # the day the cash came in
        created_by_id=actor_id,
    ))
    await credit_wallet(
        db, player.id, fee.amount,
        tx_type=TransactionType.tournament_refund_credit,
        reference_type="tournament",
        reference_id=tournament_id,
        description=description,
    )
    return fee.amount


async def return_all_fees(
    db: AsyncSession, tournament_id: int, description: str, actor_id: int | None = None
) -> int:
    """The game is off: everything paid for it goes to the players' balances.

    Returns how many payments were returned; the caller commits.
    """
    await lock_book(db, tournament_id)
    payments = (await db.scalars(
        select(Payment)
        .where(
            Payment.tournament_id == tournament_id,
            Payment.status == PaymentStatus.completed,
            Payment.user_id.is_not(None),
        )
        .order_by(Payment.id)
        .with_for_update()
    )).all()
    for payment in payments:
        await refund_to_balance(db, payment, description, actor_id)
    players = (await db.scalars(
        select(User)
        .join(AccountingEntry, AccountingEntry.player_id == User.id)
        .where(
            AccountingEntry.tournament_id == tournament_id,
            AccountingEntry.kind == EntryKind.fee.value,
            AccountingEntry.from_balance.is_(False),
            AccountingEntry.amount > 0,
            AccountingEntry.deleted_at.is_(None),
        )
        .order_by(User.id)
    )).all()
    for player in players:
        await cash_fee_to_balance(
            db, tournament_id=tournament_id, player=player, description=description,
            actor_id=actor_id or player.id,
        )
    return len(payments) + len(players)


async def move_cash(
    db: AsyncSession, *, player: User, amount: int, incoming: bool, actor_id: int, request_id: str
) -> tuple[int, bool]:
    """Cash handed over by a player (or back to them). Returns the new balance.

    The same ``request_id`` twice (a double tap, a retry) moves money once; the
    second value is then False.
    """
    await get_or_create_wallet(db, player.id, for_update=True)
    known = await db.scalar(select(AccountingEntry).where(AccountingEntry.request_id == request_id))
    balance = await get_balance(db, player.id)
    if known:
        return balance, False
    if not incoming and balance < amount:
        raise BalanceError(tr("На балансе не хватает денег"))
    entry = AccountingEntry(
        kind=(EntryKind.deposit if incoming else EntryKind.payout).value,
        category="other",
        title=player.full_name,
        amount=amount,
        player_id=player.id,
        is_paid=True,
        occurred_on=today(),
        created_by_id=actor_id,
        request_id=request_id,
    )
    db.add(entry)
    await db.flush()
    move = credit_wallet if incoming else debit_wallet
    tx = await move(
        db, player.id, amount,
        tx_type=TransactionType.manual_credit if incoming else TransactionType.manual_debit,
        reference_type="accounting",
        reference_id=entry.id,
    )
    return tx.balance_after, True
