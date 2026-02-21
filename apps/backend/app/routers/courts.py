from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.repositories.tournament import TournamentRepository
from app.schemas.court import CourtOut, SlotOut
from app.services.court import CourtService

router = APIRouter()


@router.get("/", response_model=list[CourtOut])
async def list_courts(
    court_type: str | None = Query(None, description="indoor | outdoor"),
    session: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[CourtOut]:
    service = CourtService(session)
    return await service.list_courts(court_type)


@router.get("/{court_id}", response_model=CourtOut)
async def get_court(
    court_id: int,
    session: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> CourtOut:
    service = CourtService(session)
    return await service.get_court(court_id)


@router.get("/available", response_model=list[CourtOut])
async def get_available_courts(
    date: date = Query(..., description="YYYY-MM-DD"),
    start_time: str = Query(..., description="HH:MM"),
    duration_hours: float = Query(1.5, description="Slot duration in hours"),
    session: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[CourtOut]:
    """Return courts that are free at the given date + time slot (for tournament creation)."""
    repo = TournamentRepository(session)
    time_str = start_time + ':00' if len(start_time) == 5 else start_time
    courts = await repo.get_available_courts(date, time_str, duration_hours)
    return courts


@router.get("/{court_id}/slots", response_model=list[SlotOut])
async def get_slots(
    court_id: int,
    date: date = Query(..., description="YYYY-MM-DD"),
    session: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[SlotOut]:
    service = CourtService(session)
    return await service.get_slots(court_id, date)
