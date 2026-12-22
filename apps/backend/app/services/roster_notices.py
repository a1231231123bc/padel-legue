"""Short messages to the organizer's community chat about roster changes.

"X signed up", "X left" and so on. The chat is the one the organizer linked
with /link; without it nothing is sent. Messages go through the outbox, in
the caller's transaction.
"""

from __future__ import annotations

from html import escape

from sqlalchemy.ext.asyncio import AsyncSession

from app.i18n import Msg, Text, join_lines, lang_of
from app.models.tournament import Tournament, TournamentStatus
from app.models.user import User
from app.repositories.tournament import TournamentRepository
from app.services.notifications import enqueue_telegram_message


def joined_line(user: User, *, waitlisted: bool = False) -> Msg:
    name = escape(user.full_name)
    if waitlisted:
        return Msg("⏳ В листе ожидания: <b>{name}</b>", name=name)
    return Msg("✅ Новая запись: <b>{name}</b>", name=name)


def left_line(user: User) -> Msg:
    return Msg("❌ Запись отменена: <b>{name}</b>", name=escape(user.full_name))


def removed_line(user: User) -> Msg:
    return Msg("⛔ Организатор убрал из состава: <b>{name}</b>", name=escape(user.full_name))


def replaced_line(old: User | None, new: User) -> Msg:
    old_name: Text = escape(old.full_name) if old else Msg("участник")
    return Msg("♻️ Замена: {old} → <b>{new}</b>", old=old_name, new=escape(new.full_name))


def invited_line(user: User) -> Msg:
    return Msg("🎉 Место предложено из листа ожидания: <b>{name}</b>", name=escape(user.full_name))


async def post_roster_notice(db: AsyncSession, tournament: Tournament, *lines: Text) -> None:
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
        # The group reads the organizer's language.
        text=join_lines(lang_of(organizer), *lines, footer),
        parse_mode="HTML",
    )
