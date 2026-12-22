"""Statistics for organizers: players, sign-ups, how full the games are, delivery.

Everything is derived from data the app already keeps, so there is no history
of its own. What that means for the numbers:
- sign-ups and departures are the notifications every player gets about them;
  events of deleted games are left out;
- pressing Start in the bot is not recorded, so "the bot can write" is judged by
  the latest personal message: delivered, or refused by Telegram.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import BigInteger, case, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.domains.accounting import service as svc
from app.domains.accounting.auth import accounting_user
from app.domains.tournaments.timeutil import tournament_start_utc, tournament_tz
from app.models.notification import Notification
from app.models.outbox import Outbox, OutboxStatus
from app.models.tournament import ParticipantStatus, Tournament, TournamentStatus
from app.models.user import User, UserLevel

router = APIRouter()

EVENTS = {
    "tournament_joined": "joined",
    "tournament_join_pay": "joined",
    "tournament_join_free": "joined",
    "tournament_waitlisted": "waitlisted",
    "tournament_left": "left",
    "tournament_participant_kicked": "removed",
}
#: Telegram's answers when the player never pressed Start, or blocked the bot.
UNREACHABLE = "chat not found|initiate conversation|blocked by the user|user is deactivated"
#: A refusal closer to the start than this leaves little time to find a replacement.
LATE = timedelta(hours=24)
HELD = {TournamentStatus.active, TournamentStatus.completed}


def _local_day(moment: datetime) -> date:
    return moment.astimezone(tournament_tz()).date()


def _came_themselves(user: User) -> bool:
    """Opened the app or the bot, as opposed to being added by an organizer.

    Language and photo come only from Telegram, on the player's own visit.
    """
    return user.telegram_id > 0 and bool(user.language or user.photo_url)


def _game_of(link: str | None, codes: dict[str, int]) -> int | None:
    """The game a notification is about; the link holds its entry code."""
    return next((codes[w] for w in re.split(r"[^A-Za-z0-9]+", link or "") if w in codes), None)


async def _can_write(db: AsyncSession) -> dict[int, bool]:
    """telegram_id → was the latest personal message delivered."""
    chat = cast(Outbox.payload["chat_id"].as_string(), BigInteger)
    refused = func.coalesce(Outbox.last_error, "").regexp_match(UNREACHABLE, flags="i")
    rows = await db.execute(
        select(chat, Outbox.status == OutboxStatus.sent)
        .where(
            Outbox.kind == "telegram.sendMessage",
            chat > 0,
            (Outbox.status == OutboxStatus.sent) | refused,
        )
        .distinct(chat)
        .order_by(chat, Outbox.id.desc())
    )
    return {chat_id: delivered for chat_id, delivered in rows.all()}


async def _messages(db: AsyncSession, since: datetime | None) -> dict[str, int]:
    chat = cast(Outbox.payload["chat_id"].as_string(), BigInteger)
    refused = func.coalesce(Outbox.last_error, "").regexp_match(UNREACHABLE, flags="i")
    outcome = case(
        (Outbox.status == OutboxStatus.sent, "sent"),
        (refused, "unreachable"),
        (Outbox.attempts > 0, "failed"),
        else_="waiting",
    ).label("outcome")
    query = (
        select(outcome, func.count())
        .where(Outbox.kind == "telegram.sendMessage", chat > 0)
        .group_by(outcome)
    )
    if since:
        query = query.where(Outbox.created_at >= since)
    counts = dict((await db.execute(query)).tuples().all())
    return {key: counts.get(key, 0) for key in ("sent", "unreachable", "failed", "waiting")}


def _game(t: Tournament, events: Counter[str]) -> dict[str, Any]:
    status = Counter(p.status for p in t.participants)
    return {
        "id": t.id,
        "title": t.title,
        "date": t.date,
        "status": t.status.value,
        "players": status[ParticipantStatus.confirmed.value],
        "max_players": t.max_participants,
        "waitlist": status[ParticipantStatus.waitlisted.value]
        + status[ParticipantStatus.invited.value],
        "left": events["left"],
        "removed": events["removed"],
    }


@router.get("/stats")
async def stats(
    date_from: date | None = Query(None, alias="from"),
    _: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    today = svc.today()
    since = (
        datetime.combine(date_from, datetime.min.time(), tournament_tz()) if date_from else None
    )
    users = list((await db.scalars(select(User).where(User.is_active).order_by(User.id))).all())
    tournaments = await svc.load_tournaments(db)
    can_write = await _can_write(db)

    # ── Players ──────────────────────────────────────────────────────────────
    signed_up: set[int] = set()
    waiting: set[int] = set()  # for a game that is still ahead
    games: Counter[int] = Counter()
    for t in tournaments:
        if t.status in HELD:
            games.update(u.id for u in svc.confirmed(t))
        if t.status != TournamentStatus.cancelled:
            signed_up.update(p.user_id for p in t.participants)
        if t.status == TournamentStatus.registration and (svc.tournament_day(t) or today) >= today:
            waiting.update(p.user_id for p in t.participants)

    came = [u for u in users if _came_themselves(u)]
    unreachable = []
    for u in users:
        if u.telegram_id <= 0:
            reason = "no_telegram"
        elif can_write.get(u.telegram_id) is False:
            reason = "bot_closed"
        elif not _came_themselves(u) and u.telegram_id not in can_write:
            reason = "never_came"
        else:
            continue
        unreachable.append({
            "id": u.id, "name": u.full_name, "username": u.username, "reason": reason,
            "waiting_for_game": u.id in waiting,
        })
    # Players of upcoming games first: they are the ones who miss messages.
    unreachable.sort(key=lambda r: (not r["waiting_for_game"], r["name"].lower()))
    levels = Counter(u.level for u in users)
    top = sorted((u for u in users if games[u.id]), key=lambda u: (-games[u.id], u.full_name.lower()))

    # ── Sign-ups and departures ──────────────────────────────────────────────
    codes = {t.entry_code: t.id for t in tournaments}
    starts = {t.id: tournament_start_utc(t.date, t.start_time) for t in tournaments}
    query = select(Notification.type, Notification.created_at, Notification.link_url).where(
        Notification.type.in_(EVENTS)
    )
    total: Counter[str] = Counter()
    by_day: dict[date, Counter[str]] = defaultdict(Counter)
    by_game: dict[int, Counter[str]] = defaultdict(Counter)
    for kind, created_at, link in (await db.execute(query)).all():
        game_id = _game_of(link, codes)
        if game_id is None:
            continue
        event = EVENTS[kind]
        by_game[game_id][event] += 1
        if since is None or created_at >= since:
            total[event] += 1
            by_day[_local_day(created_at)][event] += 1
            start = starts[game_id]
            if event == "left" and start and start - created_at < LATE:
                total["left_late"] += 1
    arrived = [_local_day(u.created_at) for u in came]
    for u in came:
        if since is None or u.created_at >= since:
            total["new"] += 1
            by_day[_local_day(u.created_at)]["new"] += 1

    # Days before the first event say nothing, but keep at least a week.
    first = min([*by_day, today - timedelta(days=6)])
    if date_from:
        first = max(first, date_from)
    days = [first + timedelta(days=i) for i in range((today - first).days + 1)]

    # ── Games ────────────────────────────────────────────────────────────────
    shown = [
        t for t in tournaments
        if t.status not in {TournamentStatus.draft, TournamentStatus.cancelled}
        and (not date_from or (svc.tournament_day(t) or today) >= date_from)
    ]
    rows = [_game(t, by_game[t.id]) for t in shown]

    return {
        "players": {
            "total": len(users),
            "came": len(came),
            "signed_up": sum(1 for u in users if u.id in signed_up),
            "played": len(top),
            "returned": sum(1 for u in top if games[u.id] > 1),
            "can_write": sum(1 for u in users if can_write.get(u.telegram_id)),
            "women": sum(1 for u in users if u.gender == "female"),
            "men": sum(1 for u in users if u.gender == "male"),
            "levels": [{"level": lv.value, "count": levels[lv.value]} for lv in UserLevel],
            "came_without_game": sum(1 for u in came if u.id not in signed_up),
            "new_today": sum(1 for d in arrived if d == today),
            "new_week": sum(1 for d in arrived if d > today - timedelta(days=7)),
            "new_month": sum(1 for d in arrived if d > today - timedelta(days=30)),
            "unreachable": unreachable,
            "top": [{"id": u.id, "name": u.full_name, "games": games[u.id]} for u in top[:10]],
        },
        "events": {key: total[key] for key in (
            "new", "joined", "waitlisted", "left", "left_late", "removed"
        )},
        "days": [
            {"date": d, "new": by_day[d]["new"], "joined": by_day[d]["joined"],
             "left": by_day[d]["left"] + by_day[d]["removed"]}
            for d in days
        ],
        "games": rows,
        "messages": await _messages(db, since),
    }
