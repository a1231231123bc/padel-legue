import enum
from datetime import date, datetime, time

from sqlalchemy import (
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Time,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class BookingStatus(str, enum.Enum):
    pending = "pending"       # awaiting payment
    confirmed = "confirmed"   # paid and confirmed
    cancelled = "cancelled"   # cancelled by user or system
    completed = "completed"   # session is done


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        # Prevent double-booking the same court slot
        UniqueConstraint("court_id", "date", "start_time", name="uq_court_slot"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Human-readable code like PDB-4821
    code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False, index=True)

    # Tenant. Nullable during the expand phase (migration 0027); tightened to
    # NOT NULL once all booking-creation paths set it.
    league_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("leagues.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    court_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("courts.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    organizer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    date: Mapped[date] = mapped_column(Date, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    duration_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    status: Mapped[BookingStatus] = mapped_column(
        Enum(BookingStatus), nullable=False, default=BookingStatus.pending
    )

    total_price: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="RUB")

    # Payment info
    payment_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    payment_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    # Reminder sent via bot?
    reminder_sent: Mapped[bool] = mapped_column(default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    court: Mapped["Court"] = relationship("Court", back_populates="bookings")  # noqa: F821
    organizer: Mapped["User"] = relationship(  # noqa: F821
        "User", back_populates="bookings", foreign_keys=[organizer_id]
    )
    players: Mapped[list["BookingPlayer"]] = relationship(
        "BookingPlayer", back_populates="booking", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Booking id={self.id} code={self.code} status={self.status}>"


class BookingPlayer(Base):
    """Many-to-many: booking ↔ users (participants)."""

    __tablename__ = "booking_players"
    __table_args__ = (
        UniqueConstraint("booking_id", "user_id", name="uq_booking_player"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Was the invite accepted?
    is_confirmed: Mapped[bool] = mapped_column(default=False, nullable=False)
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    booking: Mapped["Booking"] = relationship("Booking", back_populates="players")
    user: Mapped["User"] = relationship("User", back_populates="participations")

    def __repr__(self) -> str:
        return f"<BookingPlayer booking={self.booking_id} user={self.user_id}>"
