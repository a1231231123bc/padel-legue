"""Money back to the wallet when a player gives up a paid place.

The organizer sets how many hours before the start leaving stops being free
of charge: ``format_settings.refund_deadline_hours``. Without it the club
default applies, longer for morning games.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.domains.accounting.models import LateLeave
from app.domains.accounting.service import lock_book, price_fils
from app.domains.payments.models.payment import Payment, PaymentStatus
from app.domains.payments.services.balance import (
    cash_fee_to_balance,
    fee_left,
    refund_to_balance,
)
from app.domains.payments.services.free_games import return_free_games
from app.domains.tournaments.timeutil import tournament_start_utc
from app.i18n import Msg
from app.models.tournament import ParticipantStatus, Tournament, TournamentParticipant
from app.models.user import User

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


@dataclass(frozen=True)
class LeaveMoney:
    """What leaving did to the player's money (fils)."""

    credited: int = 0  # returned to the balance
    owed: int = 0  # still to be paid: the place was given up too late
    free_game: bool = False  # the free game used for the fee was given back


def leave_money_text(money: LeaveMoney) -> Msg | None:
    if money.credited:
        return Msg("Взнос {amount} AED зачислен на ваш баланс.", amount=f"{money.credited / 100:.10g}")
    if money.owed:
        return Msg(
            "Срок бесплатной отмены прошёл, взнос {amount} AED остаётся к оплате.",
            amount=f"{money.owed / 100:.10g}",
        )
    if money.free_game:
        return Msg("Бесплатная игра вернулась к вам, её можно использовать снова.")
    return None


async def refund_on_leave(
    db: AsyncSession, tournament: Tournament, user_id: int, now: datetime | None = None,
    *, removed_by: int | None = None, leaving: bool = True,
) -> LeaveMoney:
    """Return the player's fee to their balance, unless it is too late.

    Too late: the fee stays with the club, and is still due if not paid.
    ``removed_by``: an organizer took the player out, so the deadline does not count.
    ``leaving=False``: only a payment made in the app is returned, the place stays.

    Call before removing the participant; the caller commits.
    """
    await lock_book(db, tournament.id)
    status = await db.scalar(
        select(TournamentParticipant.status).where(
            TournamentParticipant.tournament_id == tournament.id,
            TournamentParticipant.user_id == user_id,
        )
    )
    left_late = await db.get(LateLeave, (tournament.id, user_id))
    # Somebody still waiting for a place never got what they paid for, unless
    # they had a place before and gave it up too late.
    has_no_place = status in (ParticipantStatus.waitlisted.value, ParticipantStatus.invited.value)
    if left_late and status != ParticipantStatus.confirmed.value:
        return LeaveMoney()
    until = refund_until(tournament)
    if not removed_by and not has_no_place and until and (now or datetime.now(UTC)) >= until:
        price = price_fils(tournament)
        if not (leaving and price and status == ParticipantStatus.confirmed.value):
            return LeaveMoney()
        # The caller refuses to let players leave a running game and rolls back.
        if not left_late:
            db.add(LateLeave(tournament_id=tournament.id, user_id=user_id))
        await db.flush()
        return LeaveMoney(owed=await fee_left(db, tournament, user_id, price))

    payments = (await db.scalars(
        select(Payment)
        .where(
            Payment.tournament_id == tournament.id,
            Payment.user_id == user_id,
            Payment.status == PaymentStatus.completed,
        )
        .with_for_update()
    )).all()
    credited = returned = 0
    text = f"Refund for leaving tournament #{tournament.id}"
    for payment in payments:
        await refund_to_balance(db, payment, text, removed_by)
        credited += payment.amount
    if leaving:
        if left_late:  # came back, and this time the place is given up properly
            await db.delete(left_late)
        player = await db.get(User, user_id)
        if player:
            credited += await cash_fee_to_balance(
                db, tournament_id=tournament.id, player=player, description=text,
                actor_id=removed_by or user_id,
            )
        returned = await return_free_games(
            db, tournament.id, player_id=user_id, actor_id=removed_by or user_id
        )
    if credited:
        logger.info("Tournament %s: user %s left, %s fils to wallet", tournament.id, user_id, credited)
    return LeaveMoney(credited=credited, free_game=bool(returned))
