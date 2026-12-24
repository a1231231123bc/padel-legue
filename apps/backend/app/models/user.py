from datetime import datetime
from enum import Enum

from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String, func, true
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.config import settings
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
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False, index=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    first_name: Mapped[str] = mapped_column(String(128), nullable=False)
    last_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    photo_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    level: Mapped[str] = mapped_column(String(4), nullable=False, default=UserLevel.c.value)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default=UserRole.user.value)
    # An admin's own switch (GOD_MODE_TELEGRAM_IDS lists who has it). Off: in the app they are a regular player until they
    # turn it on again. `role` stays, so nobody has to grant the rights back.
    god_mode: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False
    )
    # 'female' | 'male' | None (not set). Used by mixed-pairs tournaments.
    gender: Mapped[str | None] = mapped_column(String(8), nullable=True)
    # 'ru' | 'en': language of the bot's messages. Taken from Telegram on first
    # login, then follows the switch in the app.
    language: Mapped[str | None] = mapped_column(String(2), nullable=True)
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
        # Level and rating are one scale (club table). Picking a level the
        # rating doesn't fall into moves the rating to the middle of that
        # level's band; a level that already matches the rating keeps it.
        from app.services.rating import profile_level_for_rating, rating_for_level

        if self.rating is None or profile_level_for_rating(self.rating) != value:
            self.rating = rating_for_level(value)
        return value

    @property
    def rating_level(self) -> str:
        """Level band the current rating falls into (D- … C+, B)."""
        from app.services.rating import level_for_rating

        return level_for_rating(self.rating)

    @property
    def full_name(self) -> str:
        if self.last_name:
            return f"{self.first_name} {self.last_name}"
        return self.first_name

    @property
    def can_god_mode(self) -> bool:
        return (
            self.role in (UserRole.admin.value, UserRole.superadmin.value)
            and self.telegram_id in settings.god_mode_telegram_ids_set
        )

    @property
    def acting_role(self) -> str:
        """The role the app works with: an admin with god mode off is a player."""
        if self.can_god_mode and not self.god_mode:
            return UserRole.user.value
        return self.role

    @property
    def club_organizer(self) -> bool:
        """Shown as «организатор» in every game: a club with one group is run by its
        admins together. Whoever has the god mode switch counts as a player."""
        return (
            settings.community_chat_shared
            and self.is_active
            and self.role in (UserRole.admin.value, UserRole.superadmin.value)
            and not self.can_god_mode
        )

    @property
    def can_link_community_chat(self) -> bool:
        # By role, not acting_role: the club's group must stay linked when the
        # admin who linked it switches god mode off.
        if self.role == UserRole.organizer.value:
            return self.organizer_approved
        return self.role in (UserRole.admin.value, UserRole.superadmin.value)

    def __repr__(self) -> str:
        return f"<User id={self.id} tg={self.telegram_id} name={self.full_name!r}>"
