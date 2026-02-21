from datetime import date, time, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import Booking, BookingStatus
from app.models.court import Court
from app.schemas.court import CourtCreate, SlotOut


class CourtRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, court_id: int) -> Court | None:
        return await self._session.get(Court, court_id)

    async def list_active(self, court_type: str | None = None) -> list[Court]:
        q = select(Court).where(Court.is_active == True)  # noqa: E712
        if court_type:
            q = q.where(Court.court_type == court_type)
        result = await self._session.execute(q.order_by(Court.rating.desc()))
        return list(result.scalars().all())

    async def create(self, data: CourtCreate) -> Court:
        court = Court(**data.model_dump())
        self._session.add(court)
        await self._session.flush()
        await self._session.refresh(court)
        return court

    async def get_available_slots(
        self, court: Court, booking_date: date
    ) -> list[SlotOut]:
        """Generate time slots and mark which are taken."""
        # Fetch booked slots for this court on this date
        result = await self._session.execute(
            select(Booking.start_time).where(
                Booking.court_id == court.id,
                Booking.date == booking_date,
                Booking.status.in_([BookingStatus.confirmed, BookingStatus.pending]),
            )
        )
        booked_times = {row[0] for row in result.all()}

        slots: list[SlotOut] = []
        open_h, open_m = map(int, court.open_time.split(":"))
        close_h, close_m = map(int, court.close_time.split(":"))

        current = time(open_h, open_m)
        close = time(close_h, close_m)

        while current < close:
            slot_time_str = current.strftime("%H:%M")
            # Last slot: must finish before close_time
            end_dt = (
                timedelta(hours=current.hour, minutes=current.minute)
                + timedelta(minutes=court.slot_duration)
            )
            end_h = int(end_dt.total_seconds() // 3600)
            end_m = int((end_dt.total_seconds() % 3600) // 60)
            if end_h > close_h or (end_h == close_h and end_m > close_m):
                break

            slots.append(
                SlotOut(
                    time=slot_time_str,
                    is_available=current not in booked_times,
                )
            )
            # Advance by slot_duration
            next_dt = end_dt
            next_h = int(next_dt.total_seconds() // 3600)
            next_m = int((next_dt.total_seconds() % 3600) // 60)
            current = time(next_h, next_m)

        return slots
