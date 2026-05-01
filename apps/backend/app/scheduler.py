"""Lightweight in-process background scheduler.

Runs as asyncio tasks inside the FastAPI event loop — no extra service to
deploy. ``FOR UPDATE SKIP LOCKED`` in the outbox query lets multiple uvicorn
workers run safely against the same DB.

Two periodic jobs:
  * outbox: drain pending side-effects (Telegram sends etc.)
  * tournaments: mark overdue active tournaments as completed
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.database import AsyncSessionFactory
from app.models.tournament import Tournament, TournamentStatus
from app.services.outbox import process_pending

# Importing this module registers Telegram dispatch handlers.
from app.services import outbox_handlers  # noqa: F401

logger = logging.getLogger(__name__)


_OUTBOX_TICK_SECONDS = 5
_TOURNAMENTS_TICK_SECONDS = 60
_TOURNAMENT_GRACE_HOURS = 2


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


_tasks: list[asyncio.Task[None]] = []


def start() -> None:
    """Start background tasks. Safe to call from FastAPI lifespan startup."""
    if _tasks:
        return
    loop = asyncio.get_event_loop()
    _tasks.append(loop.create_task(_outbox_loop(), name="outbox-loop"))
    _tasks.append(loop.create_task(_tournaments_loop(), name="tournaments-loop"))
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
