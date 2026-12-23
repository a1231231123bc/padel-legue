"""Post-payment side-effects.

Previously the payments service made an HTTP call to backend's
``/api/v1/internal/edit-tournament-pay-dm`` to update the user's DM after
payment completed. With the merge into a single process this is just a
function call inside the same DB session.
"""

from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.i18n import lang_of
from app.repositories.court import CourtRepository
from app.repositories.tournament import TournamentRepository
from app.repositories.user import UserRepository
from app.services.telegram_notifications import edit_pay_dm_to_paid, send_paid_dm

logger = logging.getLogger(__name__)


async def edit_tournament_pay_dm_to_paid(
    db: AsyncSession, *, user_id: int, tournament_id: int, or_send: bool = True
) -> None:
    """Edit the pay-or-decline DM to "paid" state, or fall back to a fresh DM.

    Used after a tournament payment succeeds (webhook or status poll).
    Best-effort: any failure is logged but does not raise.
    """
    try:
        tournament_repo = TournamentRepository(db)
        user_repo = UserRepository(db)
        court_repo = CourtRepository(db)

        tournament = await tournament_repo.get(tournament_id)
        if not tournament:
            return

        participant = next(
            (p for p in tournament.participants if p.user_id == user_id), None
        )
        if not participant:
            return

        user = await user_repo.get_by_id(user_id)
        if not user or not user.telegram_id:
            return

        court = await court_repo.get_by_name(tournament.venue_name or "")
        venue_maps_url = court.maps_url if court else None

        if participant.pay_dm_message_id:
            await edit_pay_dm_to_paid(
                chat_id=user.telegram_id,
                message_id=participant.pay_dm_message_id,
                tournament_title=tournament.title,
                date=tournament.date,
                start_time=tournament.start_time or "",
                venue_name=tournament.venue_name,
                venue_maps_url=venue_maps_url,
                entry_code=tournament.entry_code,
                lang=lang_of(user),
            )
            return

        if not or_send:
            return
        # Fallback: joined via app, no DM to edit — send a fresh paid DM.
        await send_paid_dm(
            chat_id=user.telegram_id,
            tournament_title=tournament.title,
            date=tournament.date,
            start_time=tournament.start_time or "",
            venue_name=tournament.venue_name,
            venue_maps_url=venue_maps_url,
            entry_code=tournament.entry_code,
            lang=lang_of(user),
        )
    except Exception:  # noqa: BLE001
        logger.exception(
            "edit_tournament_pay_dm_to_paid failed for user=%s tournament=%s",
            user_id, tournament_id,
        )
