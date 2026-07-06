import random
import string
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.booking import Booking, BookingPlayer, BookingStatus
from app.models.court import Court
from app.schemas.booking import BookingCreate


def _generate_code() -> str:
    suffix = "".join(random.choices(string.digits, k=4))
    return f"PDB-{suffix}"


class BookingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, booking_id: int) -> Booking | None:
        result = await self._session.execute(
            select(Booking)
            .options(selectinload(Booking.players))
            .where(Booking.id == booking_id)
        )
        return result.scalar_one_or_none()

    async def get_by_code(self, code: str) -> Booking | None:
        result = await self._session.execute(
            select(Booking)
            .options(selectinload(Booking.players))
            .where(Booking.code == code)
        )
        return result.scalar_one_or_none()

    async def list_by_user(
        self, user_id: int, status: BookingStatus | None = None
    ) -> list[Booking]:
        q = (
            select(Booking)
            .options(selectinload(Booking.players))
            .where(Booking.organizer_id == user_id)
        )
        if status:
            q = q.where(Booking.status == status)
        result = await self._session.execute(q.order_by(Booking.date.desc(), Booking.start_time.desc()))
        return list(result.scalars().all())

    async def create(
        self, data: BookingCreate, organizer_id: int, court: Court
    ) -> Booking:
        # Calculate end_time and price
        start = data.start_time
        end_delta = timedelta(
            hours=start.hour, minutes=start.minute
        ) + timedelta(hours=data.duration_hours)
        from datetime import time
        end = time(int(end_delta.total_seconds() // 3600), int((end_delta.total_seconds() % 3600) // 60))

        total_price = court.price_per_hour * data.duration_hours

        # Ensure unique code
        code = _generate_code()
        while await self.get_by_code(code):
            code = _generate_code()

        booking = Booking(
            code=code,
            court_id=data.court_id,
            organizer_id=organizer_id,
            # A booking belongs to the same league as its court.
            league_id=court.league_id,
            date=data.date,
            start_time=start,
            end_time=end,
            duration_hours=data.duration_hours,
            status=BookingStatus.pending,
            total_price=total_price,
            currency=court.currency,
            payment_method=data.payment_method,
        )
        self._session.add(booking)
        await self._session.flush()

        # Add organizer as player (auto-confirmed)
        organizer_player = BookingPlayer(
            booking_id=booking.id,
            user_id=organizer_id,
            is_confirmed=True,
        )
        self._session.add(organizer_player)

        # Add extra players
        for pid in data.player_ids:
            if pid != organizer_id:
                player = BookingPlayer(
                    booking_id=booking.id,
                    user_id=pid,
                    is_confirmed=False,
                )
                self._session.add(player)

        await self._session.flush()
        await self._session.refresh(booking)
        return booking

    async def update_status(self, booking: Booking, status: BookingStatus) -> Booking:
        booking.status = status
        await self._session.flush()
        await self._session.refresh(booking)
        return booking

    async def add_player(self, booking_id: int, user_id: int) -> BookingPlayer:
        player = BookingPlayer(booking_id=booking_id, user_id=user_id)
        self._session.add(player)
        await self._session.flush()
        return player
