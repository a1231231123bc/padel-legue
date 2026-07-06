"""League (tenant) + LeagueMembership (per-league identity).

Follows the same conventions as ``app.models.user``: string-backed Python
enums stored in ``String`` columns (not native PG enums) so migrations stay
simple.
"""

from datetime import datetime
from enum import Enum

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class LeagueStatus(str, Enum):
    draft = "draft"
    active = "active"
    archived = "archived"


class MembershipRole(str, Enum):
    player = "player"
    organizer = "organizer"
    admin = "admin"


class MembershipStatus(str, Enum):
    active = "active"
    suspended = "suspended"
    left = "left"


class League(Base):
    """A tenant. One organization running competitions on the platform."""

    __tablename__ = "leagues"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    sport: Mapped[str] = mapped_column(String(32), nullable=False, default="padel")
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="RUB")

    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=LeagueStatus.draft.value
    )
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # White-label: logo, colors, theme tokens consumed by the client at runtime.
    branding: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # Toggles for optional modules (seasons, bookings, payments, …).
    feature_flags: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # Per-league payment provider config (provider name + credentials ref).
    # Empty = platform default. Enables ЮKassa-for-RU / Ziina-for-AE per tenant.
    payment_config: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    custom_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rules_md: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    memberships: Mapped[list["LeagueMembership"]] = relationship(
        "LeagueMembership", back_populates="league", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<League id={self.id} slug={self.slug!r} status={self.status}>"


class LeagueMembership(Base):
    """A user's identity *within* one league: role, level, rating, stats.

    Global ``User`` stays the person; this row is what that person is inside
    a given league. Rating/level/stats are deliberately per-membership.
    """

    __tablename__ = "league_memberships"
    __table_args__ = (
        UniqueConstraint("league_id", "user_id", name="uq_league_member"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    league_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("leagues.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    role: Mapped[str] = mapped_column(
        String(16), nullable=False, default=MembershipRole.player.value
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=MembershipStatus.active.value
    )

    # Per-league skill + performance (mirrors legacy User columns, scoped here).
    level: Mapped[str] = mapped_column(String(4), nullable=False, default="C")
    rating: Mapped[float] = mapped_column(Float, nullable=False, default=5.0)
    games_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wins_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    league: Mapped["League"] = relationship("League", back_populates="memberships")

    def __repr__(self) -> str:
        return (
            f"<LeagueMembership league={self.league_id} user={self.user_id} "
            f"role={self.role}>"
        )
