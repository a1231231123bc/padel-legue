from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.user import UserLevel, UserRole

ThemeScope = Literal["off", "me", "all"]


class UserBase(BaseModel):
    telegram_id: int
    username: str | None = None
    first_name: str
    last_name: str | None = None
    photo_url: str | None = None
    level: UserLevel = UserLevel.c


class UserCreate(UserBase):
    language: str | None = None


class UserUpdate(BaseModel):
    community_chat_id: int | None = None
    username: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    photo_url: str | None = None
    level: UserLevel | None = None
    gender: Literal["female", "male"] | None = None
    language: Literal["ru", "en"] | None = None
    god_mode: bool = True  # applied only when sent

    @field_validator("level", mode="before")
    @classmethod
    def normalize_level(cls, value):
        if value is None:
            return value
        if isinstance(value, str):
            return value.strip().upper()
        return value


class AdminUserGrantRequest(BaseModel):
    telegram_id: int
    role: UserRole
    organizer_approved: bool = False


class AdminUserGenderRequest(BaseModel):
    gender: Literal["female", "male"] | None


class AdminUserRatingRequest(BaseModel):
    rating: float = Field(ge=1.0, le=7.0)


class UserOut(UserBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: UserRole
    gender: str | None = None
    language: str | None = None
    community_chat_id: int | None = None
    organizer_approved: bool
    is_active: bool
    games_count: int
    wins_count: int
    rating: float
    rating_level: str | None = None  # level band of the rating (D- … C+, B)
    created_at: datetime

    @property
    def full_name(self) -> str:
        if self.last_name:
            return f"{self.first_name} {self.last_name}"
        return self.first_name


class MeOut(UserOut):
    """The caller's own profile. ``role`` is the one in force right now: a
    player's while an admin keeps god mode off."""

    can_god_mode: bool = False
    god_mode: bool = False
    holiday_theme: bool = False  # the app is drawn in the holiday theme for the caller
    theme_scope: ThemeScope | None = None  # only for those who may switch it


class ThemeUpdate(BaseModel):
    scope: ThemeScope


class RatingEntry(BaseModel):
    rank: int | None  # None when the player is outside the board (inactive / other band)
    user_id: int
    first_name: str
    last_name: str | None = None
    username: str | None = None
    photo_url: str | None = None
    level: str
    rating: float
    rating_level: str  # level band of the rating (D- … C+, B)
    games_count: int
    wins_count: int
    delta_30d: float  # rating change over the last 30 days


class RatingBoard(BaseModel):
    total: int
    players: list[RatingEntry]
    me: RatingEntry | None = None
