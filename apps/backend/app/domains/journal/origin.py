"""Where a change comes from: which part of the app, which request, which person.

The triggers that write the journal read it from the transaction's settings
(``journal.*``), which are set here at the start of every transaction.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from sqlalchemy import Connection, event, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.models.user import User


@dataclass
class Origin:
    source: str
    request_id: str | None = None
    actor_id: int | None = None
    # Whose tap the bot is passing on: they may have no profile yet.
    telegram_id: int | None = None
    # The caller has proved who they are: a stranger's requests are not journalled.
    known: bool = False
    # Why the request was refused.
    refusal: str | None = None


current_origin: ContextVar[Origin | None] = ContextVar("journal_origin", default=None)

_AUTO = Origin("auto")
_MARK = text(
    "SELECT set_config('journal.source', :source, true), "
    "set_config('journal.request', :request, true), "
    "set_config('journal.actor', :actor, true)"
)


def _settings(origin: Origin) -> dict[str, str]:
    return {
        "source": origin.source,
        "request": origin.request_id or "",
        "actor": str(origin.actor_id or ""),
    }


@event.listens_for(Session, "after_begin")
def _mark_transaction(_session: Session, _transaction: object, connection: Connection) -> None:
    if connection.dialect.name == "postgresql":
        connection.execute(_MARK, _settings(current_origin.get() or _AUTO))


async def set_actor(db: AsyncSession, user: User) -> None:
    """The person is known now, after the transaction has begun."""
    origin = current_origin.get()
    if origin is None or origin.actor_id == user.id:
        return
    origin.actor_id = user.id
    origin.known = True
    await db.execute(_MARK, _settings(origin))


@contextmanager
def acting_as(origin: Origin) -> Iterator[Origin]:
    token = current_origin.set(origin)
    try:
        yield origin
    finally:
        current_origin.reset(token)
