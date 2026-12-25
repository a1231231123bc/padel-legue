"""Accounting API for the browser (admins only). Amounts are in fils."""

import csv
import io
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from html import escape
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.domains.accounting import service as svc
from app.domains.accounting.auth import accounting_user
from app.domains.accounting.merge import MergeError, merge_profiles
from app.domains.accounting.models import (
    AccountingBook,
    AccountingChange,
    AccountingEntry,
    FreeGameGrant,
)
from app.domains.payments.accounts import fee_accounts, pay_link
from app.domains.payments.models.payment import Payment, PaymentStatus
from app.domains.payments.models.wallet import WalletTransaction
from app.domains.payments.services.balance import (
    BalanceError,
    move_cash,
    pay_fee_from_balance,
    refund_to_balance,
)
from app.domains.payments.services.free_games import (
    FreeGameError,
    free_games_for,
    grants_left,
    use_free_game,
    used_games,
)
from app.domains.payments.services.receipts import is_by_link, record_by_admin, undo_in_books
from app.domains.payments.services.wallet import get_balance
from app.i18n import lang_of, tr
from app.models.tournament import PlayerPrice, Tournament, TournamentStatus
from app.models.user import User
from app.services.game_reminder import OTHER_SUM_ON_PAGE
from app.services.notifications import enqueue_telegram_message
from app.services.telegram_notifications import human_date, tournament_deep_link

router = APIRouter()

MAX_AMOUNT = 100_000_000  # 1 000 000 AED, a guard against typos
Category = Literal["courts", "balls", "prizes", "photo", "food", "other"]
REMIND_EVERY = timedelta(hours=12)


def _entry(e: AccountingEntry) -> dict[str, Any]:
    return {
        "id": e.id,
        "kind": e.kind,
        "tournament_id": e.tournament_id,
        "category": e.category,
        "title": e.title,
        "amount": e.amount,
        "player_id": e.player_id,
        "is_paid": e.is_paid,
        "from_balance": e.from_balance,
        "free_game": e.free_grant_id is not None,
        "ziina": settings.ziina_name(e.ziina_account) if e.ziina_account else None,
        "at_reception": e.at_reception,
        "cash_holder_id": e.cash_holder_id,
        "occurred_on": e.occurred_on,
        "due_on": e.due_on,
        "has_receipt": e.has_receipt,
    }


def _ziina(t: svc.Totals) -> list[dict[str, Any]]:
    """Money on the club's Ziina accounts: those in use and those with anything on them."""
    numbers = {a.no for a in settings.ziina_accounts} | set(t.ziina)
    return [
        {"no": no, "title": settings.ziina_name(no), "total": t.ziina.get(no, 0)}
        for no in sorted(numbers)
    ]


def _totals(t: svc.Totals) -> dict[str, Any]:
    return {
        "income": t.income,
        "fees_received": t.fees,
        "debt": t.debt,
        "debtors": len(t.debtors),
        "other_income": t.other_income,
        "income_pending": t.income_pending,
        "expenses": t.expenses,
        "unpaid": t.unpaid,
        "profit": t.profit,
        "cash": t.cash,
        "ziina": _ziina(t),
        "by_category": dict(t.by_category),
    }


def _tournament(t: Tournament, totals: svc.Totals, book: AccountingBook | None) -> dict[str, Any]:
    return {
        "id": t.id,
        "title": t.title,
        "date": t.date,
        "start_time": t.start_time,
        "format": t.format.value,
        "status": t.status.value,
        "venue_name": t.venue_name,
        "price": svc.price_fils(t),
        "players": len(svc.confirmed(t)),
        "max_players": t.max_participants,
        "courts_count": t.courts_count,
        "started": svc.fees_are_due(t),
        "closed_at": book.closed_at if book else None,
        **_totals(totals),
    }


async def _get_tournament(db: AsyncSession, tournament_id: int) -> Tournament:
    tournament = await svc.load_tournament(db, tournament_id)
    if tournament is None:
        raise HTTPException(status_code=404, detail="Турнир не найден")
    return tournament


async def _open_book(db: AsyncSession, tournament_id: int | None) -> AccountingBook | None:
    """Lock the tournament's book and refuse changes when it is closed."""
    if tournament_id is None:
        return None
    if await db.get(Tournament, tournament_id) is None:
        raise HTTPException(status_code=404, detail="Турнир не найден")
    book = await svc.lock_book(db, tournament_id)
    if book.closed_at:
        raise HTTPException(status_code=409, detail="Турнир закрыт. Сначала откройте его снова")
    return book


@router.get("/me")
async def me(user: User = Depends(accounting_user)) -> dict[str, Any]:
    return {"id": user.id, "name": user.full_name, "today": svc.today()}


@router.get("/overview")
async def overview(
    date_from: date | None = Query(None, alias="from"),
    date_to: date | None = Query(None, alias="to"),
    _: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    def in_period(day: date) -> bool:
        return (not date_from or day >= date_from) and (not date_to or day <= date_to)

    entries = await svc.load_entries(db)
    tournaments = await svc.load_tournaments(db)
    late = await svc.late_leavers(db)
    books = {b.tournament_id: b for b in (await db.scalars(select(AccountingBook))).all()}
    known = {t.id for t in tournaments}
    by_tournament: dict[int, list[AccountingEntry]] = defaultdict(list)
    general: list[AccountingEntry] = []
    for e in entries:
        if e.tournament_id in known:
            by_tournament[e.tournament_id].append(e)  # type: ignore[index]
        else:  # no tournament, or it was deleted since
            general.append(e)

    rows: list[dict[str, Any]] = []
    parts: list[svc.Totals] = []
    for t in tournaments:
        own = by_tournament[t.id]
        if t.status == TournamentStatus.cancelled and not own:
            continue
        day = svc.tournament_day(t)
        if day and not in_period(day):
            continue
        totals = svc.summarize(own, t, late.get(t.id, ()))
        parts.append(totals)
        rows.append(_tournament(t, totals, books.get(t.id)))
    parts.append(
        svc.summarize(e for e in general if in_period(e.occurred_on))
    )
    by_category: dict[str, int] = defaultdict(int)
    for p in parts:
        for name, amount in p.by_category.items():
            by_category[name] += amount
    return {
        "income": sum(p.income for p in parts),
        "fees": sum(p.fees + p.debt for p in parts),
        "other_income": sum(p.other_income for p in parts),
        "expenses": sum(p.expenses for p in parts),
        "profit": sum(p.profit for p in parts),
        "debt": sum(p.debt for p in parts),
        "general_expenses": parts[-1].expenses,
        "by_category": dict(by_category),
        "cash": svc.summarize(entries).cash,
        "tournaments": rows,
        # Everything still to be paid, whatever period is on the screen.
        "to_pay": [_entry(e) for e in entries if e.kind == svc.EXPENSE and not e.is_paid],
    }


@router.get("/tournaments")
async def list_tournaments(
    _: User = Depends(accounting_user), db: AsyncSession = Depends(get_db)
) -> list[dict[str, Any]]:
    return [
        {"id": t.id, "title": t.title, "date": t.date, "status": t.status.value}
        for t in await svc.load_tournaments(db)
        if t.status != TournamentStatus.cancelled
    ]


@router.get("/tournaments/{tournament_id}")
async def tournament_detail(
    tournament_id: int,
    _: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    tournament = await _get_tournament(db, tournament_id)
    entries = await svc.load_entries(db, tournament_id)
    book = await db.get(AccountingBook, tournament_id)
    late = (await svc.late_leavers(db, tournament_id)).get(tournament_id, [])
    totals = svc.summarize(entries, tournament, late)
    previous = await db.scalar(
        select(AccountingBook.plan)
        .where(AccountingBook.plan_saved_at.is_not(None), AccountingBook.tournament_id != tournament_id)
        .order_by(AccountingBook.plan_saved_at.desc())
        .limit(1)
    )
    price = svc.price_fils(tournament)
    fees: dict[int | None, list[AccountingEntry]] = defaultdict(list)  # oldest first
    for e in reversed(entries):
        if e.kind == svc.FEE:
            fees[e.player_id].append(e)
    players = svc.confirmed(tournament)
    balances = await _balances(db)
    free_games = await free_games_for(db, svc.tournament_day(tournament))

    def row(player_id: int | None, name: str, *, owes: bool = True) -> dict[str, Any]:
        paid = fees.get(player_id, [])
        return {
            "id": player_id,
            "name": name,
            "balance": balances.get(player_id or 0, 0),
            "free_games": free_games.get(player_id or 0, 0),
            "fees": [_entry(e) for e in paid],
            "price": svc.player_price_fils(tournament, player_id or 0),
            "due": svc.fee_due(
                svc.player_price_fils(tournament, player_id or 0), (e.amount for e in paid)
            ) if owes else 0,
        }

    roster = [row(u.id, u.full_name) for u in players]
    cash = {p.user_id for p in tournament.participants if p.pays_cash}
    for r in roster:
        r["pays_cash"] = r["id"] in cash
    listed = {u.id for u in players}
    left = []
    if price and tournament.status != TournamentStatus.cancelled:
        left = [{**row(u.id, u.full_name), "left": True} for u in late if u.id not in listed]
        listed |= {u.id for u in late}
    left += [
        {**row(player_id, paid[0].title, owes=False), "left": True}
        for player_id, paid in fees.items()
        if player_id not in listed
    ]
    return {
        **_tournament(tournament, totals, book),
        "link": tournament_deep_link(tournament.entry_code),
        "plan": book.plan if book else None,
        "previous_plan": previous,
        "reminded_at": book.reminded_at if book else None,
        "roster": roster + left,
        "entries": [_entry(e) for e in entries],
        # Where a fee can come besides cash, the game's own account first.
        "pay_accounts": [
            {"no": a.no, "title": a.title} for a in fee_accounts(tournament)
        ],
        # Who may take the fee in cash, and the names of those who already have.
        "cash_holders": [{"id": u.id, "name": u.full_name} for u in await svc.cash_holders(db)],
        "holder_names": await svc.user_names(
            db, {e.cash_holder_id for e in entries if e.cash_holder_id}
        ),
        "settled": totals.settled,
    }


class Plan(BaseModel):
    price: int = Field(0, ge=0, le=MAX_AMOUNT)
    players: int = Field(0, ge=0, le=500)
    courts: int = Field(0, ge=0, le=100)
    hours: float = Field(0, ge=0, le=100)
    court_rate: int = Field(0, ge=0, le=MAX_AMOUNT)
    balls: int = Field(0, ge=0, le=MAX_AMOUNT)
    prizes: int = Field(0, ge=0, le=MAX_AMOUNT)
    photo: int = Field(0, ge=0, le=MAX_AMOUNT)
    food: int = Field(0, ge=0, le=MAX_AMOUNT)
    other: int = Field(0, ge=0, le=MAX_AMOUNT)
    sponsor: int = Field(0, ge=0, le=MAX_AMOUNT)


@router.put("/tournaments/{tournament_id}/plan")
async def save_plan(
    tournament_id: int,
    plan: Plan,
    _: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    book = await _open_book(db, tournament_id)
    assert book is not None
    book.plan = plan.model_dump()
    book.plan_saved_at = datetime.now(UTC)
    return {"ok": True}


async def _payer(db: AsyncSession, tournament: Tournament, player_id: int) -> User | None:
    late = (await svc.late_leavers(db, tournament.id)).get(tournament.id, [])
    return next((u for u in svc.owing(tournament, late) if u.id == player_id), None)


async def _known(db: AsyncSession, request_id: UUID | None) -> AccountingEntry | None:
    """The entry this very request has already created: the answer got lost, or a double tap."""
    if request_id is None:
        return None
    return await db.scalar(
        select(AccountingEntry).where(AccountingEntry.request_id == str(request_id))
    )


class FeeBody(BaseModel):
    # Omitted = all that is still due; 0 = the rest is not taken from the player.
    amount: int | None = Field(None, ge=0, le=MAX_AMOUNT)
    # The Ziina account the money came to; omitted = cash.
    ziina_account: int | None = None
    # Paid at the reception, not to the organizers.
    at_reception: bool = False
    # The admin who took the cash.
    cash_holder_id: int | None = None
    request_id: UUID | None = None

    @model_validator(mode="after")
    def _one_place(self) -> "FeeBody":
        places = (self.at_reception, self.ziina_account is not None, self.cash_holder_id is not None)
        if sum(places) > 1:
            raise ValueError("only one of ziina_account, at_reception, cash_holder_id")
        return self


@router.put("/tournaments/{tournament_id}/fees/{player_id}")
async def record_fee(
    tournament_id: int,
    player_id: int,
    body: FeeBody,
    user: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await _open_book(db, tournament_id)
    tournament = await _get_tournament(db, tournament_id)
    player = await _payer(db, tournament, player_id)
    if player is None:
        raise HTTPException(status_code=404, detail="Игрок не записан на турнир")
    if known := await _known(db, body.request_id):
        return _entry(known)
    price = svc.player_price_fils(tournament, player_id)
    if body.amount is None and not price:
        raise HTTPException(status_code=400, detail="У турнира нет цены, укажите сумму")
    if body.amount != 0 and tournament.status == TournamentStatus.cancelled:
        raise HTTPException(status_code=409, detail="Игра отменена, взнос за неё не берут")
    # The book is locked, so a double tap can't record the same money twice.
    paid = [
        e.amount for e in await svc.load_entries(db, tournament_id)
        if e.kind == svc.FEE and e.player_id == player_id
    ]
    due = svc.fee_due(price, paid)
    if paid and not due:
        raise HTTPException(status_code=409, detail="Взнос этого игрока уже отмечен")
    amount = due if body.amount is None else body.amount
    if body.ziina_account is not None and amount:
        if body.ziina_account not in {a.no for a in fee_accounts(tournament)}:
            raise HTTPException(status_code=400, detail="Такая Ziina не подключена")
        return _entry(await record_by_admin(
            db, tournament_id=tournament_id, player=player, amount=amount,
            account=body.ziina_account, admin_id=user.id,
            request_id=str(body.request_id) if body.request_id else None,
        ))
    if body.cash_holder_id is not None and amount:
        if body.cash_holder_id not in {u.id for u in await svc.cash_holders(db)}:
            raise HTTPException(status_code=400, detail="Этот человек не принимает наличные")
    entry = AccountingEntry(
        kind=svc.FEE,
        tournament_id=tournament_id,
        category="other",
        title=player.full_name,
        amount=amount,
        player_id=player_id,
        is_paid=True,
        at_reception=body.at_reception and amount > 0,
        cash_holder_id=body.cash_holder_id if amount else None,
        occurred_on=svc.today(),
        has_receipt=False,
        created_by_id=user.id,
        request_id=str(body.request_id) if body.request_id else None,
    )
    db.add(entry)
    await db.flush()
    return _entry(entry)


@router.post("/tournaments/{tournament_id}/fees/{player_id}/from-balance")
async def take_fee_from_balance(
    tournament_id: int,
    player_id: int,
    user: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    await _open_book(db, tournament_id)
    tournament = await _get_tournament(db, tournament_id)
    player = await _payer(db, tournament, player_id)
    if player is None:
        raise HTTPException(status_code=404, detail="Игрок не записан на турнир")
    price = svc.player_price_fils(tournament, player_id)
    if not price:
        raise HTTPException(status_code=400, detail="У турнира нет цены")
    try:
        payment, new = await pay_fee_from_balance(
            db, tournament_id=tournament_id, player=player, amount=price, actor_id=user.id
        )
    except BalanceError as e:
        raise HTTPException(status_code=409, detail=str(e))
    if new:
        await _tell_balance(
            db, player, "С баланса списан взнос за турнир «{title}»: {amount} AED.",
            payment.amount,
            title=tournament.title,
        )
    return {"ok": True}


@router.post("/tournaments/{tournament_id}/fees/{player_id}/free-game")
async def cover_fee_with_free_game(
    tournament_id: int,
    player_id: int,
    user: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await _open_book(db, tournament_id)
    tournament = await _get_tournament(db, tournament_id)
    player = await _payer(db, tournament, player_id)
    if player is None:
        raise HTTPException(status_code=404, detail="Игрок не записан на турнир")
    try:
        entry = await use_free_game(db, tournament=tournament, player=player, actor_id=user.id)
    except FreeGameError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return _entry(entry)


class PriceBody(BaseModel):
    # What this player pays for this game; omitted = the usual price again.
    amount: int | None = Field(None, gt=0, le=MAX_AMOUNT, multiple_of=100)


@router.put("/tournaments/{tournament_id}/players/{player_id}/price")
async def set_player_price(
    tournament_id: int,
    player_id: int,
    body: PriceBody,
    user: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    """A discount for one player in one game."""
    await _open_book(db, tournament_id)
    tournament = await _get_tournament(db, tournament_id)
    if await _payer(db, tournament, player_id) is None:
        raise HTTPException(status_code=404, detail="Игрок не записан на турнир")
    if body.amount is None:
        await db.execute(delete(PlayerPrice).where(
            PlayerPrice.tournament_id == tournament_id, PlayerPrice.user_id == player_id
        ))
        return {"ok": True}
    if body.amount >= svc.price_fils(tournament):
        raise HTTPException(status_code=400, detail="Цена со скидкой должна быть меньше обычной")
    paid = [
        e.amount for e in await svc.load_entries(db, tournament_id)
        if e.kind == svc.FEE and e.player_id == player_id
    ]
    if 0 in paid or sum(paid) > body.amount:
        raise HTTPException(
            status_code=409,
            detail="Взнос этого игрока уже отмечен. Сначала отмените его, потом дайте скидку",
        )
    values = {"amount": body.amount, "set_by_id": user.id}
    await db.execute(
        insert(PlayerPrice)
        .values(tournament_id=tournament_id, user_id=player_id, **values)
        .on_conflict_do_update(index_elements=["tournament_id", "user_id"], set_=values)
    )
    return {"ok": True}


# ── Players' balances ────────────────────────────────────────────────────────


async def _balances(db: AsyncSession) -> dict[int, int]:
    rows = await db.execute(
        select(WalletTransaction.user_id, func.sum(WalletTransaction.amount))
        .group_by(WalletTransaction.user_id)
    )
    return {user_id: int(total) for user_id, total in rows}


async def _tell_balance(
    db: AsyncSession, player: User, text: str, amount: int, **values: object
) -> None:
    # Players added by hand and test bots have no Telegram chat.
    if not player.telegram_id or player.telegram_id <= 0:
        return
    lang = lang_of(player)
    balance = await get_balance(db, player.id)
    await enqueue_telegram_message(
        db,
        chat_id=player.telegram_id,
        text=tr(text, lang, amount=f"{amount / 100:.10g}", **values)
        + "\n"
        + tr("На балансе: {balance} AED.", lang, balance=f"{balance / 100:.10g}"),
    )


TOPPED_UP = "Ваш баланс пополнен на {amount} AED."
TAKEN_OFF = "С вашего баланса списано {amount} AED."


@router.get("/balances")
async def list_balances(
    _: User = Depends(accounting_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Every player, those with money or free games first."""
    balances = await _balances(db)
    free_games = await free_games_for(db, svc.today())
    users = (await db.scalars(select(User))).all()
    rows = [
        {"id": u.id, "name": u.full_name, "username": u.username,
         "balance": balances.get(u.id, 0), "free_games": free_games.get(u.id, 0),
         "manual": u.telegram_id <= 0}
        for u in users
        if u.is_active or balances.get(u.id)
    ]
    rows.sort(key=lambda r: (-r["balance"], -r["free_games"], r["name"].lower()))
    return {"total": sum(balances.values()), "players": rows}


@router.get("/balances/{player_id}")
async def balance_history(
    player_id: int, _: User = Depends(accounting_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    txs = (await db.scalars(
        select(WalletTransaction)
        .where(WalletTransaction.user_id == player_id)
        .order_by(WalletTransaction.id.desc())
        .limit(100)
    )).all()
    ids = {t.reference_id for t in txs if t.reference_type == "tournament"}
    titles: dict[int, str] = dict(
        (await db.execute(select(Tournament.id, Tournament.title).where(Tournament.id.in_(ids)))).all()
    )
    return {
        "balance": await get_balance(db, player_id),
        "moves": [
            {
                "id": t.id,
                "amount": t.amount,
                "type": t.type.value,
                "tournament": titles.get(t.reference_id or 0) if t.reference_type == "tournament" else None,
                "balance_after": t.balance_after,
                "created_at": t.created_at,
            }
            for t in txs
        ],
    }


class CashMove(BaseModel):
    amount: int = Field(gt=0, le=MAX_AMOUNT)
    direction: Literal["in", "out"]
    request_id: UUID


@router.post("/balances/{player_id}")
async def change_balance(
    player_id: int,
    body: CashMove,
    user: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    """The player brought cash for the balance, or took it back."""
    player = await db.get(User, player_id)
    if player is None:
        raise HTTPException(status_code=404, detail="Игрок не найден")
    incoming = body.direction == "in"
    try:
        balance, new = await move_cash(
            db, player=player, amount=body.amount, incoming=incoming, actor_id=user.id,
            request_id=str(body.request_id),
        )
    except BalanceError as e:
        raise HTTPException(status_code=409, detail=str(e))
    if new:
        await _tell_balance(db, player, TOPPED_UP if incoming else TAKEN_OFF, body.amount)
    return {"balance": balance}


# ── Free games ───────────────────────────────────────────────────────────────


@router.get("/free-games/{player_id}")
async def free_game_grants(
    player_id: int, _: User = Depends(accounting_user), db: AsyncSession = Depends(get_db)
) -> list[dict[str, Any]]:
    """What the player was given, newest first, and how much of it is used."""
    grants = (await db.scalars(
        select(FreeGameGrant)
        .where(FreeGameGrant.user_id == player_id)
        .order_by(FreeGameGrant.id.desc())
        .limit(100)
    )).all()
    names = await svc.user_names(db, (g.granted_by_id for g in grants))
    left = {g.id: n for g, n in await grants_left(db, [player_id])}
    used = await used_games(db, [g.id for g in grants])
    return [
        {
            "id": g.id,
            "games": g.games,
            "used": used.get(g.id, 0),
            "left": left.get(g.id, 0),  # 0 when taken back
            "valid_until": g.valid_until,
            "expired": g.valid_until is not None and g.valid_until < svc.today(),
            "revoked": g.revoked_at is not None,
            "author": names.get(g.granted_by_id),
            "created_at": g.created_at,
        }
        for g in grants
    ]


class GrantBody(BaseModel):
    games: int = Field(gt=0, le=100)
    # The last day of a game they cover; None = no term.
    valid_until: date | None = None
    request_id: UUID


@router.post("/free-games/{player_id}")
async def give_free_games(
    player_id: int,
    body: GrantBody,
    user: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    player = await db.get(User, player_id, with_for_update=True)  # one tap at a time
    if player is None:
        raise HTTPException(status_code=404, detail="Игрок не найден")
    if body.valid_until and body.valid_until < svc.today():
        raise HTTPException(status_code=400, detail="Срок уже прошёл, выберите другую дату")
    if await db.scalar(
        select(FreeGameGrant.id).where(FreeGameGrant.request_id == str(body.request_id))
    ):
        return {"ok": True}
    db.add(FreeGameGrant(
        user_id=player_id,
        games=body.games,
        valid_until=body.valid_until,
        granted_by_id=user.id,
        request_id=str(body.request_id),
    ))
    # Players added by hand and test bots have no Telegram chat.
    if player.telegram_id and player.telegram_id > 0:
        lang = lang_of(player)
        lines = [tr("🎁 Вам начислены бесплатные игры: {n}.", lang, n=body.games)]
        if body.valid_until:
            day = human_date(body.valid_until.isoformat(), lang, weekday=False)
            lines.append(tr("Они действуют для игр до {day} включительно.", lang, day=day))
        lines.append(tr(
            "Чтобы не платить взнос, нажмите «Использовать бесплатную игру» на странице турнира.",
            lang,
        ))
        await enqueue_telegram_message(db, chat_id=player.telegram_id, text="\n".join(lines))
    return {"ok": True}


@router.delete("/free-games/grants/{grant_id}")
async def take_back_free_games(
    grant_id: int,
    user: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    """The unused games of a grant are gone; fees already covered stay covered."""
    grant = await db.get(FreeGameGrant, grant_id, with_for_update=True)
    if grant is None or grant.revoked_at:
        raise HTTPException(status_code=404, detail="Эти бесплатные игры уже отозваны")
    grant.revoked_at = datetime.now(UTC)
    grant.revoked_by_id = user.id
    return {"ok": True}


class MergeBody(BaseModel):
    into_id: int


@router.post("/balances/{player_id}/merge")
async def merge_player(
    player_id: int,
    body: MergeBody,
    user: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    """A player added by hand has opened the app and got a second profile: join them."""
    try:
        await merge_profiles(db, manual_id=player_id, into_id=body.into_id, actor_id=user.id)
    except MergeError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return {"id": body.into_id}


class EntryBody(BaseModel):
    kind: Literal["income", "expense"]
    tournament_id: int | None = None
    category: Category = "other"
    title: str = Field(max_length=200)
    amount: int = Field(gt=0, le=MAX_AMOUNT)
    is_paid: bool = True
    occurred_on: date | None = None
    due_on: date | None = None
    has_receipt: bool = False

    @model_validator(mode="after")
    def _check(self) -> "EntryBody":
        self.title = self.title.strip()
        if not self.title:
            raise ValueError("title is required")
        return self


class NewEntryBody(EntryBody):
    # The same id twice (a double tap, a retry after a lost answer) = one entry.
    request_id: UUID | None = Field(None, exclude=True)


@router.post("/entries", status_code=201)
async def create_entry(
    body: NewEntryBody,
    user: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if known := await _known(db, body.request_id):
        return _entry(known)
    await _open_book(db, body.tournament_id)
    data = body.model_dump()
    data["occurred_on"] = body.occurred_on or svc.today()
    entry = AccountingEntry(
        **data,
        created_by_id=user.id,
        request_id=str(body.request_id) if body.request_id else None,
    )
    try:
        async with db.begin_nested():
            db.add(entry)
    except IntegrityError:  # the same request a moment earlier
        known = await _known(db, body.request_id)
        if known is None:
            raise
        return _entry(known)
    return _entry(entry)


@router.put("/entries/{entry_id}")
async def edit_entry(
    entry_id: int,
    body: EntryBody,
    user: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    entry = await _editable_entry(db, entry_id)
    if entry.kind == svc.FEE:
        raise HTTPException(status_code=409, detail="Взносы меняются на вкладке «Взносы»")
    if entry.kind in (svc.DEPOSIT, svc.PAYOUT):
        raise HTTPException(status_code=409, detail="Балансы игроков меняются в разделе «Балансы»")
    if body.tournament_id != entry.tournament_id:
        await _open_book(db, body.tournament_id)
    before = svc.snapshot(entry)
    for name, value in body.model_dump().items():
        setattr(entry, name, value)
    entry.occurred_on = body.occurred_on or svc.today()
    svc.log_edit(db, entry, before, user.id)
    return _entry(entry)


async def _editable_entry(db: AsyncSession, entry_id: int) -> AccountingEntry:
    entry = await db.get(AccountingEntry, entry_id)
    if entry is None or entry.deleted_at:
        raise HTTPException(status_code=404, detail="Запись не найдена")
    if entry.tournament_id and await db.get(Tournament, entry.tournament_id):
        await _open_book(db, entry.tournament_id)
        await db.refresh(entry)  # may have changed while waiting for the lock
        if entry.deleted_at:
            raise HTTPException(status_code=404, detail="Запись не найдена")
    return entry


@router.post("/entries/{entry_id}/pay")
async def pay_entry(
    entry_id: int,
    user: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """A postponed expense was paid, or promised income has arrived."""
    entry = await _editable_entry(db, entry_id)
    if entry.kind not in (svc.EXPENSE, svc.INCOME) or entry.is_paid:
        raise HTTPException(status_code=409, detail="Запись уже оплачена")
    before = svc.snapshot(entry)
    entry.is_paid = True
    entry.occurred_on = svc.today()
    svc.log_edit(db, entry, before, user.id, "pay")
    return _entry(entry)


@router.delete("/entries/{entry_id}")
async def delete_entry(
    entry_id: int,
    user: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    entry = await _editable_entry(db, entry_id)
    if entry.kind in (svc.DEPOSIT, svc.PAYOUT):
        raise HTTPException(status_code=409, detail="Балансы игроков меняются в разделе «Балансы»")
    if entry.from_balance or entry.ziina_account:
        part = (
            Payment.wallet_amount if entry.from_balance
            else Payment.amount - Payment.wallet_amount
        )
        payment = await db.scalar(
            select(Payment)
            .where(
                Payment.tournament_id == entry.tournament_id,
                Payment.user_id == entry.player_id,
                Payment.status == PaymentStatus.completed,
                part == entry.amount,
            )
            .limit(1)
            .with_for_update()
        )
        if payment is None:  # returned a moment ago, e.g. the player has left
            raise HTTPException(status_code=409, detail="Взнос уже вернули на баланс")
        if is_by_link(payment):
            await undo_in_books(db, payment, user.id)
            return {"ok": True}
        await refund_to_balance(db, payment, "Fee cancelled by an admin", user.id)
        player = await db.get(User, entry.player_id)
        if player:
            await _tell_balance(db, player, TOPPED_UP, payment.amount)
        return {"ok": True}
    svc.remove_entry(db, entry, user.id)
    return {"ok": True}


@router.post("/tournaments/{tournament_id}/close")
async def close_tournament(
    tournament_id: int,
    user: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    book = await _open_book(db, tournament_id)
    assert book is not None
    tournament = await _get_tournament(db, tournament_id)
    if tournament.status not in (TournamentStatus.completed, TournamentStatus.cancelled):
        raise HTTPException(status_code=409, detail="Турнир ещё не завершён в приложении")
    late = (await svc.late_leavers(db, tournament_id)).get(tournament_id, [])
    if not svc.summarize(await svc.load_entries(db, tournament_id), tournament, late).settled:
        raise HTTPException(
            status_code=409, detail="Сначала соберите взносы и оплатите все расходы"
        )
    book.closed_at = datetime.now(UTC)
    book.closed_by_id = user.id
    return {"ok": True}


@router.post("/tournaments/{tournament_id}/reopen")
async def reopen_tournament(
    tournament_id: int,
    _: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    await _get_tournament(db, tournament_id)
    book = await svc.lock_book(db, tournament_id)
    book.closed_at = None
    book.closed_by_id = None
    return {"ok": True}


@router.post("/tournaments/{tournament_id}/remind")
async def remind_debtors(
    tournament_id: int,
    _: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    """DM every player who has not paid. At most once in 12 hours."""
    book = await _open_book(db, tournament_id)
    assert book is not None
    now = datetime.now(UTC)
    if book.reminded_at and now - book.reminded_at < REMIND_EVERY:
        raise HTTPException(status_code=409, detail="Напоминание уже отправляли недавно")
    tournament = await _get_tournament(db, tournament_id)
    late = (await svc.late_leavers(db, tournament_id)).get(tournament_id, [])
    totals = svc.summarize(await svc.load_entries(db, tournament_id), tournament, late)
    debtors = totals.debtors
    playing = {u.id for u in svc.confirmed(tournament)}
    link = pay_link(tournament)
    how = (
        f'Оплатите <a href="{escape(link)}">по ссылке</a> и пришлите сюда фото или PDF чека.'
        if link else "Передайте его организатору."
    )
    # Players added by hand and test bots have no Telegram chat.
    reachable = [u for u in debtors if u.telegram_id and u.telegram_id > 0]
    for u in reachable:
        await enqueue_telegram_message(
            db,
            chat_id=u.telegram_id,
            text=(
                f"Напоминаем про взнос за турнир <b>{escape(tournament.title)}</b>: "
                f"{totals.owed[u.id] / 100:.10g} AED. {how}"
                + (
                    " " + OTHER_SUM_ON_PAGE.format(amount=f"{totals.owed[u.id] / 100:.10g}")
                    if link and svc.discounted_fils(tournament, u.id) is not None else ""
                )
                + (
                    "" if u.id in playing
                    else "\nВы снялись позже срока бесплатной отмены, поэтому взнос остаётся."
                )
            ),
            parse_mode="HTML",
        )
    if reachable:
        book.reminded_at = now
    return {"sent": len(reachable), "unreachable": len(debtors) - len(reachable)}


@router.get("/ziina")
async def ziina_accounts(_: User = Depends(accounting_user)) -> list[dict[str, Any]]:
    """Ziina accounts to choose from for a new game."""
    return [{"no": a.no, "title": a.title} for a in settings.pay_accounts]


@router.get("/cash")
async def cash(
    _: User = Depends(accounting_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """The common cash box and its journal, newest first."""
    entries = await svc.load_entries(db)
    holders = {u.id: 0 for u in await svc.cash_holders(db)}
    names = await svc.user_names(db, {
        *(e.created_by_id for e in entries), *holders,
        *(e.cash_holder_id for e in entries if e.cash_holder_id),
    })
    tournaments = await svc.load_tournaments(db)
    titles = {t.id: t.title for t in tournaments}
    by_tournament: dict[int | None, list[AccountingEntry]] = defaultdict(list)
    for e in entries:
        by_tournament[e.tournament_id].append(e)
    late = await svc.late_leavers(db)
    totals = svc.summarize(entries)
    balance = totals.cash
    moves = []
    for e in entries:
        if not e.is_paid or not e.amount or e.from_balance or e.ziina_account or e.at_reception:
            continue
        moves.append({
            **_entry(e),
            "tournament": titles.get(e.tournament_id or 0),
            "author": names.get(e.created_by_id),
            "holder": names.get(e.cash_holder_id or 0),
            "balance": balance,  # in the box after this entry
        })
        balance += e.amount if e.kind in (svc.EXPENSE, svc.PAYOUT) else -e.amount
    return {
        "total": totals.cash,
        "ziina": _ziina(totals),
        "reception": totals.reception,
        # What each admin took from the players; expenses are not subtracted here.
        "taken_by": [
            {"id": who, "name": names.get(who, "удалённый профиль") if who else None, "total": total}
            for who, total in {**holders, **totals.taken_by}.items()
            if who or total
        ],
        # Part of the box that still belongs to the players.
        "on_balances": sum((await _balances(db)).values()),
        "to_receive": totals.income_pending
        + sum(svc.summarize(by_tournament[t.id], t, late.get(t.id, ())).debt for t in tournaments),
        "to_pay": totals.unpaid,
        "pending": [
            {**_entry(e), "tournament": titles.get(e.tournament_id or 0)}
            for e in entries
            if not e.is_paid
        ],
        "moves": moves,
    }


@router.get("/changes")
async def changes(
    _: User = Depends(accounting_user), db: AsyncSession = Depends(get_db)
) -> list[dict[str, Any]]:
    """Corrections of what had been written down: who, when, what it was before."""
    rows = (await db.scalars(
        select(AccountingChange).order_by(AccountingChange.id.desc()).limit(200)
    )).all()
    names = await svc.user_names(db, (c.actor_id for c in rows))
    titles = {t.id: t.title for t in await svc.load_tournaments(db)}
    return [
        {
            "id": c.id,
            "action": c.action,
            "before": c.before,
            "after": c.after,
            "tournament_before": titles.get(c.before.get("tournament_id") or 0),
            "tournament_after": titles.get((c.after or {}).get("tournament_id") or 0),
            "author": names.get(c.actor_id),
            "created_at": c.created_at,
        }
        for c in rows
    ]


_KIND_RU = {
    "fee": "Взнос", "income": "Доход", "expense": "Расход",
    "deposit": "Пополнение баланса", "payout": "Возврат с баланса",
}
_CATEGORY_RU = {
    "courts": "Корты", "balls": "Мячи", "prizes": "Призы",
    "photo": "Фото и видео", "food": "Вода и еда", "other": "Другое",
}


def _cell(value: str) -> str:
    """Keep Excel from running a name like "=cmd()" as a formula."""
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


@router.get("/export.csv")
async def export_csv(
    tournament_id: int | None = None,
    _: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    entries = await svc.load_entries(db, tournament_id)
    names = await svc.user_names(db, {
        *(e.created_by_id for e in entries),
        *(e.cash_holder_id for e in entries if e.cash_holder_id),
    })
    titles = {t.id: t.title for t in await svc.load_tournaments(db)}

    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow([
        "Дата", "Турнир", "Тип", "Категория", "Описание", "Сумма, AED",
        "Оплачено", "Чек", "Кто записал", "Кто принял наличные",
    ])
    for e in reversed(entries):
        writer.writerow([
            e.occurred_on.strftime("%d.%m.%Y"),
            _cell(titles.get(e.tournament_id or 0, "")),
            "Взнос с баланса" if e.from_balance
            else "Взнос, бесплатная игра" if e.free_grant_id
            else f"{_KIND_RU[e.kind]}, {settings.ziina_name(e.ziina_account)}" if e.ziina_account
            else f"{_KIND_RU[e.kind]}, на ресепшене" if e.at_reception
            else _KIND_RU[e.kind],
            _CATEGORY_RU.get(e.category, "") if e.kind == svc.EXPENSE else "",
            _cell(e.title),
            f"{e.amount / 100:.2f}".replace(".", ","),
            "да" if e.is_paid else "нет",
            "да" if e.has_receipt else "",
            _cell(names.get(e.created_by_id, "удалён")),
            _cell(names.get(e.cash_holder_id, "удалён")) if e.cash_holder_id else "",
        ])
    return Response(
        "\ufeff" + buffer.getvalue(),  # BOM: Excel then reads Cyrillic correctly
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="bloom-{svc.today()}.csv"',
            "Cache-Control": "no-store",
        },
    )
