"""Events that change no data: refused requests, the bot's side of the talk.

They are written in a transaction of their own, so they stay when the request
itself is rolled back, and a failure to write them never breaks the request.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import database
from app.domains.journal.models import JournalEvent
from app.domains.journal.origin import Origin, current_origin
from app.models.tournament import Tournament
from app.models.user import User

logger = logging.getLogger(__name__)

MAX_TEXT = 1000
_SECRET = {"token", "sha256"}


def trim(value: Any) -> Any:
    """Long texts are cut and secrets dropped."""
    if isinstance(value, dict):
        return {k: trim(v) for k, v in value.items() if k not in _SECRET}
    if isinstance(value, list):
        return [trim(v) for v in value[:100]]
    if isinstance(value, str):
        # Postgres can't keep a zero byte in JSON.
        return value.replace("\x00", "")[:MAX_TEXT]
    return value


async def user_by_telegram(db: AsyncSession, telegram_id: int | None) -> int | None:
    if not telegram_id:
        return None
    return await db.scalar(select(User.id).where(User.telegram_id == telegram_id))


def make_event(
    subject: str, action: str, data: dict[str, Any], *,
    actor_id: int | None = None, user_id: int | None = None, tournament_id: int | None = None,
) -> JournalEvent:
    origin = current_origin.get() or Origin("auto")
    return JournalEvent(
        source=origin.source,
        request_id=origin.request_id,
        actor_id=actor_id or origin.actor_id,
        subject=subject,
        action=action,
        user_id=user_id,
        tournament_id=tournament_id,
        after=trim(data),
    )


async def _game_of(db: AsyncSession, data: dict[str, Any]) -> int | None:
    """The game a request was about, from its address or its body."""
    path, body = str(data.get("path")), data.get("body")
    body = body if isinstance(body, dict) else {}
    if found := re.search(r"/(?:tournaments|games)/(\d{1,9})(?:/|$)", path):
        return int(found[1])
    if isinstance(body.get("tournament_id"), int):
        return body["tournament_id"]
    joined = re.search(r"/join/(\w+)$", path)
    code = joined[1] if joined else body.get("tournament_code")
    if not isinstance(code, str):
        return None
    return await db.scalar(select(Tournament.id).where(Tournament.entry_code == code.upper()))


async def record_request(origin: Origin, status: int, data: dict[str, Any]) -> None:
    try:
        async with database.AsyncSessionFactory() as db:
            # A new player's profile appears while the request is handled.
            actor_id = origin.actor_id or await user_by_telegram(db, origin.telegram_id)
            db.add(make_event("request", str(status), data, actor_id=actor_id,
                              tournament_id=await _game_of(db, data)))
            await db.commit()
    except Exception:  # noqa: BLE001
        logger.exception("journal: a request was not written down")


async def record_bot_message(
    action: str, chat_id: int, text: str | None = None, error: str | None = None
) -> None:
    """A message sent past the outbox: ``action`` is send, edit or delete."""
    try:
        async with database.AsyncSessionFactory() as db:
            data = {"chat_id": chat_id, "text": text, "error": error}
            user_id = await user_by_telegram(db, chat_id)
            db.add(make_event("bot_out", action, data, user_id=user_id))
            await db.commit()
    except Exception:  # noqa: BLE001
        logger.exception("journal: a bot message was not written down")
