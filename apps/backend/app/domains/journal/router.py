"""The journal is read only in the accounting, by admins; the bot adds its side of the talk."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import AsyncIterator, Iterable, Sequence
from datetime import date, datetime, time, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import Select, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import database
from app.database import get_db
from app.domains.accounting import service as svc
from app.domains.accounting.auth import accounting_user
from app.domains.accounting.router import _cell
from app.domains.journal.describe import AREAS, Line, Names, describe, source_name
from app.domains.journal.models import JournalEvent
from app.domains.journal.origin import Origin, acting_as
from app.domains.journal.record import make_event, user_by_telegram
from app.domains.tournaments.timeutil import tournament_tz
from app.models.tournament import Tournament
from app.models.user import User
from app.routers.internal import _verify_bot_secret

router = APIRouter()
bot_router = APIRouter()

Area = Literal["all", "money", "signups", "games", "bot", "refusals"]
BATCH = 500
# Rows looked through for one page: a filter that finds little must not read everything.
MAX_SCAN = 5000


class Filters(BaseModel):
    area: Area = "all"
    tournament_id: int | None = None
    # What the player did and what was done to them.
    user_id: int | None = None
    date_from: date | None = None
    date_to: date | None = None

    def apply(self, query: Select[tuple[JournalEvent]]) -> Select[tuple[JournalEvent]]:
        e = JournalEvent
        if self.area != "all":
            query = query.where(e.subject.in_(AREAS[self.area]))
        if self.area == "refusals":
            query = query.where(e.action >= "400")
        if self.tournament_id is not None:
            # A message of the bot does not name its game, but what caused it does.
            same_tap = select(e.request_id).where(
                e.tournament_id == self.tournament_id, e.request_id.is_not(None)
            )
            query = query.where(or_(
                e.tournament_id == self.tournament_id,
                and_(e.tournament_id.is_(None), e.request_id.in_(same_tap)),
            ))
        if self.user_id is not None:
            query = query.where(or_(e.user_id == self.user_id, e.actor_id == self.user_id))
        if self.date_from:
            query = query.where(e.at >= _midnight(self.date_from))
        if self.date_to:
            query = query.where(e.at < _midnight(self.date_to + timedelta(days=1)))
        return query


def _midnight(day: date) -> datetime:
    return datetime.combine(day, time(), tournament_tz())


def _ids(values: Iterable[Any]) -> set[int]:
    return {v for v in values if isinstance(v, int)}


async def _names(db: AsyncSession, events: Sequence[JournalEvent]) -> Names:
    """Names of everybody and every game mentioned, also of those deleted since."""
    user_ids: set[int] = set()
    for e in events:
        user_ids |= _ids((e.user_id, e.actor_id))
        for data in (e.before or {}, e.after or {}):
            user_ids |= _ids(v for k, v in data.items() if k.endswith(("user_id", "partner_id", "by_id", "holder_id")))
            if e.subject == "tournament_matches":
                user_ids |= _ids(v for k, v in data.items() if "_player" in k)
    game_ids = _ids(e.tournament_id for e in events)
    users = {
        u.id: u.full_name for u in await db.scalars(select(User).where(User.id.in_(user_ids)))
    }
    games: dict[int, str] = dict(
        (await db.execute(
            select(Tournament.id, Tournament.title).where(Tournament.id.in_(game_ids))
        )).tuples().all()
    )
    for subject, wanted, found in (
        ("users", user_ids, users), ("tournaments", game_ids, games),
    ):
        if not (gone := wanted - found.keys()):
            continue
        for e in await db.scalars(select(JournalEvent).where(
            JournalEvent.subject == subject, JournalEvent.action == "delete",
            JournalEvent.row_id.in_([str(i) for i in gone]),
        )):
            row = e.before or {}
            name = row.get("title") or " ".join(
                filter(None, (row.get("first_name"), row.get("last_name")))
            )
            found[int(e.row_id or 0)] = f"{name} (удалено)"
    return Names(users, games)


async def _actors(db: AsyncSession, events: Sequence[JournalEvent]) -> dict[str, int]:
    """request id → the person: a new player gets a profile only on the way."""
    unknown = {e.request_id for e in events if e.request_id and not e.actor_id}
    if not unknown:
        return {}
    rows = await db.execute(
        select(JournalEvent.request_id, JournalEvent.actor_id).where(
            JournalEvent.request_id.in_(unknown), JournalEvent.actor_id.is_not(None)
        )
    )
    return {request_id: actor_id for request_id, actor_id in rows.tuples() if request_id and actor_id}


async def _described(
    db: AsyncSession, events: Sequence[JournalEvent]
) -> list[tuple[JournalEvent, Line, Names]]:
    actors = await _actors(db, events)
    for e in events:
        if e.actor_id is None and e.request_id in actors:
            db.expunge(e)  # only for the screen, the row itself is never changed
            e.actor_id = actors[e.request_id]
    names = await _names(db, events)
    return [(e, describe(e, names), names) for e in events]


_BY_BOT = ("bot_out", "outbox")
_NOBODY = {"auto": "Автоматически", "server": "Сервер", "payment": "Ziina"}


def _who(e: JournalEvent, names: Names) -> str:
    if e.subject in _BY_BOT:  # whoever's tap has caused the message
        return "Бот"
    if e.actor_id:
        return names.user(e.actor_id)
    if e.subject == "bot_in":
        return str((e.after or {}).get("name") or "Без профиля")
    return _NOBODY.get(e.source, "Неизвестно")


def _whom(e: JournalEvent, names: Names) -> str | None:
    """Whom it concerns, when that is not who did it."""
    if not e.user_id or (e.user_id == e.actor_id and e.subject not in _BY_BOT):
        return None
    return names.user(e.user_id)


@router.get("")
async def read_journal(
    filters: Annotated[Filters, Query()],
    service: bool = False,
    before_id: int | None = None,
    limit: int = Query(50, ge=1, le=200),
    _: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Newest first. ``next`` is the ``before_id`` of the following page."""
    rows: list[dict[str, Any]] = []
    cursor, scanned = before_id, 0
    while True:
        query = filters.apply(select(JournalEvent)).order_by(JournalEvent.id.desc()).limit(BATCH)
        if cursor is not None:
            query = query.where(JournalEvent.id < cursor)
        events = (await db.scalars(query)).all()
        for e, line, names in await _described(db, events):
            cursor = e.id
            if line.service and not service:
                continue
            rows.append({
                "id": e.id,
                "at": e.at,
                "title": line.title,
                "details": line.details,
                "who": _who(e, names),
                "source": source_name(e.source),
                "player": _whom(e, names),
                "tournament": names.tournaments.get(e.tournament_id or 0),
                "tournament_id": e.tournament_id,
                "refused": e.subject == "request" and e.action >= "400",
            })
            if len(rows) == limit:
                return {"rows": rows, "next": cursor}
        scanned += len(events)
        if len(events) < BATCH:
            return {"rows": rows, "next": None}
        if scanned >= MAX_SCAN:
            return {"rows": rows, "next": cursor}


def _json(data: dict[str, Any] | None) -> str:
    # A cell in Excel holds 32 767 characters at most.
    return json.dumps(data, ensure_ascii=False)[:32_000] if data else ""


async def _csv(filters: Filters) -> AsyncIterator[str]:
    """In parts: the journal grows, the server's memory does not."""
    tz = tournament_tz()
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow([
        "Номер", "Дата", "Время", "Кто", "Откуда", "Что произошло", "Подробности", "Игрок", "Игра",
        "Служебное", "Действие", "Таблица", "Строка", "Было", "Стало", "Запрос",
    ])
    yield "\ufeff"  # Excel then reads Cyrillic correctly
    cursor = 0
    while True:
        async with database.AsyncSessionFactory() as db:
            events = (await db.scalars(
                filters.apply(select(JournalEvent))
                .where(JournalEvent.id > cursor).order_by(JournalEvent.id).limit(BATCH)
            )).all()
            for e, line, names in await _described(db, events):
                cursor = e.id
                at = e.at.astimezone(tz)
                writer.writerow([
                    e.id, at.strftime("%d.%m.%Y"), at.strftime("%H:%M:%S"),
                    _cell(_who(e, names)), source_name(e.source),
                    _cell(line.title), _cell(line.details),
                    _cell(names.user(e.user_id)) if e.user_id else "",
                    _cell(names.tournaments.get(e.tournament_id or 0, "")),
                    "да" if line.service else "", e.action, e.subject, _cell(e.row_id or ""),
                    _json(e.before), _json(e.after), _cell(e.request_id or ""),
                ])
        yield buffer.getvalue()
        buffer.seek(0)
        buffer.truncate()
        if len(events) < BATCH:
            return


@router.get("/export.csv")
async def export_journal(
    filters: Annotated[Filters, Query()],
    user: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Everything, the service rows included, oldest first."""
    db.add(make_event("export", "csv", filters.model_dump(mode="json"), actor_id=user.id))
    await db.commit()
    return StreamingResponse(
        _csv(filters),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="bloom-journal-{svc.today()}.csv"',
            "Cache-Control": "no-store",
        },
    )


# ── Called by the bot ────────────────────────────────────────────────────────


class BotEvent(BaseModel):
    at: datetime | None = None  # when it happened, if the bot had to wait
    direction: Literal["in", "out"]
    action: Annotated[str, Field(max_length=16)]
    telegram_id: int | None = None  # who pressed or wrote, or who is answered
    chat_id: int | None = None
    text: str | None = None
    label: str | None = None
    name: str | None = None
    username: str | None = None
    error: str | None = None


class BotEvents(BaseModel):
    events: list[BotEvent] = Field(max_length=100)


@bot_router.post("")
async def add_bot_events(
    body: BotEvents, _: None = Depends(_verify_bot_secret), db: AsyncSession = Depends(get_db)
) -> dict[str, bool]:
    for event in body.events:
        person = await user_by_telegram(db, event.telegram_id)
        incoming = event.direction == "in"
        data = event.model_dump(exclude={"at", "direction", "action"}, exclude_none=True)
        with acting_as(Origin("bot")):
            row = make_event(
                f"bot_{event.direction}", event.action, data,
                actor_id=person if incoming else None, user_id=person,
            )
        if event.at:
            row.at = event.at
        db.add(row)
    await db.commit()
    return {"ok": True}
