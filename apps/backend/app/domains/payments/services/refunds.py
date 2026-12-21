"""Tournament refunds to the in-app wallet.

Single place that turns a completed tournament payment back into wallet
credit. Called from the tournament roster operations (leave, kick, decline,
cancel) inside *their* transaction, so the roster change and the refund
either both happen or neither does.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.payments.models.payment import Payment, PaymentStatus
from app.domains.payments.models.wallet import TransactionType
from app.domains.payments.services.wallet import credit_wallet

logger = logging.getLogger(__name__)

#: Payments that still point at a live Ziina checkout page.
OPEN_STATUSES = (
    PaymentStatus.created,
    PaymentStatus.requires_payment,
    PaymentStatus.requires_action,
    PaymentStatus.pending,
)


async def refund_participant_to_wallet(
    db: AsyncSession,
    *,
    tournament_id: int,
    user_id: int,
    description: str,
) -> int:
    """Credit every completed payment of ``user_id`` for the tournament back
    to their wallet and mark it refunded. Returns the credited amount in
    minor units (0 when there was nothing to refund). Does not commit.

    Idempotent: a refunded payment is no longer ``completed``, so a second
    call finds nothing. The payment rows are locked for the transaction.
    """
    payments = (
        await db.execute(
            select(Payment)
            .where(
                Payment.tournament_id == tournament_id,
                Payment.user_id == user_id,
                Payment.status == PaymentStatus.completed,
            )
            .with_for_update()
        )
    ).scalars().all()

    credited = 0
    for payment in payments:
        if payment.amount > 0:
            await credit_wallet(
                db,
                user_id,
                payment.amount,
                tx_type=TransactionType.tournament_refund_credit,
                reference_type="tournament",
                reference_id=tournament_id,
                description=description,
            )
            credited += payment.amount
        payment.status = PaymentStatus.refunded
        payment.refunded_at = datetime.now(UTC)

    # Abandon checkouts that were opened but never paid, so a late card
    # payment for a seat the player no longer holds is not silently accepted
    # as "paid" (the webhook refunds it to the wallet instead).
    open_payments = (
        await db.execute(
            select(Payment)
            .where(
                Payment.tournament_id == tournament_id,
                Payment.user_id == user_id,
                Payment.status.in_(OPEN_STATUSES),
            )
            .with_for_update()
        )
    ).scalars().all()
    for payment in open_payments:
        payment.status = PaymentStatus.cancelled

    if credited:
        await db.flush()
        logger.info(
            "Tournament %s: refunded %s minor units to wallet of user %s",
            tournament_id, credited, user_id,
        )
    return credited


async def refund_tournament_to_wallets(db: AsyncSession, tournament_id: int) -> int:
    """Refund every completed payment of a tournament (tournament cancelled).

    Returns the number of refunded payments. Does not commit.
    """
    payments = (
        await db.execute(
            select(Payment)
            .where(
                Payment.tournament_id == tournament_id,
                Payment.status == PaymentStatus.completed,
            )
            .with_for_update()
        )
    ).scalars().all()

    refunded = 0
    for payment in payments:
        if not payment.user_id:
            continue
        if payment.amount > 0:
            await credit_wallet(
                db,
                payment.user_id,
                payment.amount,
                tx_type=TransactionType.tournament_refund_credit,
                reference_type="tournament",
                reference_id=tournament_id,
                description=f"Турнир отменён — возврат за турнир #{tournament_id}",
            )
        payment.status = PaymentStatus.refunded
        payment.refunded_at = datetime.now(UTC)
        refunded += 1

    # Open checkouts of a cancelled tournament must not be payable any more.
    open_payments = (
        await db.execute(
            select(Payment)
            .where(
                Payment.tournament_id == tournament_id,
                Payment.status.in_(OPEN_STATUSES),
            )
            .with_for_update()
        )
    ).scalars().all()
    for payment in open_payments:
        payment.status = PaymentStatus.cancelled

    await db.flush()
    return refunded


async def refund_unseated_payments(
    db: AsyncSession,
    *,
    tournament_id: int,
    seated_user_ids: set[int],
) -> int:
    """Tournament is starting: refund everybody who paid but does not hold a
    confirmed seat. Returns the number of refunded players. Does not commit.
    """
    user_ids = (
        await db.execute(
            select(Payment.user_id)
            .where(
                Payment.tournament_id == tournament_id,
                Payment.status == PaymentStatus.completed,
                Payment.user_id.is_not(None),
            )
            .distinct()
        )
    ).scalars().all()
    refunded = 0
    for user_id in user_ids:
        if user_id in seated_user_ids:
            continue
        credited = await refund_participant_to_wallet(
            db,
            tournament_id=tournament_id,
            user_id=user_id,
            description="Возврат: турнир начался без вас",
        )
        if credited:
            refunded += 1
    return refunded
