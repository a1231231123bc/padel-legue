"""Free games: an admin gives a player several, each covers one entry fee.

A used one is a fee of 0 in the game's books that points to the grant. The club
gets no money for it, so neither the income nor the cash box changes, and the
player owes nothing. What is left is counted, not stored: taking the fee out of
the books gives the free game back.

Lock order: accounting book, then the player's grants. The caller commits.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.accounting.models import AccountingEntry, EntryKind, FreeGameGrant
from app.domains.accounting.service import (
    fees_left,
    lock_book,
    price_fils,
    remove_entry,
    today,
    tournament_day,
)
from app.i18n import tr
from app.models.tournament import Tournament, TournamentStatus
from app.models.user import User


class FreeGameError(Exception):
    """The free game can't be used; the text is for the person who tried."""


def covers(grant: FreeGameGrant, day: date | None) -> bool:
    """The term is about the day of the game, not the day of signing up."""
    return grant.valid_until is None or (day is not None and day <= grant.valid_until)


async def grants_left(
    db: AsyncSession, user_ids: Iterable[int] | None = None
) -> list[tuple[FreeGameGrant, int]]:
    """Grants still in force with the number of unused games, soonest to expire first."""
    query = (
        select(FreeGameGrant)
        .where(FreeGameGrant.revoked_at.is_(None))
        .order_by(FreeGameGrant.valid_until.asc().nulls_last(), FreeGameGrant.id)
    )
    if user_ids is not None:
        query = query.where(FreeGameGrant.user_id.in_(set(user_ids)))
    grants = (await db.scalars(query)).all()
    used = await used_games(db, [g.id for g in grants])
    return [(g, max(0, g.games - used.get(g.id, 0))) for g in grants]


async def used_games(db: AsyncSession, grant_ids: Iterable[int]) -> dict[int, int]:
    rows = await db.execute(
        select(AccountingEntry.free_grant_id, func.count())
        .where(
            AccountingEntry.free_grant_id.in_(set(grant_ids)),
            AccountingEntry.deleted_at.is_(None),
        )
        .group_by(AccountingEntry.free_grant_id)
    )
    return {grant_id: count for grant_id, count in rows.tuples() if grant_id is not None}


async def free_games_for(
    db: AsyncSession, day: date | None, user_ids: Iterable[int] | None = None
) -> dict[int, int]:
    """player id → free games that can be used for a game on this day."""
    found: dict[int, int] = defaultdict(int)
    for grant, left in await grants_left(db, user_ids):
        if left and covers(grant, day):
            found[grant.user_id] += left
    return found


async def use_free_game(
    db: AsyncSession, *, tournament: Tournament, player: User, actor_id: int
) -> AccountingEntry:
    """Cover the player's fee for this game. The caller checks that they are to pay it."""
    book = await lock_book(db, tournament.id)
    # Cancelling returns the fees under the same lock, so none can slip in after it.
    status = await db.scalar(select(Tournament.status).where(Tournament.id == tournament.id))
    if status == TournamentStatus.cancelled:
        raise FreeGameError(tr("Игра отменена, платить за неё не нужно"))
    if book.closed_at:
        raise FreeGameError(tr("Учёт этого турнира закрыт, бесплатную игру использовать нельзя"))
    if not price_fils(tournament):
        raise FreeGameError(tr("За эту игру платить не нужно"))
    left_to_pay = (await fees_left(db, tournament)).get(player.id)
    if left_to_pay == 0:
        raise FreeGameError(tr("Взнос этого игрока уже отмечен"))
    if left_to_pay is not None:
        raise FreeGameError(tr("Часть взноса уже оплачена, бесплатная игра закрывает только весь взнос"))
    # Two games at once must not use up the same last free game.
    await db.execute(
        select(FreeGameGrant.id)
        .where(FreeGameGrant.user_id == player.id)
        .order_by(FreeGameGrant.id)
        .with_for_update()
    )
    day = tournament_day(tournament)
    grant = next(
        (g for g, left in await grants_left(db, [player.id]) if left and covers(g, day)), None
    )
    if grant is None:
        raise FreeGameError(tr("Нет бесплатных игр, которые действуют на дату этой игры"))
    entry = AccountingEntry(
        kind=EntryKind.fee.value,
        tournament_id=tournament.id,
        category="other",
        title=player.full_name,
        amount=0,
        player_id=player.id,
        is_paid=True,
        free_grant_id=grant.id,
        occurred_on=today(),
        created_by_id=actor_id,
    )
    db.add(entry)
    await db.flush()
    return entry


async def return_free_games(
    db: AsyncSession, tournament_id: int, *, player_id: int | None = None,
    actor_id: int | None = None,
) -> int:
    """Give back the free games used for this game: by one player or by everybody.

    The caller holds the tournament's book. Returns how many were given back.
    """
    query = select(AccountingEntry).where(
        AccountingEntry.tournament_id == tournament_id,
        AccountingEntry.free_grant_id.is_not(None),
        AccountingEntry.deleted_at.is_(None),
    )
    if player_id is not None:
        query = query.where(AccountingEntry.player_id == player_id)
    entries = (await db.scalars(query)).all()
    for entry in entries:
        remove_entry(db, entry, actor_id or entry.player_id or entry.created_by_id)
    await db.flush()
    return len(entries)
