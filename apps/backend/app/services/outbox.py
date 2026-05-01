"""Outbox dispatcher.

How to use as a producer (inside an existing DB transaction):

    from app.services.outbox import enqueue

    await enqueue(
        db,
        kind="telegram.sendMessage",
        payload={"chat_id": 12345, "text": "hi"},
    )

How to register a handler (typically at startup):

    from app.services.outbox import register_handler

    @register_handler("telegram.sendMessage")
    async def _handle_send(payload: dict) -> None:
        await send_telegram_message(**payload)

Worker runs `process_pending(db)` on a schedule (see app.scheduler).
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.outbox import Outbox, OutboxStatus

logger = logging.getLogger(__name__)

Handler = Callable[[dict[str, Any]], Awaitable[None]]
_HANDLERS: dict[str, Handler] = {}

# Exponential backoff schedule for retries (seconds): 30, 2m, 10m, 1h, 6h
_RETRY_DELAYS_SEC = (30, 120, 600, 3_600, 21_600)


def register_handler(kind: str) -> Callable[[Handler], Handler]:
    """Decorator to register a handler for an outbox kind."""

    def _wrap(fn: Handler) -> Handler:
        if kind in _HANDLERS:
            logger.warning("Outbox handler for %r is being replaced", kind)
        _HANDLERS[kind] = fn
        return fn

    return _wrap


def has_handler(kind: str) -> bool:
    return kind in _HANDLERS


async def enqueue(
    db: AsyncSession,
    *,
    kind: str,
    payload: dict[str, Any],
    scheduled_for: datetime | None = None,
    max_attempts: int = 5,
) -> Outbox:
    """Append a row to the outbox. Caller controls the transaction."""
    row = Outbox(
        kind=kind,
        payload=payload,
        max_attempts=max_attempts,
        scheduled_for=scheduled_for or datetime.now(UTC),
    )
    db.add(row)
    await db.flush()
    return row


def _next_attempt_at(attempts: int) -> datetime:
    idx = min(attempts, len(_RETRY_DELAYS_SEC) - 1)
    return datetime.now(UTC) + timedelta(seconds=_RETRY_DELAYS_SEC[idx])


async def process_pending(db: AsyncSession, batch_size: int = 50) -> int:
    """Drain up to `batch_size` pending rows. Returns count processed.

    Uses ``FOR UPDATE SKIP LOCKED`` so multiple workers can run concurrently
    without each picking the same row.
    """
    now = datetime.now(UTC)
    stmt = (
        select(Outbox)
        .where(
            Outbox.status == OutboxStatus.pending,
            Outbox.scheduled_for <= now,
        )
        .order_by(Outbox.scheduled_for)
        .limit(batch_size)
        .with_for_update(skip_locked=True)
    )
    rows = list((await db.execute(stmt)).scalars().all())
    if not rows:
        return 0

    processed = 0
    for row in rows:
        handler = _HANDLERS.get(row.kind)
        if handler is None:
            row.last_error = f"No handler registered for kind={row.kind!r}"
            row.attempts += 1
            row.scheduled_for = _next_attempt_at(row.attempts)
            if row.attempts >= row.max_attempts:
                row.status = OutboxStatus.dead
            logger.error("Outbox row %s has no handler for %r", row.id, row.kind)
            continue

        try:
            await handler(row.payload)
        except Exception as exc:  # noqa: BLE001 — we want to capture *anything*
            row.attempts += 1
            row.last_error = f"{type(exc).__name__}: {exc}"[:2000]
            if row.attempts >= row.max_attempts:
                row.status = OutboxStatus.dead
                logger.error(
                    "Outbox row %s exhausted retries (kind=%s): %s",
                    row.id, row.kind, exc,
                )
            else:
                row.scheduled_for = _next_attempt_at(row.attempts)
                logger.warning(
                    "Outbox row %s failed attempt %d/%d (kind=%s): %s",
                    row.id, row.attempts, row.max_attempts, row.kind, exc,
                )
            continue

        row.status = OutboxStatus.sent
        row.sent_at = datetime.now(UTC)
        processed += 1

    await db.flush()
    return processed
