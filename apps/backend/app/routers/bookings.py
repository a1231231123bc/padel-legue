from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user
from app.models.booking import BookingStatus
from app.models.user import User
from app.schemas.booking import BookingCreate, BookingOut, BookingStatusUpdate
from app.services.booking import BookingService

router = APIRouter()


@router.post("/", response_model=BookingOut, status_code=201)
async def create_booking(
    data: BookingCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> BookingOut:
    service = BookingService(session)
    return await service.create_booking(data, current_user.id)


@router.get("/", response_model=list[BookingOut])
async def list_my_bookings(
    status: BookingStatus | None = Query(None),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[BookingOut]:
    service = BookingService(session)
    return await service.list_my_bookings(current_user.id, status)


@router.get("/{booking_id}", response_model=BookingOut)
async def get_booking(
    booking_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> BookingOut:
    service = BookingService(session)
    return await service.get_booking(booking_id, current_user.id)


@router.patch("/{booking_id}/status", response_model=BookingOut)
async def update_status(
    booking_id: int,
    data: BookingStatusUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> BookingOut:
    service = BookingService(session)
    return await service.update_status(booking_id, data, current_user.id)


@router.post("/{booking_id}/cancel", response_model=BookingOut)
async def cancel_booking(
    booking_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> BookingOut:
    service = BookingService(session)
    return await service.cancel_booking(booking_id, current_user.id)
