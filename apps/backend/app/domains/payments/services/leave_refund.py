"""Money back to the wallet when a player gives up a paid place.

The organizer sets how many hours before the start leaving stops being free
of charge: ``format_settings.refund_deadline_hours``. Without it the club
default applies, longer for morning games.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.domains.payments.models.payment import Payment, PaymentStatus
from app.domains.payments.models.wallet import TransactionType
from app.domains.payments.services.wallet import credit_wallet
from app.domains.tournaments.timeutil import tournament_start_utc
from app.models.tournament import ParticipantStatus, Tournament, TournamentParticipant

logger = logging.getLogger(__name__)


def refund_deadline_hours(tournament: Tournament) -> int:
    hours = (tournament.format_settings or {}).get("refund_deadline_hours")
    if hours is not None:
        return int(hours)
    morning = settings.refund_deadline_morning_hours
    if morning is not None and (tournament.start_time or "99") < "12":
        return morning
    return settings.refund_deadline_hours


def refund_until(tournament: Tournament) -> datetime | None:
    """Leaving from this moment on is not refunded. None: the start is unknown."""
    start = tournament_start_utc(tournament.date, tournament.start_time)
    return start - timedelta(hours=refund_deadline_hours(tournament)) if start else None


async def refund_on_leave(
    db: AsyncSession, tournament: Tournament, user_id: int, now: datetime | None = None
) -> int:
    """Credit the player's payment to their wallet, unless it is too late.

    Call before removing the participant. Returns the credited amount in fils;
    the caller commits.
    """
    status = await db.scalar(
        select(TournamentParticipant.status).where(
            TournamentParticipant.tournament_id == tournament.id,
            TournamentParticipant.user_id == user_id,
        )
    )
    # Somebody still waiting for a place never got what they paid for.
    has_no_place = status in (ParticipantStatus.waitlisted.value, ParticipantStatus.invited.value)
    until = refund_until(tournament)
    if not has_no_place and until and (now or datetime.now(UTC)) >= until:
        return 0

    payments = (await db.scalars(
        select(Payment)
        .where(
            Payment.tournament_id == tournament.id,
            Payment.user_id == user_id,
            Payment.status == PaymentStatus.completed,
        )
        .with_for_update()
    )).all()
    credited = 0
    for payment in payments:
        await credit_wallet(
            db, user_id, payment.amount,
            tx_type=TransactionType.tournament_refund_credit,
            reference_type="tournament",
            reference_id=tournament.id,
            description=f"Refund for leaving tournament #{tournament.id}",
        )
        payment.status = PaymentStatus.refunded
        payment.refunded_at = datetime.now(UTC)
        credited += payment.amount
    await db.flush()
    if credited:
        logger.info("Tournament %s: user %s left, %s fils to wallet", tournament.id, user_id, credited)
    return credited
