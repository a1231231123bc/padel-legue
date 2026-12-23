"""Creating tournaments from the accounting site, one or a whole series.

The rules are the app's own: the same schema validates a game and the same
code opens the registration and announces it in the organizer's group.
"""

from datetime import date, timedelta
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.domains.accounting import service as svc
from app.domains.accounting.auth import accounting_user
from app.domains.payments.accounts import MAX_LINK_LENGTH, is_payment_link, recent_links
from app.models.tournament import Tournament, TournamentFormat, TournamentStatus
from app.models.user import User, UserLevel
from app.repositories.tournament import TournamentRepository
from app.routers.tournaments import open_registration
from app.schemas.tournament import TournamentCreate

router = APIRouter()

MAX_GAMES = 30
HORIZON = timedelta(days=366)


class GamesCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2000)
    # The formats Bloom players know, the same as in the app's form.
    format: Literal["americano", "mexicano", "king_of_court", "round_robin"] = "americano"
    dates: list[date] = Field(min_length=1, max_length=MAX_GAMES)
    start_time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    venue_name: str = Field(min_length=1, max_length=200)
    courts_count: int = Field(ge=1, le=12)
    min_level: UserLevel = UserLevel.d_minus
    max_level: UserLevel = UserLevel.c_plus
    price_aed: int = Field(ge=1, le=100_000)
    mixed_pairs: bool = False
    score_entry: Literal["participants", "organizer"] = "participants"
    ziina_account: Literal[1, 2] | None = None
    # The game's own Ziina link; empty = the club's link or cash.
    payment_link: str = Field("", max_length=MAX_LINK_LENGTH)
    open_registration: bool = False

    @field_validator("title", "venue_name", "payment_link", mode="before")
    @classmethod
    def _strip(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


@router.get("/last")
async def last_game(
    _: User = Depends(accounting_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any] | None:
    """Settings of the latest created game, to prefill the form."""
    t = await db.scalar(select(Tournament).order_by(Tournament.id.desc()).limit(1))
    if t is None:
        return None
    return {
        "format": t.format.value,
        "start_time": t.start_time[:5],
        "venue_name": t.venue_name,
        "courts_count": t.courts_count,
        "min_level": t.min_level,
        "max_level": t.max_level,
        "price_aed": svc.price_fils(t) // 100,
        "mixed_pairs": bool((t.format_settings or {}).get("mixed_pairs")),
        "score_entry": (t.format_settings or {}).get("score_entry") or "organizer",
        "ziina_account": (t.format_settings or {}).get("ziina_account"),
    }


@router.get("/payment-links")
async def payment_links(
    _: User = Depends(accounting_user), db: AsyncSession = Depends(get_db)
) -> list[dict[str, Any]]:
    """Links used before, to pick one instead of pasting it again."""
    return await recent_links(db)


@router.post("", status_code=201)
async def create_games(
    body: GamesCreate,
    background_tasks: BackgroundTasks,
    user: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, list[int]]:
    if body.payment_link and not is_payment_link(body.payment_link):
        raise HTTPException(status_code=400, detail="Нужна ссылка на оплату вида https://pay.ziina.com/…")
    dates = sorted(set(body.dates))
    today = svc.today()
    if dates[0] < today:
        raise HTTPException(status_code=400, detail="Нельзя создать игру на прошедшую дату")
    if dates[-1] > today + HORIZON:
        raise HTTPException(status_code=400, detail="Дата слишком далеко, максимум год вперёд")
    try:
        games = [
            TournamentCreate(
                title=body.title,
                description=body.description or None,
                format=TournamentFormat(body.format),
                date=day.isoformat(),
                start_time=body.start_time,
                venue_name=body.venue_name,
                courts_count=body.courts_count,
                min_level=body.min_level,
                max_level=body.max_level,
                format_settings={
                    "participation_price_aed": body.price_aed,
                    "mixed_pairs": body.mixed_pairs,
                    "score_entry": body.score_entry,
                    "ziina_account": body.ziina_account,
                    "payment_link": body.payment_link,
                },
            )
            for day in dates
        ]
    except ValidationError as exc:
        raise HTTPException(
            status_code=400, detail="Проверьте уровни: «от» не может быть выше «до»"
        ) from exc

    repo = TournamentRepository(db)
    ids = []
    for game in games:
        created = await repo.create(
            title=game.title,
            description=game.description,
            format=game.format,
            booking_date=game.date,
            start_time=game.start_time,
            organizer_id=user.id,
            venue_name=game.venue_name,
            courts_count=game.courts_count,
            min_level=game.min_level,
            max_level=game.max_level,
            format_settings=game.format_settings or {},
        )
        ids.append(created.id)
    if body.open_registration:
        for game_id in ids:
            await _open(db, game_id, background_tasks, user)
    return {"ids": ids}


async def _open(
    db: AsyncSession, game_id: int, background_tasks: BackgroundTasks, user: User
) -> None:
    # open_registration expects to load the tournament itself, with its
    # relations; a copy already in the session would come without them.
    loaded = await db.get(Tournament, game_id)
    if loaded is not None:
        db.expunge(loaded)
    await open_registration(game_id, background_tasks, db, user)


async def _draft(db: AsyncSession, game_id: int) -> Tournament:
    tournament = await db.get(Tournament, game_id)
    if tournament is None:
        raise HTTPException(status_code=404, detail="Игра не найдена")
    if tournament.status != TournamentStatus.draft:
        raise HTTPException(status_code=409, detail="Запись на эту игру уже открывали")
    return tournament


@router.post("/{game_id}/open")
async def open_game(
    game_id: int,
    background_tasks: BackgroundTasks,
    user: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    await _draft(db, game_id)
    await _open(db, game_id, background_tasks, user)
    return {"ok": True}


@router.delete("/{game_id}")
async def delete_game(
    game_id: int,
    _: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    """Only a draft nobody has seen; an open game is cancelled in the app."""
    tournament = await _draft(db, game_id)
    if await svc.has_entries(db, game_id):
        raise HTTPException(status_code=409, detail="Сначала удалите расходы и доходы этой игры")
    await TournamentRepository(db).delete(tournament)
    return {"ok": True}
