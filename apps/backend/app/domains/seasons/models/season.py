"""Season / Division / SeasonEntry / Standing.

Follows the string-backed-enum convention of the rest of the codebase.
``Standing`` is a derived aggregate (see the domain docstring) but is
persisted so clients can read it cheaply and so ranks are stable between
recomputes.
"""

from datetime import date, datetime
from enum import Enum

from sqlalchemy import (
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class SeasonStatus(str, Enum):
    upcoming = "upcoming"
    active = "active"
    finished = "finished"


class Season(Base):
    __tablename__ = "seasons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    league_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("leagues.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=SeasonStatus.upcoming.value
    )
    starts_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    ends_on: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Scoring config for standings, e.g. {"points_per_win": 3, "points_per_match": 0}.
    points_rules: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    divisions: Mapped[list["Division"]] = relationship(
        "Division", back_populates="season", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Season id={self.id} league={self.league_id} name={self.name!r}>"


class Division(Base):
    """A tier within a season. Lower ``tier`` = stronger (tier 1 = top)."""

    __tablename__ = "divisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    season_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    tier: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    # End-of-season movement between adjacent tiers.
    promote_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    relegate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    season: Mapped["Season"] = relationship("Season", back_populates="divisions")
    entries: Mapped[list["SeasonEntry"]] = relationship(
        "SeasonEntry", back_populates="division", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Division id={self.id} season={self.season_id} tier={self.tier}>"


class SeasonEntry(Base):
    """One membership enrolled in one division for the season."""

    __tablename__ = "season_entries"
    __table_args__ = (
        UniqueConstraint("division_id", "membership_id", name="uq_division_entry"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    division_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("divisions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    membership_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("league_memberships.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    seed: Mapped[int | None] = mapped_column(Integer, nullable=True)

    division: Mapped["Division"] = relationship("Division", back_populates="entries")

    def __repr__(self) -> str:
        return f"<SeasonEntry div={self.division_id} member={self.membership_id}>"


class Standing(Base):
    """Derived season-long table row for a member in a division.

    Rebuilt by ``recompute_division_standings``; never written by hand.
    """

    __tablename__ = "standings"
    __table_args__ = (
        UniqueConstraint("division_id", "membership_id", name="uq_division_standing"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    division_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("divisions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    membership_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("league_memberships.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )

    played: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    won: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    points: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return (
            f"<Standing div={self.division_id} member={self.membership_id} "
            f"pts={self.points} rank={self.rank}>"
        )
