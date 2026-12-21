"""Lightweight in-process background scheduler.

Runs as asyncio tasks inside the FastAPI event loop — no extra service to
deploy. ``FOR UPDATE SKIP LOCKED`` in the outbox query lets multiple uvicorn
workers run safely against the same DB.

Periodic jobs:
  * outbox: drain pending side-effects (Telegram sends etc.)
  * tournaments: mark overdue active tournaments as completed
  * match-reminders: enqueue Telegram DMs ~15 min before each scheduled match
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text

from app.config import settings
from app.database import AsyncSessionFactory
from app.domains.tournaments.timeutil import is_overdue
from app.models.tournament import (
    Tournament,
    TournamentStatus,
)
from app.repositories.tournament import TournamentRepository

# Importing this module registers Telegram dispatch handlers.
from app.services import outbox_handlers  # noqa: F401
from app.services.notifications import enqueue_telegram_message
from app.services.outbox import process_pending

logger = logging.getLogger(__name__)


_OUTBOX_TICK_SECONDS = 5
_TOURNAMENTS_TICK_SECONDS = 60
_REMINDERS_TICK_SECONDS = 60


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
    """Close active tournaments that started long ago and were never finished.

    The start time is the venue's local time (``TOURNAMENT_TIMEZONE``). The
    grace period is generous on purpose: closing a tournament that is still
    being played would stop the organiser from entering results.
    """
    async with AsyncSessionFactory() as db:
        rows = (await db.execute(
            select(Tournament.id, Tournament.date, Tournament.start_time)
            .where(Tournament.status == TournamentStatus.active)
        )).all()
        overdue = [r.id for r in rows if is_overdue(r.date, r.start_time)]
        completed = 0
        repo = TournamentRepository(db)
        for tournament_id in overdue:
            tournament = await repo.get(tournament_id)
            if tournament is not None and await repo.maybe_auto_complete_if_overdue(tournament):
                completed += 1
        if completed:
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
              AND ((t.date || ' ' || m.scheduled_time)::timestamp at time zone :tz)
                  BETWEEN :ws AND :we
        """), {
            "ws": window_start,
            "we": window_end,
            # date + time are the venue's wall clock, not UTC
            "tz": settings.tournament_timezone,
        })).mappings().all()

        if not rows:
            return

        # Map player_id → telegram_id (only for users that have one)
        player_ids = set()
        for r in rows:
            for k in ("team1_player1_id", "team1_player2_id", "team2_player1_id", "team2_player2_id"):
                if r[k]:
                    player_ids.add(r[k])
        tg_map_rows = (await db.execute(
            text("SELECT id, telegram_id FROM users WHERE id = ANY(:ids) AND telegram_id IS NOT NULL AND telegram_id > 0"),
            {"ids": list(player_ids)},
        )).mappings().all()
        # Synthetic bot users (Test_Bot_N, admin-tools fill_with_bots) live on
        # negative telegram_ids — they have no real chat, sending would 400.
        tg_by_pid = {r["id"]: int(r["telegram_id"]) for r in tg_map_rows if r["telegram_id"] and r["telegram_id"] > 0}

        sent = 0
        for r in rows:
            pids = [r[k] for k in
                    ("team1_player1_id", "team1_player2_id", "team2_player1_id", "team2_player2_id")
                    if r[k]]
            chat_ids = {tg_by_pid[p] for p in pids if p in tg_by_pid}
            for chat_id in chat_ids:
                await enqueue_telegram_message(
                    db,
                    chat_id=chat_id,
                    text=(
                        f"⏰ Через 15 минут — ваш матч в турнире «{r['title']}»\n"
                        f"Раунд {r['round']}, матч {r['match_number']} · "
                        f"{r['scheduled_time'][:5] if r['scheduled_time'] else ''}"
                    ),
                    button_text="Открыть турнир",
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


_tasks: list[asyncio.Task[None]] = []


def start() -> None:
    """Start background tasks. Safe to call from FastAPI lifespan startup."""
    if _tasks:
        return
    loop = asyncio.get_event_loop()
    _tasks.append(loop.create_task(_outbox_loop(), name="outbox-loop"))
    _tasks.append(loop.create_task(_tournaments_loop(), name="tournaments-loop"))
    _tasks.append(loop.create_task(_reminders_loop(), name="reminders-loop"))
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
