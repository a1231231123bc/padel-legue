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
from app.domains.accounting.service import (
    fee_due,
    fees_left,
    lock_book,
    player_price_fils,
    remove_entry,
    today,
)
from app.domains.payments.models.payment import Payment, PaymentStatus
from app.domains.payments.models.wallet import TransactionType
from app.domains.payments.services.free_games import return_free_games
from app.domains.payments.services.wallet import (
    credit_wallet,
    debit_wallet,
    get_balance,
    get_or_create_wallet,
)
from app.i18n import tr
from app.models.tournament import Tournament, TournamentStatus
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


async def _fee_entries(
    db: AsyncSession, tournament_id: int, user_id: int
) -> list[AccountingEntry]:
    return list((await db.scalars(
        select(AccountingEntry)
        .where(
            AccountingEntry.tournament_id == tournament_id,
            AccountingEntry.player_id == user_id,
            AccountingEntry.kind == EntryKind.fee.value,
            AccountingEntry.deleted_at.is_(None),
        )
        .order_by(AccountingEntry.id)
    )).all())


async def fee_left(db: AsyncSession, tournament: Tournament, user_id: int) -> int:
    """What the player still has to pay for the game."""
    left = (await fees_left(db, tournament)).get(user_id)
    return player_price_fils(tournament, user_id) if left is None else left


async def pay_fee_from_balance(
    db: AsyncSession, *, tournament_id: int, player: User, amount: int, actor_id: int,
    currency: str = "AED",
) -> tuple[Payment, bool]:
    """Take an entry fee (``amount``), or what is left of it, from the balance.

    False: it had been paid before.
    """
    book = await lock_book(db, tournament_id)
    await get_or_create_wallet(db, player.id, for_update=True)
    paid = await _completed_payment(db, tournament_id, player.id)
    fees = await _fee_entries(db, tournament_id, player.id)
    amount = fee_due(amount, (f.amount for f in fees))
    # The price may have been raised after a payment in the app; one without an
    # entry in the books always covers the fee.
    if paid and not (amount and any(f.from_balance or f.ziina_account for f in fees)):
        return paid, False
    if book.closed_at:
        raise BalanceError(tr("Учёт этого турнира закрыт, списать взнос нельзя"))
    # Cancelling returns the fees under the same lock, so none can slip in after it.
    status = await db.scalar(select(Tournament.status).where(Tournament.id == tournament_id))
    if status == TournamentStatus.cancelled:
        raise BalanceError(tr("Игра отменена, платить за неё не нужно"))
    if not amount:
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
    """Return a completed tournament payment (locked by the caller) to the balance.

    What was paid by card stays on the club's Ziina, now as the player's own money.
    """
    assert payment.user_id is not None and payment.tournament_id is not None
    await credit_wallet(
        db, payment.user_id, payment.amount,
        tx_type=TransactionType.tournament_refund_credit,
        reference_type="tournament",
        reference_id=payment.tournament_id,
        description=description,
    )
    payment.status = PaymentStatus.refunded
    payment.refunded_at = datetime.now(UTC)
    for entry in await remove_payment_fees(db, payment, actor_id or payment.user_id):
        if entry.ziina_account:
            db.add(card_deposit(payment, entry.title, entry.amount, payment.user_id))
    await db.flush()


async def remove_payment_fees(
    db: AsyncSession, payment: Payment, actor_id: int
) -> list[AccountingEntry]:
    """Take the fee paid with this payment out of the books: its balance and card parts."""
    assert payment.user_id is not None and payment.tournament_id is not None
    by_card = payment.amount - payment.wallet_amount
    parts = {(True, None, payment.wallet_amount), (False, payment.ziina_account, by_card)}
    removed = []
    for entry in await _fee_entries(db, payment.tournament_id, payment.user_id):
        part = (entry.from_balance, entry.ziina_account, entry.amount)
        if part in parts:
            parts.remove(part)
            remove_entry(db, entry, actor_id)
            removed.append(entry)
    return removed


def card_deposit(payment: Payment, name: str, amount: int, player_id: int) -> AccountingEntry:
    """Card money kept on the player's balance: it lies on Ziina, not in the cash box."""
    return AccountingEntry(
        kind=EntryKind.deposit.value,
        category="other",
        title=name,
        amount=amount,
        player_id=player_id,
        is_paid=True,
        ziina_account=payment.ziina_account,
        occurred_on=today(),
        created_by_id=player_id,
    )


async def cash_fee_to_balance(
    db: AsyncSession, *, tournament_id: int, player: User, description: str, actor_id: int
) -> int:
    """Return a fee handed over in cash: the money stays where it is, in the box or
    at the reception, now as the player's own. Returns the amount. The caller holds the tournament's book.
    """
    total = 0
    for fee in await _fee_entries(db, tournament_id, player.id):
        if fee.from_balance or fee.ziina_account or not fee.amount:
            continue
        remove_entry(db, fee, actor_id)
        db.add(AccountingEntry(
            kind=EntryKind.deposit.value,
            category="other",
            title=player.full_name,
            amount=fee.amount,
            player_id=player.id,
            is_paid=True,
            at_reception=fee.at_reception,
            cash_holder_id=fee.cash_holder_id,
            occurred_on=fee.occurred_on,  # the day the cash came in
            created_by_id=actor_id,
        ))
        total += fee.amount
    if total:
        await credit_wallet(
            db, player.id, total,
            tx_type=TransactionType.tournament_refund_credit,
            reference_type="tournament",
            reference_id=tournament_id,
            description=description,
        )
    return total


async def return_all_fees(
    db: AsyncSession, tournament_id: int, description: str, actor_id: int | None = None
) -> int:
    """The game is off: everything paid for it goes to the players' balances, and
    the free games used for it can be used again.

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
        .where(User.id.in_(
            select(AccountingEntry.player_id).where(
                AccountingEntry.tournament_id == tournament_id,
                AccountingEntry.kind == EntryKind.fee.value,
                AccountingEntry.from_balance.is_(False),
                AccountingEntry.ziina_account.is_(None),
                AccountingEntry.amount > 0,
                AccountingEntry.deleted_at.is_(None),
            )
        ))
        .order_by(User.id)
    )).all()
    for player in players:
        await cash_fee_to_balance(
            db, tournament_id=tournament_id, player=player, description=description,
            actor_id=actor_id or player.id,
        )
    await return_free_games(db, tournament_id, actor_id=actor_id)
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
