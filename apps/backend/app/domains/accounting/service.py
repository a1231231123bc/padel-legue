"""Accounting calculations. Pure functions plus the queries that feed them.

Rules:
- a past or started tournament owes price × confirmed players; a fee entry
  replaces that player's debt, whatever its amount (0 = the fee was waived);
- who left after the refund deadline owes the fee like those who played;
- a future tournament has no debts yet, only the money already received;
- there is one common cash box: everything received minus everything paid;
- cash put on a player's balance is in the box but is not income until a fee is
  taken from the balance.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.accounting.models import AccountingBook, AccountingEntry, EntryKind, LateLeave
from app.domains.payments.models.payment import Payment, PaymentStatus
from app.domains.tournaments.timeutil import tournament_tz
from app.models.tournament import ParticipantStatus, Tournament, TournamentStatus
from app.models.user import User

CATEGORIES = ("courts", "balls", "prizes", "photo", "food", "other")
FEE, INCOME, EXPENSE = EntryKind.fee.value, EntryKind.income.value, EntryKind.expense.value
DEPOSIT, PAYOUT = EntryKind.deposit.value, EntryKind.payout.value


def today() -> date:
    return datetime.now(tournament_tz()).date()


def price_fils(tournament: Tournament) -> int:
    fs = tournament.format_settings or {}
    raw = fs.get("participation_price_aed") or fs.get("participation_price") or 0
    try:
        return max(0, int(round(float(raw) * 100)))
    except (TypeError, ValueError):
        return 0


def tournament_day(tournament: Tournament) -> date | None:
    try:
        return date.fromisoformat(tournament.date)
    except (TypeError, ValueError):
        return None


def fees_are_due(tournament: Tournament) -> bool:
    if tournament.status in (TournamentStatus.active, TournamentStatus.completed):
        return True
    if tournament.status != TournamentStatus.registration:
        return False
    day = tournament_day(tournament)
    return day is not None and day <= today()


def confirmed(tournament: Tournament) -> list[User]:
    return [
        p.user
        for p in sorted(tournament.participants, key=lambda p: p.id)
        if p.status == ParticipantStatus.confirmed.value
    ]


@dataclass
class Totals:
    fees: int = 0  # received
    debt: int = 0  # still expected from players
    debtors: list[User] = field(default_factory=list)
    other_income: int = 0
    income_pending: int = 0
    expenses: int = 0
    unpaid: int = 0
    by_category: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    cash: int = 0  # received minus paid

    @property
    def income(self) -> int:
        return self.fees + self.debt + self.other_income

    @property
    def profit(self) -> int:
        return self.income - self.expenses

    @property
    def settled(self) -> bool:
        return not (self.debtors or self.income_pending or self.unpaid)


def owing(tournament: Tournament, late: Iterable[User] = ()) -> list[User]:
    """Everybody the fee is expected from: the roster and those who left too late."""
    players = confirmed(tournament)
    present = {u.id for u in players}
    return players + [u for u in late if u.id not in present]


def summarize(
    entries: Iterable[AccountingEntry],
    tournament: Tournament | None = None,
    late: Iterable[User] = (),
) -> Totals:
    t = Totals()
    paid_players: set[int | None] = set()
    for e in entries:
        if e.kind in (DEPOSIT, PAYOUT):
            t.cash += e.amount if e.kind == DEPOSIT else -e.amount
            continue
        if e.kind == EXPENSE:
            t.expenses += e.amount
            t.by_category[e.category] += e.amount
            if e.is_paid:
                t.cash -= e.amount
            else:
                t.unpaid += e.amount
            continue
        if e.kind == FEE:
            t.fees += e.amount
            paid_players.add(e.player_id)
        else:
            t.other_income += e.amount
        if e.from_balance:
            continue  # the cash came in with the deposit
        if e.is_paid:
            t.cash += e.amount
        else:
            t.income_pending += e.amount
    if tournament is not None and fees_are_due(tournament):
        price = price_fils(tournament)
        if price:
            t.debtors = [u for u in owing(tournament, late) if u.id not in paid_players]
            t.debt = price * len(t.debtors)
    return t


# ── Queries ──────────────────────────────────────────────────────────────────


async def has_entries(
    db: AsyncSession, tournament_id: int, *, besides_balance_fees: bool = False
) -> bool:
    """Money is recorded for the game, so it must not be deleted.

    Fees taken from balances can be left out where deleting returns them.
    """
    query = select(AccountingEntry.id).where(
        AccountingEntry.tournament_id == tournament_id, AccountingEntry.deleted_at.is_(None)
    )
    if besides_balance_fees:
        query = query.where(AccountingEntry.from_balance.is_(False))
    return await db.scalar(query.limit(1)) is not None


async def load_entries(db: AsyncSession, tournament_id: int | None = None) -> list[AccountingEntry]:
    query = select(AccountingEntry).where(AccountingEntry.deleted_at.is_(None))
    if tournament_id is not None:
        query = query.where(AccountingEntry.tournament_id == tournament_id)
    query = query.order_by(AccountingEntry.occurred_on.desc(), AccountingEntry.id.desc())
    return list((await db.scalars(query)).all())


async def late_leavers(
    db: AsyncSession, tournament_id: int | None = None
) -> dict[int, list[User]]:
    """tournament id → players who gave up their place after the deadline."""
    query = (
        select(LateLeave.tournament_id, User)
        .join(User, User.id == LateLeave.user_id)
        .order_by(LateLeave.left_at, User.id)
    )
    if tournament_id is not None:
        query = query.where(LateLeave.tournament_id == tournament_id)
    found: dict[int, list[User]] = defaultdict(list)
    for game_id, user in (await db.execute(query)).tuples():
        found[game_id].append(user)
    return found


async def deletion_blocker(db: AsyncSession, user_id: int) -> str | None:
    """Why this account can't be erased yet: its games or money would be lost."""
    if await db.scalar(select(Tournament.id).where(Tournament.organizer_id == user_id).limit(1)):
        return "Вы создавали игры, вместе с аккаунтом они бы стёрлись. Сначала удалите их."
    late = await late_leavers(db)
    mine = {game_id for game_id, users in late.items() if any(u.id == user_id for u in users)}
    # Clubs that do not keep the books here have no debts to check.
    keeps_books = await db.scalar(select(AccountingEntry.id).limit(1)) is not None
    paid = set(await db.scalars(
        select(AccountingEntry.tournament_id).where(
            AccountingEntry.player_id == user_id,
            AccountingEntry.kind == FEE,
            AccountingEntry.deleted_at.is_(None),
        )
    )) | set(await db.scalars(
        select(Payment.tournament_id).where(
            Payment.user_id == user_id, Payment.status == PaymentStatus.completed
        )
    ))
    for t in await load_tournaments(db):
        joined = any(p.user_id == user_id for p in t.participants)
        if joined and t.status in (TournamentStatus.registration, TournamentStatus.active) and (
            (tournament_day(t) or today()) >= today()
        ):
            return "Вы записаны на игру. Сначала снимитесь с неё."
        if t.status == TournamentStatus.cancelled or not price_fils(t) or t.id in paid:
            continue
        owes = any(u.id == user_id for u in confirmed(t)) and fees_are_due(t)
        if t.id in mine or (keeps_books and owes):
            return "За вами остался неоплаченный взнос. Сначала передайте его организатору."
    return None


async def load_tournaments(db: AsyncSession) -> list[Tournament]:
    from app.models.tournament import TournamentParticipant

    query = (
        select(Tournament)
        .options(selectinload(Tournament.participants).selectinload(TournamentParticipant.user))
        .order_by(Tournament.date.desc(), Tournament.id.desc())
    )
    return list((await db.scalars(query)).all())


async def load_tournament(db: AsyncSession, tournament_id: int) -> Tournament | None:
    from app.models.tournament import TournamentParticipant

    return await db.scalar(
        select(Tournament)
        .where(Tournament.id == tournament_id)
        .options(selectinload(Tournament.participants).selectinload(TournamentParticipant.user))
    )


async def lock_book(db: AsyncSession, tournament_id: int) -> AccountingBook:
    """Create the tournament's book if needed and lock it until commit.

    Every change to a tournament's money takes this lock, so an entry can't
    slip in while the tournament is being closed.
    """
    await db.execute(
        insert(AccountingBook).values(tournament_id=tournament_id).on_conflict_do_nothing()
    )
    book = await db.scalar(
        select(AccountingBook)
        .where(AccountingBook.tournament_id == tournament_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    assert book is not None
    return book


async def user_names(db: AsyncSession, ids: Iterable[int]) -> dict[int, str]:
    users = await db.scalars(select(User).where(User.id.in_(set(ids))))
    return {u.id: u.full_name for u in users}
