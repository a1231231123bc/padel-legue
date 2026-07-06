from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Court(Base):
    __tablename__ = "courts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Tenant. Nullable during the expand phase (migration 0027); tightened to
    # NOT NULL once all court-creation paths set it.
    league_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("leagues.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    maps_url: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # Type: indoor / outdoor
    court_type: Mapped[str] = mapped_column(String(32), nullable=False, default="indoor")
    # Surface: artificial_grass / concrete / etc.
    surface: Mapped[str] = mapped_column(String(64), nullable=False, default="artificial_grass")

    price_per_hour: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="RUB")
    capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=4)

    rating: Mapped[float] = mapped_column(Float, nullable=False, default=5.0)
    reviews_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Amenities stored as array: ["shower", "parking", "cafe", "equipment_rental"]
    amenities: Mapped[list[str]] = mapped_column(
        ARRAY(String), nullable=False, default=list
    )

    image_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Working hours (simple: "08:00" - "22:00")
    open_time: Mapped[str] = mapped_column(String(5), nullable=False, default="08:00")
    close_time: Mapped[str] = mapped_column(String(5), nullable=False, default="22:00")
    # Slot duration in minutes
    slot_duration: Mapped[int] = mapped_column(Integer, nullable=False, default=60)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    bookings: Mapped[list["Booking"]] = relationship(  # noqa: F821
        "Booking", back_populates="court"
    )

    def __repr__(self) -> str:
        return f"<Court id={self.id} name={self.name!r} type={self.court_type}>"
