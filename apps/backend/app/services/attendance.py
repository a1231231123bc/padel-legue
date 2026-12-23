"""Attendance confirmation before a tournament.

1. ``attendance_confirm_hours`` before the start every player gets a DM with
   "Буду" / "Не смогу". Anyone who signs up after that moment counts as
   confirmed: they have just said they are coming.
2. ``attendance_report_hours`` before the start the players who have not
   answered are listed in a DM to the organizer. The community chat gets nothing.

With ``attendance_auto_confirm_hours`` set there is no list: at that moment the
silent players become confirmed. The organizer hears only about those who refuse.

Nobody is removed automatically: that decision stays with the organizer.
Neither message is sent at night, see ``ask_at`` and ``report_at``.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from html import escape

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.domains.tournaments.timeutil import tournament_start_utc, tournament_tz
from app.i18n import lang_of, tr
from app.models.tournament import (
    ParticipantStatus,
    Tournament,
    TournamentParticipant,
    TournamentStatus,
)
from app.models.user import User
from app.services.notifications import enqueue_telegram_message
from app.services.telegram_notifications import tournament_deep_link

logger = logging.getLogger(__name__)

_NIGHT_STARTS = 22  # local hour
_NIGHT_ENDS = 8
_EVENING = 21
#: Players get at least this long to answer before they are listed.
_MIN_TIME_TO_ANSWER = timedelta(minutes=30)


def ask_at(start: datetime) -> datetime | None:
    """When to ask for confirmation; a night-time moment moves to the evening before."""
    if settings.attendance_confirm_hours <= 0:
        return None
    local = (start - timedelta(hours=settings.attendance_confirm_hours)).astimezone(tournament_tz())
    if local.hour < _NIGHT_ENDS:
        local -= timedelta(days=1)
    elif local.hour < _NIGHT_STARTS:
        return local.astimezone(UTC)
    return local.replace(hour=_EVENING, minute=0, second=0, microsecond=0).astimezone(UTC)


def report_at(start: datetime) -> datetime | None:
    """When to list unconfirmed players; not before 08:00 unless the start is that early."""
    if settings.attendance_confirm_hours <= 0 or settings.attendance_report_hours <= 0:
        return None
    return not_at_night(start - timedelta(hours=settings.attendance_report_hours), start)


def not_at_night(moment: datetime, start: datetime) -> datetime:
    """Move a moment before 08:00 to 08:00, or to an hour before an earlier start."""
    local = moment.astimezone(tournament_tz())
    if local.hour < _NIGHT_ENDS:
        morning = local.replace(hour=_NIGHT_ENDS, minute=0, second=0, microsecond=0).astimezone(UTC)
        moment = max(moment, min(morning, start - timedelta(hours=1)))
    return moment


def confirmation_is_due(tournament: Tournament, now: datetime | None = None) -> bool:
    """True once players of this tournament are being asked to confirm."""
    start = tournament_start_utc(tournament.date, tournament.start_time)
    moment = ask_at(start) if start else None
    return moment is not None and (now or datetime.now(UTC)) >= moment


def attendance_keyboard(entry_code: str, lang: str | None = None) -> dict:
    return {
        "inline_keyboard": [[
            {"text": tr("✅ Буду", lang), "callback_data": f"attend:yes:{entry_code}"},
            {"text": tr("❌ Не смогу", lang), "callback_data": f"attend:no:{entry_code}"},
        ]]
    }


def has_chat(user: User | None) -> bool:
    # Players added by hand and test bots have a non-positive telegram_id.
    return bool(user and user.telegram_id and user.telegram_id > 0)


def _mention(user: User) -> str:
    return f'<a href="tg://user?id={user.telegram_id}">{escape(user.full_name)}</a>'


def when_text(tournament: Tournament, lang: str | None) -> str:
    try:
        day = datetime.strptime(tournament.date, "%Y-%m-%d").strftime("%d.%m")
    except ValueError:
        day = tournament.date
    return tr("{day} в {time}", lang, day=day, time=(tournament.start_time or "")[:5])


def _ask_text(tournament: Tournament, lang: str | None) -> str:
    lines = [
        tr("⏰ Скоро игра: <b>{title}</b>", lang, title=escape(tournament.title)),
        f"📅 {when_text(tournament, lang)}",
    ]
    if (tournament.venue_name or "").strip():
        lines.append(f"📍 {escape(tournament.venue_name.strip())}")
    lines += ["", tr("Подтвердите, что придёте.", lang)]
    return "\n".join(lines)


async def _ask(db: AsyncSession, tournament: Tournament, now: datetime) -> int:
    asked = 0
    for p in tournament.participants:
        if (
            p.status != ParticipantStatus.confirmed.value
            or p.attendance_confirmed_at
            or p.attendance_requested_at
            or not has_chat(p.user)
        ):
            continue
        await enqueue_telegram_message(
            db,
            chat_id=p.user.telegram_id,
            text=_ask_text(tournament, lang_of(p.user)),
            parse_mode="HTML",
            reply_markup=attendance_keyboard(tournament.entry_code, lang_of(p.user)),
        )
        p.attendance_requested_at = now
        asked += 1
    return asked


async def _report(db: AsyncSession, tournament: Tournament, start: datetime, now: datetime) -> bool:
    """List unconfirmed players once. Returns False while they still have time to answer."""
    pending = [
        p for p in tournament.participants
        # ``invited`` players hold a place too and have not answered either.
        if p.status in (ParticipantStatus.confirmed.value, ParticipantStatus.invited.value)
        and not p.attendance_confirmed_at
    ]
    reachable = [p for p in pending if has_chat(p.user)]
    just_asked = any(
        p.attendance_requested_at and now - p.attendance_requested_at < _MIN_TIME_TO_ANSWER
        for p in reachable
    )
    if just_asked and start - now > _MIN_TIME_TO_ANSWER:
        return False

    tournament.attendance_reported_at = now
    organizer = tournament.organizer
    lang = lang_of(organizer)
    header = f"⚠️ <b>{escape(tournament.title)}</b>, {when_text(tournament, lang)}"

    by_hand = [p for p in pending if p.user and not has_chat(p.user)]
    if (reachable or by_hand) and has_chat(organizer):
        lines = [header]
        if reachable:
            lines += [tr("Не подтвердили участие:", lang), *(f"• {_mention(p.user)}" for p in reachable)]
        if by_hand:
            lines += [
                tr("Без Telegram, бот их не спрашивал:", lang),
                *(f"• {escape(p.user.full_name)}" for p in by_hand),
            ]
        await enqueue_telegram_message(
            db,
            chat_id=organizer.telegram_id,
            text="\n".join(lines),
            parse_mode="HTML",
            button_text=tr("Открыть турнир", lang),
            button_url=tournament_deep_link(tournament.entry_code),
        )
    return True


def _auto_confirm(tournament: Tournament, now: datetime) -> None:
    for p in tournament.participants:
        # ``invited`` players never accepted their place, so silence is not a yes.
        if p.status == ParticipantStatus.confirmed.value and not p.attendance_confirmed_at:
            p.attendance_confirmed_at = now


async def process_attendance(db: AsyncSession, now: datetime | None = None) -> int:
    """One scheduler tick: ask and report where due. Caller commits.

    Returns the number of players asked. Rows are locked, so parallel
    workers don't send twice.
    """
    now = now or datetime.now(UTC)
    if settings.attendance_confirm_hours <= 0:
        return 0
    tournaments = (await db.execute(
        select(Tournament)
        .options(
            selectinload(Tournament.organizer),
            selectinload(Tournament.participants).selectinload(TournamentParticipant.user),
        )
        .where(Tournament.status == TournamentStatus.registration)
        .with_for_update(of=Tournament, skip_locked=True)
    )).scalars().all()

    asked = 0
    for t in tournaments:
        start = tournament_start_utc(t.date, t.start_time)
        if start is None or now >= start or not confirmation_is_due(t, now):
            continue
        asked += await _ask(db, t, now)
        if (auto := settings.attendance_auto_confirm_hours) > 0:
            if now >= start - timedelta(hours=auto):
                _auto_confirm(t, now)
            continue
        due = report_at(start)
        if due is not None and now >= due and t.attendance_reported_at is None:
            await _report(db, t, start, now)
    return asked


async def confirm_attendance(db: AsyncSession, tournament: Tournament, user_id: int) -> bool:
    """Record "I'm coming". Returns False if it was already recorded.

    Raises ``ValueError`` when the user can't confirm.
    """
    if tournament.status != TournamentStatus.registration:
        raise ValueError(tr("Подтверждение уже закрыто"))
    participant = next((p for p in tournament.participants if p.user_id == user_id), None)
    if participant is None:
        raise ValueError(tr("Вы не записаны на этот турнир"))
    if participant.status == ParticipantStatus.waitlisted.value:
        raise ValueError(tr("Вы в листе ожидания, место пока не освободилось"))
    if participant.status == ParticipantStatus.invited.value:
        # Answering "I'm coming" also accepts the place offered from the wait list.
        participant.status = ParticipantStatus.confirmed.value
        participant.waitlisted_at = None
    elif participant.attendance_confirmed_at:
        return False
    participant.attendance_confirmed_at = datetime.now(UTC)
    await db.flush()
    return True
