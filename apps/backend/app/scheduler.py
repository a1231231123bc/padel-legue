"""Lightweight in-process background scheduler.

Runs as asyncio tasks inside the FastAPI event loop — no extra service to
deploy. ``FOR UPDATE SKIP LOCKED`` in the outbox query lets multiple uvicorn
workers run safely against the same DB.

Periodic jobs:
  * outbox: drain pending side-effects (Telegram sends etc.)
  * tournaments: mark overdue active tournaments as completed
  * attendance: ask players to confirm, list those who have not
  * game-reminders: remind players of the game a couple of hours before it
  * unpaid: write down in the journal who had not paid when a game began and ended
  * match-reminders: enqueue Telegram DMs ~15 min before each scheduled match
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text

from app.database import AsyncSessionFactory
from app.domains.journal.unpaid import record_unpaid
from app.domains.tournaments.timeutil import tournament_tz
from app.i18n import tr
from app.models.tournament import (
    Tournament,
    TournamentStatus,
)

# Importing this module registers Telegram dispatch handlers.
from app.services import outbox_handlers  # noqa: F401
from app.services.attendance import process_attendance
from app.services.game_reminder import process_game_reminders
from app.services.notifications import enqueue_telegram_message
from app.services.outbox import process_pending

logger = logging.getLogger(__name__)


_OUTBOX_TICK_SECONDS = 5
_TOURNAMENTS_TICK_SECONDS = 60
_TOURNAMENT_GRACE_HOURS = 2
_REMINDERS_TICK_SECONDS = 60
_ATTENDANCE_TICK_SECONDS = 60


async def _outbox_loop() -> None:
    while True:
        try:
            async with AsyncSessionFactory() as db:
                count = await process_pending(db)
                # commit unconditionally — process_pending mutates rows even on failure
                await db.commit()
                if count:
                    logger.info("outbox: dispatched %d row(s)", count)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            logger.exception("outbox loop tick failed")
        await asyncio.sleep(_OUTBOX_TICK_SECONDS)


async def _auto_complete_tournaments() -> None:
    """Mark active tournaments as completed if they're past their start + grace.

    Replaces the old ``maybe_auto_complete_if_overdue`` lazy check that only
    fired when a user opened the tournament page.
    """
    cutoff = datetime.now(UTC) - timedelta(hours=_TOURNAMENT_GRACE_HOURS)
    async with AsyncSessionFactory() as db:
        rows = (await db.execute(
            select(Tournament).where(Tournament.status == TournamentStatus.active)
        )).scalars().all()
        completed = 0
        for t in rows:
            try:
                dt_str = f"{t.date}T{t.start_time}"
                start_dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
                if start_dt.tzinfo is None:
                    start_dt = start_dt.replace(tzinfo=UTC)
            except (ValueError, TypeError):
                continue
            if start_dt <= cutoff:
                t.status = TournamentStatus.completed
                completed += 1
        if completed:
            await db.commit()
            logger.info("scheduler: auto-completed %d tournament(s)", completed)


async def _tournaments_loop() -> None:
    while True:
        try:
            await _auto_complete_tournaments()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            logger.exception("tournaments loop tick failed")
        await asyncio.sleep(_TOURNAMENTS_TICK_SECONDS)


async def _send_match_reminders() -> None:
    """Once per minute, find scheduled matches starting in ~15 min and DM players.

    Idempotency: we ensure ``tournament_matches.reminder_sent_at`` is set
    once we enqueue, so the same match isn't reminded twice. The column is
    added by migration 0025.
    """
    now = datetime.now(UTC)
    window_start = now + timedelta(minutes=14)
    window_end = now + timedelta(minutes=16)

    async with AsyncSessionFactory() as db:
        # Tournament matches store ``date`` on the Tournament and ``scheduled_time``
        # ('HH:MM:SS') on the match. Compose them and compare.
        rows = (await db.execute(text("""
            SELECT m.id, m.tournament_id, m.scheduled_time, m.match_number, m.round,
                   t.title, t.entry_code, t.date,
                   m.team1_player1_id, m.team1_player2_id,
                   m.team2_player1_id, m.team2_player2_id
            FROM tournament_matches m
            JOIN tournaments t ON t.id = m.tournament_id
            WHERE t.status = 'active'
              AND m.status = 'scheduled'
              AND m.scheduled_time IS NOT NULL
              AND m.reminder_sent_at IS NULL
              -- These formats play round after round, and their players
              -- hear from the bot only at the start and at the end.
              AND t.format::text NOT IN
                  ('round_robin', 'americano', 'mexicano', 'king_of_court')
              AND ((t.date || ' ' || m.scheduled_time)::timestamp at time zone :tz)
                  BETWEEN :ws AND :we
        """), {"ws": window_start, "we": window_end, "tz": tournament_tz().key})).mappings().all()

        if not rows:
            return

        # Map player_id → telegram_id (only for users that have one)
        player_ids = set()
        for r in rows:
            for k in ("team1_player1_id", "team1_player2_id", "team2_player1_id", "team2_player2_id"):
                if r[k]:
                    player_ids.add(r[k])
        tg_map_rows = (await db.execute(
            text("SELECT id, telegram_id, language FROM users WHERE id = ANY(:ids) AND telegram_id IS NOT NULL AND telegram_id > 0"),
            {"ids": list(player_ids)},
        )).mappings().all()
        # Synthetic bot users (Test_Bot_N, admin-tools fill_with_bots) live on
        # negative telegram_ids — they have no real chat, sending would 400.
        tg_by_pid = {r["id"]: int(r["telegram_id"]) for r in tg_map_rows if r["telegram_id"] and r["telegram_id"] > 0}
        lang_by_tg = {int(r["telegram_id"]): r["language"] for r in tg_map_rows if r["telegram_id"]}

        sent = 0
        for r in rows:
            pids = [r[k] for k in
                    ("team1_player1_id", "team1_player2_id", "team2_player1_id", "team2_player2_id")
                    if r[k]]
            chat_ids = {tg_by_pid[p] for p in pids if p in tg_by_pid}
            for chat_id in chat_ids:
                lang = lang_by_tg.get(chat_id)
                await enqueue_telegram_message(
                    db,
                    chat_id=chat_id,
                    text=tr(
                        "⏰ Через 15 минут — ваш матч в турнире «{title}»\nРаунд {round}, матч {match} · {time}",
                        lang,
                        title=r["title"],
                        round=r["round"],
                        match=r["match_number"],
                        time=r["scheduled_time"][:5] if r["scheduled_time"] else "",
                    ),
                    button_text=tr("Открыть турнир", lang),
                    button_url=None,  # leave plain — entry code is on the page
                )
            await db.execute(
                text("UPDATE tournament_matches SET reminder_sent_at = :now WHERE id = :mid"),
                {"now": now, "mid": r["id"]},
            )
            sent += 1
        await db.commit()
        if sent:
            logger.info("match-reminders: enqueued for %d match(es)", sent)


async def _reminders_loop() -> None:
    while True:
        try:
            await _send_match_reminders()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            logger.exception("reminders loop tick failed")
        await asyncio.sleep(_REMINDERS_TICK_SECONDS)


async def _attendance_loop() -> None:
    while True:
        try:
            async with AsyncSessionFactory() as db:
                asked = await process_attendance(db)
                await db.commit()
                if asked:
                    logger.info("attendance: asked %d player(s) to confirm", asked)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            logger.exception("attendance loop tick failed")
        await asyncio.sleep(_ATTENDANCE_TICK_SECONDS)


async def _game_reminders_loop() -> None:
    while True:
        try:
            async with AsyncSessionFactory() as db:
                sent = await process_game_reminders(db)
                await db.commit()
                if sent:
                    logger.info("game-reminders: reminded %d player(s)", sent)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            logger.exception("game reminders loop tick failed")
        await asyncio.sleep(_REMINDERS_TICK_SECONDS)


async def _unpaid_loop() -> None:
    while True:
        try:
            async with AsyncSessionFactory() as db:
                await record_unpaid(db)
                await db.commit()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            logger.exception("unpaid loop tick failed")
        await asyncio.sleep(_TOURNAMENTS_TICK_SECONDS)


_tasks: list[asyncio.Task[None]] = []


def start() -> None:
    """Start background tasks. Safe to call from FastAPI lifespan startup."""
    if _tasks:
        return
    loop = asyncio.get_event_loop()
    _tasks.append(loop.create_task(_outbox_loop(), name="outbox-loop"))
    _tasks.append(loop.create_task(_tournaments_loop(), name="tournaments-loop"))
    _tasks.append(loop.create_task(_reminders_loop(), name="reminders-loop"))
    _tasks.append(loop.create_task(_attendance_loop(), name="attendance-loop"))
    _tasks.append(loop.create_task(_game_reminders_loop(), name="game-reminders-loop"))
    _tasks.append(loop.create_task(_unpaid_loop(), name="unpaid-loop"))
    logger.info("scheduler: started %d background loop(s)", len(_tasks))


async def stop() -> None:
    """Cancel all background tasks. Call from FastAPI lifespan shutdown."""
    for task in _tasks:
        task.cancel()
    for task in _tasks:
        try:
            await task
        except (asyncio.CancelledError, Exception):  # noqa: BLE001
            pass
    _tasks.clear()
    logger.info("scheduler: stopped")
