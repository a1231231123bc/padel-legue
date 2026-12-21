from datetime import datetime
from enum import Enum

from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.database import Base


class UserRole(str, Enum):
    user = "user"
    organizer = "organizer"
    admin = "admin"
    superadmin = "superadmin"


class UserLevel(str, Enum):
    d_minus = "D-"
    d = "D"
    d_plus = "D+"
    c_minus = "C-"
    c = "C"
    c_plus = "C+"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Telegram is now one identity among several (auth_identities); nullable
    # since 0029 so OAuth-only users (Apple/Google/VK) can exist.
    telegram_id: Mapped[int | None] = mapped_column(
        BigInteger, unique=True, nullable=True, index=True
    )
    # Phone identity (Padel League phone/SMS login). One phone → one account.
    # Nullable + unique: legacy Telegram-only users keep NULL (Postgres allows
    # many NULLs under a unique constraint).
    phone: Mapped[str | None] = mapped_column(
        String(20), unique=True, nullable=True, index=True
    )
    # Home city, collected in the onboarding profile step.
    city: Mapped[str | None] = mapped_column(String(128), nullable=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    first_name: Mapped[str] = mapped_column(String(128), nullable=False)
    last_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    photo_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    level: Mapped[str] = mapped_column(String(4), nullable=False, default=UserLevel.c.value)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default=UserRole.user.value)
    organizer_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    community_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    community_chat_thread_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    games_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    wins_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Global rating on the 1.0–7.0 padel scale (see app/services/rating.py).
    # Starts from the self-assessed level, then moves after every match.
    rating: Mapped[float] = mapped_column(default=3.0, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Bookings created by this user
    bookings: Mapped[list["Booking"]] = relationship(  # noqa: F821
        "Booking", back_populates="organizer", foreign_keys="Booking.organizer_id"
    )
    # Bookings this user participates in
    participations: Mapped[list["BookingPlayer"]] = relationship(  # noqa: F821
        "BookingPlayer", back_populates="user"
    )
    # Tournaments organised by this user
    organized_tournaments: Mapped[list["Tournament"]] = relationship(  # noqa: F821
        "Tournament", back_populates="organizer"
    )
    # Tournaments this user participates in
    tournament_participations: Mapped[list["TournamentParticipant"]] = relationship(  # noqa: F821
        "TournamentParticipant", back_populates="user", foreign_keys="TournamentParticipant.user_id"
    )

    @validates("level")
    def _sync_rating_with_level(self, _key: str, value: str) -> str:
        # Until the first match, the rating simply mirrors the chosen level.
        from app.services.rating import rating_for_level

        if not self.games_count:
            self.rating = rating_for_level(value)
        return value

    @property
    def full_name(self) -> str:
        if self.last_name:
            return f"{self.first_name} {self.last_name}"
        return self.first_name

    def __repr__(self) -> str:
        return f"<User id={self.id} tg={self.telegram_id} name={self.full_name!r}>"
