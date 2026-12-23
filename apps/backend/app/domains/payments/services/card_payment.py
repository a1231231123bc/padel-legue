"""One place that decides what a card payment on Ziina means for us.

The webhook, the status poll and a repeated «Оплатить» all end up in
``sync_payment``. The state is always read from Ziina itself, compared with
what we asked for, and applied once under a lock.

Money that can't cover the fee any more (the player has left, the game is
cancelled, the fee is already paid, the balance part was spent meanwhile) is
never lost: the part paid by card goes to the player's balance.

Lock order: accounting book, payment, wallet (as in ``services.balance``).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.accounting.models import AccountingEntry, EntryKind, LateLeave
from app.domains.accounting.service import lock_book, price_fils, today
from app.domains.payments.models.payment import Payment, PaymentStatus
from app.domains.payments.models.wallet import TransactionType
from app.domains.payments.services.balance import card_deposit, fee_left
from app.domains.payments.services.post_payment import edit_tournament_pay_dm_to_paid
from app.domains.payments.services.wallet import (
    credit_wallet,
    debit_wallet,
    get_balance,
    get_or_create_wallet,
)
from app.domains.payments.services.ziina import client_for
from app.i18n import Msg
from app.models.tournament import (
    ParticipantStatus,
    Tournament,
    TournamentParticipant,
    TournamentStatus,
)
from app.models.user import User
from app.repositories.notification import NotificationRepository
from app.services.attendance import confirmation_is_due

logger = logging.getLogger(__name__)

# The only currency of prices, balances and the books. Never taken from a request.
CURRENCY = "AED"

ZIINA_STATUS_MAP: dict[str, PaymentStatus] = {
    "requires_payment_instrument": PaymentStatus.requires_payment,
    "requires_user_action": PaymentStatus.requires_action,
    "pending": PaymentStatus.pending,
    "completed": PaymentStatus.completed,
    "failed": PaymentStatus.failed,
    "canceled": PaymentStatus.cancelled,
}

OPEN_STATUSES = (
    PaymentStatus.created,
    PaymentStatus.requires_payment,
    PaymentStatus.requires_action,
    PaymentStatus.pending,
)

# Ziina has no call that cancels an intent, so each one expires by itself. A new
# one is made a little earlier, to leave the player time to enter the card.
INTENT_LIFETIME = timedelta(minutes=30)
INTENT_REUSE = timedelta(minutes=20)


def card_part(payment: Payment) -> int:
    """What was charged on Ziina: the rest came from the balance."""
    return payment.amount - payment.wallet_amount


def intent_expiry() -> datetime:
    return datetime.now(UTC) + INTENT_LIFETIME


def is_fresh(payment: Payment) -> bool:
    return datetime.now(UTC) - payment.created_at < INTENT_REUSE


async def one_checkout_at_a_time(db: AsyncSession, what: str) -> None:
    """Until commit: a double tap waits here and then finds the first intent."""
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(what, 0))))


async def sync_payment(db: AsyncSession, payment_id: int) -> Payment:
    """Bring our payment up to date with Ziina. Raises ``ZiinaError`` if it can't be asked."""
    payment = await db.get(Payment, payment_id)
    assert payment is not None
    if payment.status in (PaymentStatus.completed, PaymentStatus.refunded):
        return payment
    if payment.ziina_intent_id.startswith("pending"):  # never reached Ziina
        return payment

    intent = await client_for(payment.ziina_account).get_payment_intent(payment.ziina_intent_id)
    raw = intent.get("status", "")
    status = ZIINA_STATUS_MAP.get(raw)
    if status is None:
        logger.warning("Payment %s: unknown Ziina status %r", payment.id, raw)
        return payment

    tournament, closed = None, False
    if status == PaymentStatus.completed and payment.tournament_id is not None:
        tournament = await db.get(Tournament, payment.tournament_id)
        if tournament:
            book = await lock_book(db, tournament.id)
            closed = book.closed_at is not None
            await db.refresh(tournament)
    # Somebody else may have handled it while we were asking Ziina.
    payment = (await db.execute(
        select(Payment).where(Payment.id == payment_id).with_for_update()
        .execution_options(populate_existing=True)
    )).scalar_one()
    if payment.status in (PaymentStatus.completed, PaymentStatus.refunded, status):
        return payment

    if status != PaymentStatus.completed:
        # We gave up on this intent; until it is paid nothing changes.
        if payment.status == PaymentStatus.cancelled:
            return payment
        payment.status = status
        payment.ziina_raw_status = raw
        if status in (PaymentStatus.failed, PaymentStatus.cancelled):
            payment.error_message = (intent.get("latest_error") or {}).get("message")
        if status == PaymentStatus.cancelled and payment.booking_id is not None:
            await db.execute(
                text(
                    "UPDATE bookings SET status = 'cancelled', updated_at = NOW() "
                    "WHERE id = :bid AND status = 'pending'"
                ),
                {"bid": payment.booking_id},
            )
        await db.flush()
        return payment

    paid = (intent.get("amount"), intent.get("currency_code"))
    if paid != (card_part(payment), payment.currency):
        logger.error(
            "Payment %s: Ziina intent %s has %s %s, expected %s %s. Not counted",
            payment.id, payment.ziina_intent_id, *paid, card_part(payment), payment.currency,
        )
        payment.error_message = "Amount or currency differs from the invoice"
        await db.flush()
        return payment

    payment.ziina_raw_status = raw
    payment.fee_amount = intent.get("fee_amount")
    payment.tip_amount = intent.get("tip_amount")
    payment.paid_at = datetime.now(UTC)
    payment.error_message = None

    if payment.booking_id is not None:
        await _complete_booking(db, payment)
        await db.flush()
        return payment

    if tournament and not closed and await _cover_fee(db, payment, tournament):
        payment.status = PaymentStatus.completed
        user_id, tournament_id = payment.user_id, tournament.id
        logger.info("Payment %s covered tournament %s", payment.id, tournament_id)
        # Telegram may be slow: don't make others wait for our locks.
        await db.commit()
        await edit_tournament_pay_dm_to_paid(db, user_id=user_id, tournament_id=tournament_id)
        return payment

    await keep_on_balance(
        db, payment, payment.user_id, TransactionType.tournament_refund_credit,
        "tournament", payment.tournament_id,
    )
    await db.flush()
    return payment


async def _cover_fee(db: AsyncSession, payment: Payment, tournament: Tournament) -> bool:
    """Pay the fee with this payment, if there still is one to pay."""
    assert payment.user_id is not None
    if tournament.status == TournamentStatus.cancelled:
        return False
    place = await db.scalar(
        select(TournamentParticipant)
        .where(
            TournamentParticipant.tournament_id == tournament.id,
            TournamentParticipant.user_id == payment.user_id,
        )
        .execution_options(populate_existing=True)
    )
    has_place = place is not None and place.status in (
        ParticipantStatus.confirmed.value, ParticipantStatus.invited.value,
    )
    # Who left too late still owes the fee.
    if not has_place and not await db.get(LateLeave, (tournament.id, payment.user_id)):
        return False
    due = await fee_left(db, tournament, payment.user_id, price_fils(tournament))
    if due < payment.amount:  # paid another way meanwhile, in full or in part
        return False
    if payment.wallet_amount:
        await get_or_create_wallet(db, payment.user_id, for_update=True)
        if await get_balance(db, payment.user_id) < payment.wallet_amount:
            return False
        await debit_wallet(
            db, payment.user_id, payment.wallet_amount,
            TransactionType.tournament_debit,
            reference_type="tournament",
            reference_id=tournament.id,
            description=f"Partial payment for tournament #{tournament.id}",
        )
        payment.wallet_debited_at = datetime.now(UTC)
    player = await db.get(User, payment.user_id)
    for amount, from_balance in ((payment.wallet_amount, True), (card_part(payment), False)):
        if amount:
            db.add(AccountingEntry(
                kind=EntryKind.fee.value,
                tournament_id=tournament.id,
                category="other",
                title=player.full_name if player else str(payment.user_id),
                amount=amount,
                player_id=payment.user_id,
                is_paid=True,
                from_balance=from_balance,
                ziina_account=None if from_balance else payment.ziina_account,
                occurred_on=today(),
                created_by_id=payment.user_id,
            ))
    if place is not None and place.status == ParticipantStatus.invited.value:
        # Paying is the answer to «a place is free, pay to take it».
        place.status = ParticipantStatus.confirmed.value
        place.waitlisted_at = None
        if confirmation_is_due(tournament):
            place.attendance_confirmed_at = datetime.now(UTC)
    return True


async def _complete_booking(db: AsyncSession, payment: Payment) -> None:
    confirmed = await db.scalar(
        text(
            "UPDATE bookings SET status = 'confirmed', payment_method = 'ziina', "
            "payment_id = :intent_id, updated_at = NOW() "
            "WHERE id = :bid AND status = 'pending' RETURNING id"
        ),
        {"intent_id": payment.ziina_intent_id, "bid": payment.booking_id},
    )
    if confirmed:
        payment.status = PaymentStatus.completed
        logger.info("Booking %s confirmed via payment %s", payment.booking_id, payment.id)
        return
    payer = payment.user_id or await db.scalar(
        text("SELECT organizer_id FROM bookings WHERE id = :bid"), {"bid": payment.booking_id}
    )
    await keep_on_balance(
        db, payment, payer, TransactionType.cancellation_credit, "booking", payment.booking_id
    )


async def keep_on_balance(
    db: AsyncSession, payment: Payment, user_id: int | None,
    tx_type: TransactionType, reference_type: str, reference_id: int | None,
    amount: int | None = None,
) -> None:
    """Card money that pays for nothing (all of it, or ``amount``) becomes the player's balance."""
    if user_id is None:
        logger.error("Payment %s is paid, but nobody is known to return it to", payment.id)
        payment.status = PaymentStatus.completed
        return
    amount = amount or card_part(payment)
    await credit_wallet(
        db, user_id, amount, tx_type,
        reference_type=reference_type,
        reference_id=reference_id,
        description=f"Card payment #{payment.id} was not needed, kept on the balance",
    )
    player = await db.get(User, user_id)
    db.add(card_deposit(payment, player.full_name if player else str(user_id), amount, user_id))
    payment.status = PaymentStatus.refunded
    payment.refunded_at = payment.refunded_at or datetime.now(UTC)
    logger.info("Payment %s: %s fils to the balance of user %s", payment.id, amount, user_id)
    await NotificationRepository(db).create_many(
        user_ids=[user_id],
        type="payment_to_balance",
        title=Msg("Оплата картой зачислена на ваш баланс"),
        body=Msg(
            "{amount} AED на балансе: их можно потратить на следующие игры.",
            amount=f"{amount / 100:.10g}",
        ),
    )


def game_account(tournament: Tournament) -> int:
    """The Ziina account the admin has chosen for the game; the first one by default."""
    return int((tournament.format_settings or {}).get("ziina_account") or 1)
