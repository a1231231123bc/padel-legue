from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict, Field

from app.models.booking import BookingStatus


class BookingPlayerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    is_confirmed: bool
    joined_at: datetime


class BookingCreate(BaseModel):
    court_id: int
    date: date
    start_time: time
    duration_hours: int = Field(default=1, ge=1, le=4)
    player_ids: list[int] = []   # additional players (besides organizer)
    payment_method: str | None = None


class BookingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    court_id: int
    organizer_id: int
    date: date
    start_time: time
    end_time: time
    duration_hours: int
    status: BookingStatus
    total_price: float
    currency: str
    payment_method: str | None
    reminder_sent: bool
    created_at: datetime
    players: list[BookingPlayerOut] = []


class BookingStatusUpdate(BaseModel):
    status: BookingStatus
