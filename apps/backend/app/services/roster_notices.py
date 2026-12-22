"""Short messages to the organizer's community chat about roster changes.

"X signed up", "X left" and so on. The chat is the one the organizer linked
with /link; without it nothing is sent. Messages go through the outbox, in
the caller's transaction.
"""

from __future__ import annotations

from html import escape

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tournament import Tournament, TournamentStatus
from app.models.user import User
from app.repositories.tournament import TournamentRepository
from app.services.notifications import enqueue_telegram_message


def joined_line(user: User, *, waitlisted: bool = False) -> str:
    name = escape(user.full_name)
    return f"⏳ В листе ожидания: <b>{name}</b>" if waitlisted else f"✅ Новая запись: <b>{name}</b>"


def left_line(user: User) -> str:
    return f"❌ Запись отменена: <b>{escape(user.full_name)}</b>"


def removed_line(user: User) -> str:
    return f"⛔ Организатор убрал из состава: <b>{escape(user.full_name)}</b>"


def replaced_line(old: User | None, new: User) -> str:
    old_name = escape(old.full_name) if old else "участник"
    return f"♻️ Замена: {old_name} → <b>{escape(new.full_name)}</b>"


def invited_line(user: User) -> str:
    return f"🎉 Место предложено из листа ожидания: <b>{escape(user.full_name)}</b>"


async def post_roster_notice(db: AsyncSession, tournament: Tournament, *lines: str) -> None:
    """Post ``lines`` plus the current headcount to the linked chat."""
    # Drafts are not announced, so their roster is not public yet.
    if tournament.status != TournamentStatus.registration or not lines:
        return
    organizer = tournament.organizer
    if organizer is None or not organizer.community_chat_id:
        return
    # Fresh count: ``tournament.participants`` may still hold a removed row.
    count = await TournamentRepository(db).count_participants(tournament.id)
    footer = f"🎾 {escape(tournament.title)} · {count}/{tournament.max_participants}"
    await enqueue_telegram_message(
        db,
        chat_id=organizer.community_chat_id,
        message_thread_id=organizer.community_chat_thread_id,
        text="\n".join([*lines, footer]),
        parse_mode="HTML",
    )
