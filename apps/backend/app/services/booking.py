from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import BookingStatus
from app.repositories.booking import BookingRepository
from app.repositories.court import CourtRepository
from app.repositories.user import UserRepository
from app.schemas.booking import BookingCreate, BookingOut, BookingStatusUpdate


class BookingService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = BookingRepository(session)
        self._court_repo = CourtRepository(session)
        self._user_repo = UserRepository(session)

    async def create_booking(self, data: BookingCreate, organizer_id: int) -> BookingOut:
        court = await self._court_repo.get_by_id(data.court_id)
        if not court:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Court not found")

        # Check slot availability
        slots = await self._court_repo.get_available_slots(court, data.date)
        start_str = data.start_time.strftime("%H:%M")
        slot = next((s for s in slots if s.time == start_str), None)
        if not slot or not slot.is_available:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This time slot is already booked",
            )

        booking = await self._repo.create(data, organizer_id, court)
        return BookingOut.model_validate(booking)

    async def get_booking(self, booking_id: int, user_id: int) -> BookingOut:
        booking = await self._repo.get_by_id(booking_id)
        if not booking:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")
        if booking.organizer_id != user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
        return BookingOut.model_validate(booking)

    async def list_my_bookings(
        self, user_id: int, status_filter: BookingStatus | None = None
    ) -> list[BookingOut]:
        bookings = await self._repo.list_by_user(user_id, status_filter)
        return [BookingOut.model_validate(b) for b in bookings]

    async def update_status(
        self, booking_id: int, data: BookingStatusUpdate, user_id: int
    ) -> BookingOut:
        booking = await self._repo.get_by_id(booking_id)
        if not booking:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")
        if booking.organizer_id != user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
        updated = await self._repo.update_status(booking, data.status)
        return BookingOut.model_validate(updated)

    async def cancel_booking(self, booking_id: int, user_id: int) -> BookingOut:
        booking = await self._repo.get_by_id(booking_id)
        if not booking:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")
        if booking.organizer_id != user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
        if booking.status == BookingStatus.cancelled:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Already cancelled")
        updated = await self._repo.update_status(booking, BookingStatus.cancelled)
        return BookingOut.model_validate(updated)
