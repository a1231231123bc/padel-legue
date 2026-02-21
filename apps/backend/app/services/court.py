from datetime import date

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.court import CourtRepository
from app.schemas.court import CourtCreate, CourtOut, SlotOut


class CourtService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = CourtRepository(session)

    async def list_courts(self, court_type: str | None = None) -> list[CourtOut]:
        courts = await self._repo.list_active(court_type)
        return [CourtOut.model_validate(c) for c in courts]

    async def get_court(self, court_id: int) -> CourtOut:
        court = await self._repo.get_by_id(court_id)
        if not court:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Court not found")
        return CourtOut.model_validate(court)

    async def create_court(self, data: CourtCreate) -> CourtOut:
        court = await self._repo.create(data)
        return CourtOut.model_validate(court)

    async def get_slots(self, court_id: int, booking_date: date) -> list[SlotOut]:
        court = await self._repo.get_by_id(court_id)
        if not court:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Court not found")
        return await self._repo.get_available_slots(court, booking_date)
