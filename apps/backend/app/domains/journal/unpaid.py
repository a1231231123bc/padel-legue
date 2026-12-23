"""Who had not paid when a game began and when it ended.

Payments get into the journal by themselves; that somebody has NOT paid is an
absence, so it is written down at two moments of every paid game.
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.accounting import service as svc
from app.domains.journal.models import JournalEvent
from app.domains.journal.record import make_event
from app.models.tournament import Tournament, TournamentParticipant, TournamentStatus

START, END = "start", "end"


def _stage(tournament: Tournament) -> str | None:
    day = svc.tournament_day(tournament)
    if day is None:
        return None
    if tournament.status == TournamentStatus.completed:
        return END
    if tournament.status == TournamentStatus.active:
        return START
    # Played without pressing «Start» in the app.
    return END if day < svc.today() else None


async def record_unpaid(db: AsyncSession) -> int:
    """Once per game and stage. Older games are not looked at: it is about the moment."""
    since = (svc.today() - timedelta(days=2)).isoformat()
    games = (await db.scalars(
        select(Tournament)
        .where(
            Tournament.status.in_(
                (TournamentStatus.registration, TournamentStatus.active, TournamentStatus.completed)
            ),
            Tournament.date >= since,
        )
        .options(selectinload(Tournament.participants).selectinload(TournamentParticipant.user))
        .order_by(Tournament.id)
    )).all()
    written = 0
    for game in games:
        stage, price = _stage(game), svc.price_fils(game)
        if stage is None or not price:
            continue
        if await db.scalar(
            select(JournalEvent.id).where(
                JournalEvent.subject == "unpaid", JournalEvent.row_id == str(game.id),
                JournalEvent.action == stage,
            ).limit(1)
        ):
            continue
        late = (await svc.late_leavers(db, game.id)).get(game.id, [])
        players = svc.owing(game, late)
        if not players:
            continue
        totals = svc.summarize(await svc.load_entries(db, game.id), game, late)
        event = make_event("unpaid", stage, {
            "price": price,
            "players": len(players),
            "received": totals.fees,
            "debt": totals.debt,
            "debtors": [
                {"user_id": u.id, "name": u.full_name, "amount": totals.owed[u.id]}
                for u in totals.debtors
            ],
        }, tournament_id=game.id)
        event.row_id = str(game.id)
        db.add(event)
        written += 1
    return written
