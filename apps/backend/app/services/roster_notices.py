"""Messages to the organizer about roster changes: "X signed up", "X left".

They go only to the organizer, as a DM and an in-app notification. The
community chat gets nothing but the announcement of a new game.
"""

from __future__ import annotations

import re
from html import escape, unescape

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tournament import Tournament
from app.models.user import User
from app.repositories.notification import NotificationRepository
from app.repositories.tournament import TournamentRepository
from app.services.notifications import enqueue_telegram_message
from app.services.telegram_notifications import tournament_deep_link


def joined_line(user: User, *, waitlisted: bool = False) -> str:
    name = escape(user.full_name)
    return f"⏳ В листе ожидания: <b>{name}</b>" if waitlisted else f"✅ Новая запись: <b>{name}</b>"


def left_line(user: User) -> str:
    return f"❌ Запись отменена: <b>{escape(user.full_name)}</b>"


def removed_line(user: User) -> str:
    return f"⛔ Админ убрал из состава: <b>{escape(user.full_name)}</b>"


def replaced_line(old: User | None, new: User) -> str:
    old_name = escape(old.full_name) if old else "участник"
    return f"♻️ Замена: {old_name} → <b>{escape(new.full_name)}</b>"


def invited_line(user: User) -> str:
    return f"🎉 Место предложено из листа ожидания: <b>{escape(user.full_name)}</b>"


def _plain(line: str) -> str:
    return unescape(re.sub(r"<[^>]+>", "", line))


async def notify_organizer(
    db: AsyncSession, tournament: Tournament, *lines: str, actor_id: int | None = None
) -> None:
    """Send ``lines`` plus the current headcount to the organizer.

    ``actor_id`` is whoever made the change: organizers are not told about
    their own actions.
    """
    organizer = tournament.organizer
    if not lines or organizer is None or organizer.id == actor_id:
        return
    # Fresh count: ``tournament.participants`` may still hold a removed row.
    count = await TournamentRepository(db).count_participants(tournament.id)
    footer = f"🎾 {escape(tournament.title)} · {count}/{tournament.max_participants}"
    link = tournament_deep_link(tournament.entry_code)
    await NotificationRepository(db).create_many(
        user_ids=[organizer.id],
        type="tournament_roster_changed",
        title=_plain(lines[0])[:200],
        body="\n".join(_plain(line) for line in [*lines[1:], footer]),
        link_url=link,
    )
    if organizer.telegram_id and organizer.telegram_id > 0:
        await enqueue_telegram_message(
            db,
            chat_id=organizer.telegram_id,
            text="\n".join([*lines, footer]),
            parse_mode="HTML",
            button_text="Открыть турнир",
            button_url=link,
        )
