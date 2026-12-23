"""Messages to the organizer about roster changes: "X signed up", "X left".

They go to the organizer, as a DM and an in-app notification. In a club where
all admins share one group (``community_chat_shared``) every admin gets them.
The community chat gets nothing but the announcement of a new game.
"""

from __future__ import annotations

import re
from html import escape, unescape

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.i18n import Msg, Text, lang_of, render, tr
from app.models.tournament import Tournament
from app.models.user import User, UserRole
from app.repositories.notification import NotificationRepository
from app.repositories.tournament import TournamentRepository
from app.services.notifications import enqueue_telegram_message
from app.services.telegram_notifications import human_date, tournament_deep_link


def joined_line(user: User, *, waitlisted: bool = False) -> Msg:
    name = escape(user.full_name)
    if waitlisted:
        return Msg("⏳ В листе ожидания: <b>{name}</b>", name=name)
    return Msg("✅ Новая запись: <b>{name}</b>", name=name)


def left_line(user: User) -> Msg:
    return Msg("❌ Запись отменена: <b>{name}</b>", name=escape(user.full_name))


def removed_line(user: User) -> Msg:
    return Msg("⛔ Админ убрал из состава: <b>{name}</b>", name=escape(user.full_name))


def replaced_line(old: User | None, new: User) -> Msg:
    old_name: Text = escape(old.full_name) if old else Msg("участник")
    return Msg("♻️ Замена: {old} → <b>{new}</b>", old=old_name, new=escape(new.full_name))


def invited_line(user: User) -> Msg:
    return Msg("🎉 Место предложено из листа ожидания: <b>{name}</b>", name=escape(user.full_name))


def _plain(line: str) -> str:
    return unescape(re.sub(r"<[^>]+>", "", line))


async def game_admins(db: AsyncSession, organizer: User | None) -> list[User]:
    """The organizer and, in a club with one group, the other admins."""
    people = [organizer] if organizer else []
    if settings.community_chat_shared:
        roles = (UserRole.admin.value, UserRole.superadmin.value)
        admins = await db.scalars(
            select(User).where(User.role.in_(roles), User.is_active).order_by(User.id)
        )
        # An admin with god mode off is a player: they hear only about their own games.
        people += [u for u in admins if u.acting_role in roles and u not in people]
    return people


def _game_lines(tournament: Tournament, count: int, lang: str | None) -> list[str]:
    """Which game it is: titles repeat from week to week, so date and place are needed."""
    when = human_date(tournament.date, lang)
    if time := (tournament.start_time or "")[:5]:
        when = tr("{day} в {time}", lang, day=when, time=time)
    lines = [
        f"🎾 {escape(tournament.title)} · {count}/{tournament.max_participants}",
        f"🗓 {escape(when)}",
    ]
    if venue := (tournament.venue_name or "").strip():
        lines.append(f"📍 {escape(venue)}")
    return lines


async def notify_organizer(
    db: AsyncSession, tournament: Tournament, *lines: Text, actor_id: int | None = None
) -> None:
    """Send ``lines``, the game's date and place and the headcount to the organizer
    (and the other admins, see the module doc).

    ``actor_id`` is whoever made the change: nobody is told about their own
    actions.
    """
    if not lines:
        return
    recipients = [u for u in await game_admins(db, tournament.organizer) if u.id != actor_id]
    if not recipients:
        return
    # Fresh count: ``tournament.participants`` may still hold a removed row.
    count = await TournamentRepository(db).count_participants(tournament.id)
    link = tournament_deep_link(tournament.entry_code)
    for user in recipients:
        lang = lang_of(user)
        rendered = [render(line, lang) or "" for line in lines]
        game = _game_lines(tournament, count, lang)
        await NotificationRepository(db).create_many(
            user_ids=[user.id],
            type="tournament_roster_changed",
            title=_plain(rendered[0])[:200],
            body="\n".join(_plain(line) for line in [*rendered[1:], *game]),
            link_url=link,
        )
        if user.telegram_id and user.telegram_id > 0:
            await enqueue_telegram_message(
                db,
                chat_id=user.telegram_id,
                text="\n".join([*rendered, *game]),
                parse_mode="HTML",
                button_text=tr("Открыть турнир", lang),
                button_url=link,
            )
