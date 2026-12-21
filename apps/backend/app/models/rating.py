"""Global player rating history.

One ``RatingChange`` row per (user, match) whenever a completed match moves
the player's global rating (``users.rating``). It makes the update
idempotent (a match is never applied twice), lets an admin revert a wrong
result exactly, and powers the "+0.04 за 30 дней" trend on the leaderboard.
"""

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class RatingChange(Base):
    __tablename__ = "rating_changes"
    __table_args__ = (UniqueConstraint("user_id", "match_id", name="uq_rating_change_user_match"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    match_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("tournament_matches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rating_before: Mapped[float] = mapped_column(Float, nullable=False)
    rating_after: Mapped[float] = mapped_column(Float, nullable=False)
    delta: Mapped[float] = mapped_column(Float, nullable=False)
    won: Mapped[bool] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
