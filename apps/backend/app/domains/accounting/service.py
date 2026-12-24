"""Accounting calculations. Pure functions plus the queries that feed them.

Rules:
- a past or started tournament owes the price of every confirmed player: the
  game's price or the player's own, if an admin gave a discount; a player may pay
  in parts and owes the rest; a fee of 0 means the rest is not taken from them;
- who left after the refund deadline owes the fee like those who played;
- a future tournament has no debts yet, only the money already received;
- there is one common cash box: everything received minus everything paid;
- card payments lie on the club's Ziina accounts, counted apart from the box;
- so is the money players paid at the reception;
- cash put on a player's balance is in the box but is not income until a fee is
  taken from the balance.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.accounting.models import (
    AccountingBook,
    AccountingChange,
    AccountingEntry,
    EntryKind,
    LateLeave,
)
from app.domains.payments.models.payment import Payment, PaymentStatus
from app.domains.tournaments.timeutil import tournament_tz
from app.models.tournament import ParticipantStatus, Tournament, TournamentStatus
from app.models.user import User, UserRole

CATEGORIES = ("courts", "balls", "prizes", "photo", "food", "other")
FEE, INCOME, EXPENSE = EntryKind.fee.value, EntryKind.income.value, EntryKind.expense.value
ADMIN_ROLES = (UserRole.admin.value, UserRole.superadmin.value)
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


def discounted_fils(tournament: Tournament, user_id: int) -> int | None:
    """The player's own price for this game, while it is lower than the usual one."""
    own = next((p.amount for p in tournament.player_prices if p.user_id == user_id), None)
    return own if own is not None and own < price_fils(tournament) else None


def player_price_fils(tournament: Tournament, user_id: int) -> int:
    """What this player pays for the game. Use it, not ``price_fils``, for anybody's fee."""
    own = discounted_fils(tournament, user_id)
    return price_fils(tournament) if own is None else own


def fee_due(price: int, paid: Iterable[int]) -> int:
    """What is left of the price after these fees; a fee of 0 waives the rest."""
    paid = list(paid)
    return 0 if 0 in paid else max(0, price - sum(paid))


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
    owed: dict[int, int] = field(default_factory=dict)  # player id → their part of the debt
    other_income: int = 0
    income_pending: int = 0
    expenses: int = 0
    unpaid: int = 0
    by_category: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    cash: int = 0  # received minus paid
    ziina: dict[int, int] = field(default_factory=lambda: defaultdict(int))  # by account
    reception: int = 0  # paid at the reception
    # Cash handed over by players, by the admin who took it (None = not written down).
    taken_by: dict[int | None, int] = field(default_factory=lambda: defaultdict(int))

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


def is_players_cash(e: AccountingEntry) -> bool:
    """Cash an organizer got from a player: a fee, or money for the balance."""
    return (
        e.kind in (FEE, DEPOSIT) and e.amount > 0
        and not (e.from_balance or e.ziina_account or e.at_reception)
    )


def summarize(
    entries: Iterable[AccountingEntry],
    tournament: Tournament | None = None,
    late: Iterable[User] = (),
) -> Totals:
    t = Totals()
    paid: dict[int | None, list[int]] = defaultdict(list)
    for e in entries:
        if e.ziina_account:
            t.ziina[e.ziina_account] += e.amount
        if e.at_reception:
            t.reception += e.amount
        if is_players_cash(e):
            t.taken_by[e.cash_holder_id] += e.amount
        if e.kind in (DEPOSIT, PAYOUT):
            if e.ziina_account or e.at_reception:
                continue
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
            paid[e.player_id].append(e.amount)
        else:
            t.other_income += e.amount
        if e.from_balance or e.ziina_account or e.at_reception:
            continue  # came in with the deposit, or not in cash at all
        if e.is_paid:
            t.cash += e.amount
        else:
            t.income_pending += e.amount
    if tournament is not None and fees_are_due(tournament):
        for u in owing(tournament, late):
            if due := fee_due(player_price_fils(tournament, u.id), paid.get(u.id, ())):
                t.debtors.append(u)
                t.owed[u.id] = due
        t.debt = sum(t.owed.values())
    return t


# ── History of corrections ───────────────────────────────────────────────────


def snapshot(e: AccountingEntry) -> dict[str, Any]:
    return {
        "kind": e.kind,
        "tournament_id": e.tournament_id,
        "category": e.category,
        "title": e.title,
        "amount": e.amount,
        "is_paid": e.is_paid,
        "from_balance": e.from_balance,
        "ziina_account": e.ziina_account,
        "at_reception": e.at_reception,
        "cash_holder_id": e.cash_holder_id,
        "free_game": e.free_grant_id is not None,
        "occurred_on": e.occurred_on.isoformat(),
        "due_on": e.due_on.isoformat() if e.due_on else None,
        "has_receipt": e.has_receipt,
    }


def log_edit(
    db: AsyncSession, entry: AccountingEntry, before: dict[str, Any], actor_id: int,
    action: str = "edit",
) -> None:
    after = snapshot(entry)
    if after != before:
        db.add(AccountingChange(
            action=action, entry_id=entry.id, before=before, after=after, actor_id=actor_id
        ))


def remove_entry(db: AsyncSession, entry: AccountingEntry, actor_id: int) -> None:
    """Entries are only marked as deleted, and the history says by whom."""
    entry.deleted_at = datetime.now(UTC)
    entry.deleted_by_id = actor_id
    db.add(AccountingChange(
        action="delete", entry_id=entry.id, before=snapshot(entry), actor_id=actor_id
    ))


# ── Queries ──────────────────────────────────────────────────────────────────


async def fees_left(db: AsyncSession, tournament: Tournament) -> dict[int, int]:
    """player id → what is still due (0 = settled), for everybody who paid something.

    Counts both the books and payments made in the app.
    """
    paid: dict[int, list[int]] = defaultdict(list)
    booked: set[int] = set()
    for e in await load_entries(db, tournament.id):
        if e.kind == FEE and e.player_id is not None:
            paid[e.player_id].append(e.amount)
            if e.from_balance or e.ziina_account:
                booked.add(e.player_id)
    left = {
        player_id: fee_due(player_price_fils(tournament, player_id), amounts)
        for player_id, amounts in paid.items()
    }
    in_app = await db.scalars(
        select(Payment.user_id).where(
            Payment.tournament_id == tournament.id,
            Payment.status == PaymentStatus.completed,
            Payment.user_id.is_not(None),
        )
    )
    for player_id in in_app:
        # Card payments made before they got into the books always cover the fee.
        if player_id not in booked:
            left[player_id] = 0
    return left


async def has_entries(
    db: AsyncSession, tournament_id: int, *, besides_balance_fees: bool = False
) -> bool:
    """Money is recorded for the game, so it must not be deleted.

    Fees paid in the app and free games can be left out where deleting returns them.
    """
    query = select(AccountingEntry.id).where(
        AccountingEntry.tournament_id == tournament_id, AccountingEntry.deleted_at.is_(None)
    )
    if besides_balance_fees:
        query = query.where(
            AccountingEntry.from_balance.is_(False), AccountingEntry.ziina_account.is_(None),
            AccountingEntry.free_grant_id.is_(None),
        )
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
    for t in await load_tournaments(db):
        joined = any(p.user_id == user_id for p in t.participants)
        if joined and t.status in (TournamentStatus.registration, TournamentStatus.active) and (
            (tournament_day(t) or today()) >= today()
        ):
            return "Вы записаны на игру. Сначала снимитесь с неё."
        if t.status == TournamentStatus.cancelled or not price_fils(t):
            continue
        owes = any(u.id == user_id for u in confirmed(t)) and fees_are_due(t)
        if (t.id in mine or (keeps_books and owes)) and (await fees_left(db, t)).get(user_id, 1):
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


async def cash_holders(db: AsyncSession) -> list[User]:
    """The admins who run the club's games and so may take cash from players."""
    admins = await db.scalars(
        select(User).where(User.role.in_(ADMIN_ROLES), User.is_active.is_(True)).order_by(User.id)
    )
    return [u for u in admins if u.club_organizer]


async def user_names(db: AsyncSession, ids: Iterable[int]) -> dict[int, str]:
    users = await db.scalars(select(User).where(User.id.in_(set(ids))))
    return {u.id: u.full_name for u in users}
