from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator

from app.models.user import UserLevel, UserRole


class UserBase(BaseModel):
    telegram_id: int
    username: str | None = None
    first_name: str
    last_name: str | None = None
    photo_url: str | None = None
    level: UserLevel = UserLevel.c


class UserCreate(UserBase):
    pass


class UserUpdate(BaseModel):
    community_chat_id: int | None = None
    username: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    photo_url: str | None = None
    level: UserLevel | None = None

    @field_validator("community_chat_id")
    @classmethod
    def only_unlink_chat(cls, value):
        # A community chat is linked by the bot (it checks that the user is
        # an admin of that chat). From the app it can only be unlinked —
        # otherwise anyone could point announcements at a chat they don't own.
        if value is not None:
            raise ValueError("community_chat_id can only be cleared here; link a chat via the bot")
        return value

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


class UserOut(UserBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: UserRole
    community_chat_id: int | None = None
    organizer_approved: bool
    is_active: bool
    games_count: int
    wins_count: int
    rating: float
    created_at: datetime

    @property
    def full_name(self) -> str:
        if self.last_name:
            return f"{self.first_name} {self.last_name}"
        return self.first_name


class RatingEntry(BaseModel):
    rank: int | None  # None until the player has played a rated match
    user_id: int
    first_name: str
    last_name: str | None = None
    username: str | None = None
    photo_url: str | None = None
    level: str
    rating: float
    games_count: int
    wins_count: int
    delta_30d: float  # rating change over the last 30 days


class RatingBoard(BaseModel):
    total: int
    players: list[RatingEntry]
    me: RatingEntry | None = None
