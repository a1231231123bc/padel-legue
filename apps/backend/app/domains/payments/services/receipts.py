"""Paying by the club's Ziina link: the player sends the bot a receipt.

When the amount, currency and date on the receipt are right and nobody has sent
it before, the fee is recorded at once; otherwise an admin decides. A picture
can be forged, so the admins get every receipt and can undo a recorded fee.

An accepted receipt becomes an ordinary ``Payment``, so leaving, cancelling and
the books work exactly as for a card payment. Lock order: player, book, payment.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from html import escape
from uuid import uuid4

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.domains.accounting.models import AccountingBook, AccountingEntry, EntryKind, LateLeave
from app.domains.accounting.service import lock_book, price_fils, today
from app.domains.payments.accounts import game_account, link_account
from app.domains.payments.models.payment import Payment, PaymentStatus
from app.domains.payments.models.receipt import PaymentReceipt, ReceiptStatus
from app.domains.payments.receipt_text import Receipt, is_recent, read_receipt, same_name
from app.domains.payments.services.balance import fee_left, remove_payment_fees
from app.domains.payments.services.card_payment import (
    CURRENCY,
    cover_fee,
    one_checkout_at_a_time,
)
from app.i18n import Msg, lang_of, tr
from app.models.tournament import (
    ParticipantStatus,
    Tournament,
    TournamentParticipant,
    TournamentStatus,
)
from app.models.user import User, UserRole
from app.services.notifications import enqueue_telegram_message
from app.services.outbox import enqueue
from app.services.roster_notices import game_admins
from app.services.telegram_notifications import human_date

# Receipts for older games go through an admin by hand.
OLDEST_GAME = timedelta(days=30)
MAX_CHOICES = 8


class ReceiptError(Exception):
    """The receipt can't be handled; the text is for the person who tried."""


@dataclass(frozen=True)
class SentFile:
    file_id: str
    kind: str  # photo, document
    sha256: str
    text: str  # recognised on it


@dataclass(frozen=True)
class Outcome:
    text: str  # the bot's answer to the player
    choices: tuple[tuple[str, str], ...] = ()  # buttons: label, callback data
    paid: tuple[int, int] | None = None  # (user, tournament): their "pay" message is out of date


def _aed(fils: int) -> str:
    return f"{fils / 100:.10g}"


def _when(tournament: Tournament, lang: str | None) -> str:
    return human_date(tournament.date, lang, weekday=False)


async def _unpaid_games(db: AsyncSession, user_id: int) -> list[Tournament]:
    """Games the player owes for that are paid by the link, the nearest first."""
    places = select(TournamentParticipant.tournament_id).where(
        TournamentParticipant.user_id == user_id,
        TournamentParticipant.status.in_(
            (ParticipantStatus.confirmed.value, ParticipantStatus.invited.value)
        ),
    )
    late = select(LateLeave.tournament_id).where(LateLeave.user_id == user_id)
    closed = select(AccountingBook.tournament_id).where(AccountingBook.closed_at.is_not(None))
    games = (await db.scalars(
        select(Tournament)
        .where(
            or_(Tournament.id.in_(places), Tournament.id.in_(late)),
            Tournament.id.not_in(closed),
            Tournament.status.in_(
                (TournamentStatus.registration, TournamentStatus.active, TournamentStatus.completed)
            ),
            Tournament.date >= (today() - OLDEST_GAME).isoformat(),
        )
        .order_by(Tournament.date, Tournament.start_time, Tournament.id)
    )).all()
    return [
        t for t in games
        if link_account(t) and (price := price_fils(t)) and await fee_left(db, t, user_id, price)
    ]


async def submit(db: AsyncSession, player: User, file: SentFile) -> Outcome:
    """A receipt has arrived. Several sent at once are handled one by one."""
    await one_checkout_at_a_time(db, f"receipt:{player.id}")
    lang = lang_of(player)
    games = await _unpaid_games(db, player.id)
    if not games:
        return Outcome(tr(
            "У вас нет игр, за которые нужно прислать чек. Если вы уже заплатили, напишите организатору.",
            lang,
        ))
    receipt = PaymentReceipt(
        user_id=player.id,
        status=ReceiptStatus.which_game.value,
        file_id=file.file_id,
        file_kind=file.kind,
        sha256=file.sha256,
        found=_dump(read_receipt(file.text, today())),
        problems=[],
    )
    db.add(receipt)
    await db.flush()
    if len(games) == 1:
        return await _check(db, receipt, player, games[0])
    return Outcome(
        tr("За какую игру этот чек?", lang),
        tuple(
            (f"{_when(t, lang)}, {t.title}"[:60], f"rcpt:game:{receipt.id}:{t.id}")
            for t in games[:MAX_CHOICES]
        ),
    )


async def claim(db: AsyncSession, player: User, tournament: Tournament) -> Outcome:
    """«Я оплатил» without a receipt: an admin looks into Ziina and confirms."""
    await one_checkout_at_a_time(db, f"receipt:{player.id}")
    lang = lang_of(player)
    if tournament.id not in {t.id for t in await _unpaid_games(db, player.id)}:
        raise ReceiptError(tr("За эту игру платить уже не нужно"))
    if await under_review(db, tournament.id, player.id):
        return Outcome(tr("Организатор уже проверяет вашу оплату.", lang))
    receipt = PaymentReceipt(
        user_id=player.id,
        tournament_id=tournament.id,
        status=ReceiptStatus.review.value,
        file_id="",
        file_kind="none",
        sha256="",
        found=_dump(Receipt()),
        problems=[],
    )
    db.add(receipt)
    await db.flush()
    due = await fee_left(db, tournament, player.id, price_fils(tournament))
    await _tell_admins(db, receipt, player, tournament, due, [])
    return Outcome(tr(
        "Спасибо! Организатор проверит оплату, и я пришлю ответ. "
        "Быстрее будет, если прислать сюда скриншот чека.",
        lang,
    ))


async def pay_in_cash(db: AsyncSession, player: User, tournament: Tournament) -> Outcome:
    """«Наличными на месте»: remembered for the admins, the fee stays due."""
    await one_checkout_at_a_time(db, f"receipt:{player.id}")
    lang = lang_of(player)
    if tournament.id not in {t.id for t in await _unpaid_games(db, player.id)}:
        raise ReceiptError(tr("За эту игру платить уже не нужно"))
    if await under_review(db, tournament.id, player.id):
        return Outcome(tr("Организатор уже проверяет вашу оплату.", lang))
    await db.execute(
        update(TournamentParticipant)
        .where(
            TournamentParticipant.tournament_id == tournament.id,
            TournamentParticipant.user_id == player.id,
        )
        .values(pays_cash=True)
    )
    due = await fee_left(db, tournament, player.id, price_fils(tournament))
    return Outcome(tr(
        "Хорошо, {amount} AED наличными на месте. Передумаете, оплатите по ссылке.",
        lang, amount=_aed(due),
    ))


async def under_review(
    db: AsyncSession, tournament_id: int, user_id: int | None = None
) -> set[int]:
    """Players whose payment for the game waits for an admin."""
    query = select(PaymentReceipt.user_id).where(
        PaymentReceipt.tournament_id == tournament_id,
        PaymentReceipt.status == ReceiptStatus.review.value,
    )
    if user_id is not None:
        query = query.where(PaymentReceipt.user_id == user_id)
    return set((await db.scalars(query)).all())


async def choose_game(db: AsyncSession, player: User, receipt_id: int, tournament_id: int) -> Outcome:
    await one_checkout_at_a_time(db, f"receipt:{player.id}")
    receipt = await db.get(PaymentReceipt, receipt_id, populate_existing=True)
    if receipt is None or receipt.user_id != player.id:
        raise ReceiptError(tr("Чек не найден"))
    if receipt.status != ReceiptStatus.which_game.value:
        raise ReceiptError(tr("Этот чек уже обработан"))
    game = next((t for t in await _unpaid_games(db, player.id) if t.id == tournament_id), None)
    if game is None:
        raise ReceiptError(tr("За эту игру платить уже не нужно"))
    return await _check(db, receipt, player, game)


def _dump(found: Receipt) -> dict:
    return {**asdict(found), "dates": [d.isoformat() for d in found.dates]}


def _load(found: dict) -> Receipt:
    return Receipt(**{**found, "dates": [date.fromisoformat(d) for d in found["dates"]]})


def _mismatches(found: Receipt, due: int, now: date, payee: str = "") -> list[Msg]:
    problems = []
    if due not in found.amounts.get(CURRENCY, []):
        others = [c for c, values in found.amounts.items() if c != CURRENCY and due in values]
        if others:
            problems.append(Msg("валюта {got} вместо AED", got=others[0]))
        elif found.amounts.get(CURRENCY):
            got = ", ".join(_aed(a) for a in found.amounts[CURRENCY][:3])
            problems.append(Msg("на чеке {got} AED, а нужно {due} AED", got=got, due=_aed(due)))
        elif found.amounts:
            got = ", ".join(f"{_aed(v[0])} {c}" for c, v in found.amounts.items())
            problems.append(Msg("на чеке {got}, а нужно {due} AED", got=got, due=_aed(due)))
        elif due in found.bare:
            problems.append(Msg("сумма верная, валюта не читается"))
        else:
            problems.append(Msg("сумма не читается"))
    if not any(is_recent(d, now) for d in found.dates):
        # A day-first and a month-first reading of the same date: show the likelier one.
        past = [d for d in found.dates if d <= now]
        problems.append(
            Msg("дата на чеке {day}", day=max(past).strftime("%d.%m.%Y")) if past
            else Msg("дата не читается")
        )
    if payee and not found.payee:
        problems.append(Msg("не видно, кому заплатили"))
    elif payee and found.payee and not same_name(payee, found.payee):
        problems.append(Msg("получатель «{name}»", name=found.payee))
    if found.not_paid:
        problems.append(Msg("на чеке есть слово «{word}»", word=found.not_paid))
    return problems


async def _seen_before(db: AsyncSession, receipt: PaymentReceipt) -> Msg | None:
    """The same file, or the same payment number, on another receipt."""
    since = datetime.now(UTC) - timedelta(days=60)
    earlier = (await db.scalars(
        select(PaymentReceipt)
        .where(
            PaymentReceipt.id != receipt.id,
            PaymentReceipt.status != ReceiptStatus.which_game.value,
            PaymentReceipt.file_kind != "none",
            or_(PaymentReceipt.sha256 == receipt.sha256, PaymentReceipt.created_at >= since),
        )
        .order_by(PaymentReceipt.id.desc())
    )).all()
    numbers = set(receipt.found["references"])
    for other in earlier:
        if other.sha256 == receipt.sha256 or numbers & set(other.found["references"]):
            sender = await db.get(User, other.user_id)
            return Msg("такой чек уже присылали: {name}", name=sender.full_name if sender else "?")
    return None


async def _check(
    db: AsyncSession, receipt: PaymentReceipt, player: User, tournament: Tournament
) -> Outcome:
    lang = lang_of(player)
    # Two players may send the same receipt at the same moment.
    await one_checkout_at_a_time(db, "receipts")
    waiting = await db.scalar(
        select(PaymentReceipt.id).where(
            PaymentReceipt.user_id == player.id,
            PaymentReceipt.tournament_id == tournament.id,
            PaymentReceipt.status == ReceiptStatus.review.value,
            PaymentReceipt.sha256 == receipt.sha256,
        ).limit(1)
    )
    if waiting:
        await db.delete(receipt)
        await db.flush()
        return Outcome(tr("Этот чек уже у организатора на проверке.", lang))
    due = await fee_left(db, tournament, player.id, price_fils(tournament))
    account = link_account(tournament)
    assert account is not None
    problems = _mismatches(_load(receipt.found), due, today(), account.payee)
    if seen := await _seen_before(db, receipt):
        problems.append(seen)
    receipt.tournament_id = tournament.id
    receipt.problems = [p.render("ru") for p in problems]
    receipt.status = ReceiptStatus.review.value
    if not problems and await _record(db, receipt, tournament, decided_by=None):
        await _tell_admins(db, receipt, player, tournament, due, problems)
        return Outcome(
            tr("✅ Чек принят, взнос за «{title}» оплачен.", lang, title=tournament.title),
            paid=(player.id, tournament.id),
        )
    await _tell_admins(db, receipt, player, tournament, due, problems)
    text = tr("Чек получен. Организатор проверит его, и я пришлю ответ.", lang)
    if problems:
        text += "\n\n" + tr("Что не сошлось: {list}.", lang, list="; ".join(p.render(lang) for p in problems))
    return Outcome(text)


async def _record(
    db: AsyncSession, receipt: PaymentReceipt, tournament: Tournament, decided_by: int | None
) -> bool:
    """Mark the fee as paid to the game's Ziina. False: there is nothing to pay any more."""
    book = await lock_book(db, tournament.id)
    await db.refresh(tournament)
    due = await fee_left(db, tournament, receipt.user_id, price_fils(tournament))
    if book.closed_at or not due:
        return False
    payment = Payment(
        tournament_id=tournament.id,
        user_id=receipt.user_id,
        ziina_intent_id=f"receipt-{receipt.id}-{int(datetime.now(UTC).timestamp())}",
        ziina_account=game_account(tournament),
        amount=due,
        wallet_amount=0,
        currency=CURRENCY,
        status=PaymentStatus.created,
    )
    if not await cover_fee(db, payment, tournament):
        return False
    payment.status = PaymentStatus.completed
    payment.paid_at = datetime.now(UTC)
    db.add(payment)
    await db.flush()
    receipt.payment_id = payment.id
    receipt.status = ReceiptStatus.accepted.value
    receipt.decided_by_id = decided_by
    receipt.decided_at = datetime.now(UTC)
    # «Я оплатил» or an unclear receipt sent before this one: nothing left to decide.
    await db.execute(
        update(PaymentReceipt)
        .where(
            PaymentReceipt.id != receipt.id,
            PaymentReceipt.user_id == receipt.user_id,
            PaymentReceipt.tournament_id == tournament.id,
            PaymentReceipt.status == ReceiptStatus.review.value,
        )
        .values(
            status=ReceiptStatus.accepted.value,
            decided_by_id=decided_by,
            decided_at=receipt.decided_at,
        )
    )
    return True


async def _tell_admins(
    db: AsyncSession, receipt: PaymentReceipt, player: User, tournament: Tournament,
    due: int, problems: list[Msg],
) -> None:
    accepted = receipt.status == ReceiptStatus.accepted.value
    account = settings.ziina_name(game_account(tournament))
    link = link_account(tournament)
    link_payee = link.payee if link else ""  # already compared with the receipt
    organizer = await db.get(User, tournament.organizer_id)
    for admin in await game_admins(db, organizer):
        if not admin.telegram_id or admin.telegram_id <= 0:
            continue
        lang = lang_of(admin)
        lines = [
            tr("✅ Чек сошёлся, взнос отмечен", lang) if accepted
            else tr("🧾 Проверьте чек", lang) if receipt.file_id
            else tr("💬 Игрок нажал «Я оплатил», чека нет. Проверьте в Ziina", lang),
            f"<b>{escape(player.full_name)}</b>, {_aed(due)} AED, {escape(account)}",
            f"🎾 {escape(tournament.title[:100])}, {escape(_when(tournament, lang))}",
        ]
        if (payee := receipt.found.get("payee")) and not link_payee:
            lines.append(tr("Получатель на чеке: {name}", lang, name=escape(payee)))
        if problems:
            lines += ["", tr("Не сошлось:", lang), *(f"• {escape(p.render(lang)[:150])}" for p in problems)]
        actions = (("undo", "Отменить"),) if accepted else (("accept", "Принять"), ("reject", "Отклонить"))
        text = "\n".join(lines)
        buttons = {"inline_keyboard": [[
            {"text": tr(label, lang), "callback_data": f"rcpt:{action}:{receipt.id}"}
            for action, label in actions
        ]]}
        if not receipt.file_id:
            await enqueue_telegram_message(
                db, chat_id=admin.telegram_id, text=text, parse_mode="HTML", reply_markup=buttons
            )
            continue
        await enqueue(db, kind="telegram.sendFile", payload={
            "chat_id": admin.telegram_id,
            "file_id": receipt.file_id,
            "file_kind": receipt.file_kind,
            "caption": text,
            "parse_mode": "HTML",
            "silent": accepted,
            "reply_markup": buttons,
        })


async def decide(db: AsyncSession, admin: User, receipt_id: int, action: str) -> Outcome:
    """An admin's button under a receipt. The answer goes under the picture."""
    receipt = await db.get(PaymentReceipt, receipt_id)
    tournament = receipt and await db.scalar(
        select(Tournament)
        .where(Tournament.id == receipt.tournament_id)
        .options(selectinload(Tournament.organizer))
    )
    if receipt is None or tournament is None:
        raise ReceiptError(tr("Чек не найден"))
    if not admin.is_active or not (
        admin.acting_role in (UserRole.admin.value, UserRole.superadmin.value)
        or admin.id == tournament.organizer_id
    ):
        raise ReceiptError(tr("Решать по чекам могут только админы"))
    await one_checkout_at_a_time(db, f"receipt:{receipt.user_id}")
    await db.refresh(receipt, with_for_update=True)

    expected = ReceiptStatus.accepted if action == "undo" else ReceiptStatus.review
    if receipt.status != expected.value:
        who = await db.get(User, receipt.decided_by_id) if receipt.decided_by_id else None
        name = who.full_name if who else tr("бот")
        raise ReceiptError(
            tr("Чек уже принят: {name}", name=name)
            if receipt.status == ReceiptStatus.accepted.value
            else tr("Чек уже отклонён: {name}", name=name)
        )
    player = await db.get(User, receipt.user_id)
    assert player is not None
    lang, title = lang_of(player), tournament.title
    paid = None
    if action == "accept":
        if not await _record(db, receipt, tournament, decided_by=admin.id):
            raise ReceiptError(tr(
                "Взнос уже отмечен, учёт закрыт или игрок не в игре. Проверьте взносы в бухгалтерии."
            ))
        answer = tr("✅ Принял(а) {name}", name=admin.full_name)
        reply = tr("✅ Оплата подтверждена, взнос за «{title}» засчитан.", lang, title=title)
        paid = (player.id, tournament.id)
    else:
        if action == "undo":
            await _undo(db, receipt, admin)
        receipt.status = ReceiptStatus.rejected.value
        receipt.decided_by_id = admin.id
        receipt.decided_at = datetime.now(UTC)
        answer = tr("❌ Отклонил(а) {name}", name=admin.full_name)
        reply = tr(
            "❌ Организатор не подтвердил оплату за «{title}», взнос не засчитан. "
            "Проверьте оплату и пришлите чек ещё раз или напишите организатору.",
            lang, title=title,
        )
    if player.telegram_id and player.telegram_id > 0:
        await enqueue_telegram_message(db, chat_id=player.telegram_id, text=reply)
    return Outcome(answer, paid=paid)


async def record_by_admin(
    db: AsyncSession, *, tournament_id: int, player: User, amount: int, account: int,
    admin_id: int, request_id: str | None,
) -> AccountingEntry:
    """An admin saw the money on Ziina and marks the fee in the books, without a receipt.

    The caller holds the tournament's book and has checked that the fee is due.
    """
    now = datetime.now(UTC)
    db.add(Payment(
        tournament_id=tournament_id,
        user_id=player.id,
        ziina_intent_id=f"receipt-by-hand-{uuid4().hex}",
        ziina_account=account,
        amount=amount,
        wallet_amount=0,
        currency=CURRENCY,
        status=PaymentStatus.completed,
        paid_at=now,
    ))
    entry = AccountingEntry(
        kind=EntryKind.fee.value,
        tournament_id=tournament_id,
        category="other",
        title=player.full_name,
        amount=amount,
        player_id=player.id,
        is_paid=True,
        ziina_account=account,
        occurred_on=today(),
        created_by_id=admin_id,
        request_id=request_id,
    )
    db.add(entry)
    await db.flush()
    return entry


def is_by_link(payment: Payment) -> bool:
    return payment.ziina_intent_id.startswith("receipt-")


async def undo_in_books(db: AsyncSession, payment: Payment, admin_id: int) -> None:
    """The fee was marked by mistake: nothing goes to the balance, as with cash.

    The caller holds the tournament's book and the payment.
    """
    await remove_payment_fees(db, payment, admin_id)
    payment.status = PaymentStatus.cancelled
    await db.execute(
        update(PaymentReceipt)
        .where(PaymentReceipt.payment_id == payment.id)
        .values(
            status=ReceiptStatus.rejected.value,
            decided_by_id=admin_id,
            decided_at=datetime.now(UTC),
        )
    )


async def _undo(db: AsyncSession, receipt: PaymentReceipt, admin: User) -> None:
    """The money never came: the fee is due again, nothing goes to the balance."""
    assert receipt.tournament_id is not None
    book = await lock_book(db, receipt.tournament_id)
    payment = await db.get(
        Payment, receipt.payment_id, with_for_update=True, populate_existing=True
    )
    if book.closed_at:
        raise ReceiptError(tr("Учёт этой игры закрыт, сначала откройте его"))
    if payment is None or payment.status != PaymentStatus.completed:
        raise ReceiptError(tr(
            "Этот взнос уже вернули на баланс игрока. Спишите его в разделе «Балансы»."
        ))
    await remove_payment_fees(db, payment, admin.id)
    payment.status = PaymentStatus.cancelled
