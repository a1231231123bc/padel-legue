from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CourtOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    court_type: str
    surface: str
    price_per_hour: float
    currency: str
    capacity: int
    rating: float
    reviews_count: int
    amenities: list[str]
    image_url: str | None
    is_active: bool
    open_time: str
    close_time: str
    slot_duration: int
    created_at: datetime


class CourtCreate(BaseModel):
    name: str
    description: str | None = None
    court_type: str = "indoor"
    surface: str = "artificial_grass"
    price_per_hour: float = Field(gt=0)
    currency: str = "AED"
    capacity: int = Field(default=4, ge=2, le=10)
    amenities: list[str] = []
    image_url: str | None = None
    open_time: str = "08:00"
    close_time: str = "22:00"
    slot_duration: int = Field(default=60, ge=30, le=120)


class SlotOut(BaseModel):
    time: str          # "15:00"
    is_available: bool
