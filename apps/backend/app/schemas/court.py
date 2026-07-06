from datetime import datetime

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field


class CourtOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    maps_url: str | None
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
    maps_url: str | None = None
    court_type: str = "indoor"
    surface: str = "artificial_grass"
    price_per_hour: float = Field(gt=0)
    currency: str = "RUB"
    capacity: int = Field(default=4, ge=2, le=10)
    amenities: list[str] = []
    image_url: str | None = None
    open_time: str = "08:00"
    close_time: str = "22:00"
    slot_duration: int = Field(default=60, ge=30, le=120)


class AdminCourtCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    maps_url: AnyHttpUrl


class AdminCourtUpdateRequest(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=128)
    maps_url: AnyHttpUrl | None = None
    is_active: bool | None = None


class SlotOut(BaseModel):
    time: str          # "15:00"
    is_available: bool
