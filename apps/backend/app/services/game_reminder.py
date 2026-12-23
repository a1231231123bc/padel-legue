"""A reminder to every player shortly before the game: when, where and, for those
who have not paid, how to pay.

Sent once per game, ``game_reminder_hours`` before the start; moving the game to
another time makes it due again. Who signs up later has just read all of this.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from html import escape

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.domains.accounting.service import (
    discounted_fils,
    fees_left,
    player_price_fils,
    price_fils,
    tournament_day,
)
from app.domains.payments.accounts import pay_link
from app.domains.payments.services.free_games import free_games_for
from app.domains.payments.services.receipts import under_review
from app.domains.tournaments.timeutil import tournament_start_utc
from app.i18n import lang_of, tr
from app.models.tournament import (
    ParticipantStatus,
    Tournament,
    TournamentParticipant,
    TournamentStatus,
)
from app.repositories.court import CourtRepository
from app.services.attendance import has_chat, not_at_night, when_text
from app.services.notifications import enqueue_telegram_message
from app.services.telegram_notifications import tournament_deep_link

# After a long outage a reminder in the last minutes only disturbs.
_TOO_LATE = timedelta(minutes=20)
_MAPS = re.compile(r"https://(?:maps\.app\.goo\.gl|goo\.gl/maps|(?:www\.)?google\.com/maps|maps\.google\.com)\S+")


# The club's page has the usual price typed in; the app can't change it.
OTHER_SUM_ON_PAGE = (
    "У вас скидка. Если на странице оплаты стоит другая сумма, заплатите {amount} AED "
    "наличными на месте."
)


def remind_at(start: datetime) -> datetime | None:
    if settings.game_reminder_hours <= 0:
        return None
    return not_at_night(start - timedelta(hours=settings.game_reminder_hours), start)


def _text(
    t: Tournament, lang: str | None, *, maps_url: str | None, due: int, link: str | None,
    checking: bool, cash: bool, free_game: bool = False, discount: bool = False,
) -> str:
    lines = [
        tr("⏰ Скоро игра: <b>{title}</b>", lang, title=escape(t.title)),
        f"📅 {when_text(t, lang)}",
    ]
    if venue := (t.venue_name or "").strip():
        name = escape(venue)
        lines.append(f'📍 <a href="{escape(maps_url)}">{name}</a>' if maps_url else f"📍 {name}")
    if due:
        amount = f"{due / 100:.10g}"
        lines += ["", tr("💳 Взнос {amount} AED ещё не оплачен.", lang, amount=amount)]
        if checking:
            lines[-1] = tr("💳 Организатор проверяет вашу оплату.", lang)
        elif free_game:
            lines.append(tr(
                "🎁 У вас есть бесплатная игра. Откройте турнир и нажмите «Использовать бесплатную игру».",
                lang,
            ))
        elif cash and link:
            lines[-1] = tr("💵 Взнос {amount} AED: вы выбрали наличные на месте.", lang, amount=amount)
        elif link:
            lines.append(tr(
                "Оплатите по кнопке и пришлите сюда скриншот чека. Можно и наличными на месте.", lang
            ))
            if discount:
                lines.append(tr(OTHER_SUM_ON_PAGE, lang, amount=amount))
        else:
            lines.append(tr("Оплатить можно на месте.", lang))
    return "\n".join(lines)


def _keyboard(t: Tournament, lang: str | None, link: str | None) -> dict:
    game = {"text": tr("Открыть турнир", lang), "url": tournament_deep_link(t.entry_code)}
    if not link:
        return {"inline_keyboard": [[game]]}
    paid = {"text": tr("Я оплатил(а)", lang), "callback_data": f"rcpt:paid:{t.entry_code}"[:64]}
    cash = {"text": tr("Наличными на месте", lang), "callback_data": f"rcpt:cash:{t.entry_code}"[:64]}
    return {"inline_keyboard": [[{"text": tr("Оплатить", lang), "url": link}, paid], [cash], [game]]}


async def _remind(db: AsyncSession, t: Tournament) -> int:
    price = price_fils(t)
    left = await fees_left(db, t) if price else {}
    free = await free_games_for(db, tournament_day(t)) if price else {}
    reviewing = await under_review(db, t.id)
    link = pay_link(t)
    court = await CourtRepository(db).get_by_name(t.venue_name or "")
    in_text = _MAPS.search(t.description or "")
    maps_url = (court.maps_url if court else None) or (in_text[0] if in_text else None)
    sent = 0
    for p in t.participants:
        if p.status != ParticipantStatus.confirmed.value or not has_chat(p.user):
            continue
        lang = lang_of(p.user)
        due = left.get(p.user_id, player_price_fils(t, p.user_id))
        checking = p.user_id in reviewing
        await enqueue_telegram_message(
            db,
            chat_id=p.user.telegram_id,
            text=_text(t, lang, maps_url=maps_url, due=due, link=link, checking=checking,
                       cash=p.pays_cash, discount=discounted_fils(t, p.user_id) is not None,
                       # Covers only a whole fee, not the rest of one paid in parts.
                       free_game=p.user_id not in left and free.get(p.user_id, 0) > 0),
            parse_mode="HTML",
            reply_markup=_keyboard(t, lang, link if due and not checking and not p.pays_cash else None),
        )
        sent += 1
    return sent


async def process_game_reminders(db: AsyncSession, now: datetime | None = None) -> int:
    """One scheduler tick; the caller commits. Returns the number of messages.

    Rows are locked, so parallel workers don't send twice.
    """
    now = now or datetime.now(UTC)
    if settings.game_reminder_hours <= 0:
        return 0
    games = (await db.scalars(
        select(Tournament)
        .options(selectinload(Tournament.participants).selectinload(TournamentParticipant.user))
        .where(
            Tournament.status == TournamentStatus.registration,
            Tournament.reminded_at.is_(None),
        )
        .with_for_update(of=Tournament, skip_locked=True)
    )).all()
    sent = 0
    for t in games:
        start = tournament_start_utc(t.date, t.start_time)
        moment = remind_at(start) if start else None
        if moment is None or start is None or not moment <= now < start - _TOO_LATE:
            continue
        t.reminded_at = now
        sent += await _remind(db, t)
    return sent
