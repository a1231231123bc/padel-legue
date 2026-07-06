"""Pydantic IO for the seasons domain."""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class DivisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    season_id: int
    name: str
    tier: int
    promote_count: int
    relegate_count: int


class SeasonOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    league_id: int
    name: str
    status: str
    starts_on: date | None = None
    ends_on: date | None = None
    points_rules: dict = Field(default_factory=dict)


class SeasonDetail(SeasonOut):
    divisions: list[DivisionOut] = Field(default_factory=list)


class SeasonCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    starts_on: date | None = None
    ends_on: date | None = None
    points_rules: dict = Field(default_factory=dict)


class DivisionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    tier: int = Field(default=1, ge=1)
    promote_count: int = Field(default=0, ge=0)
    relegate_count: int = Field(default=0, ge=0)


class EnrollBody(BaseModel):
    membership_id: int
    seed: int | None = None


class StandingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    division_id: int
    membership_id: int
    played: int
    won: int
    points: float
    rank: int | None = None


class PromotionPreview(BaseModel):
    division_id: int
    promote: list[int] = Field(default_factory=list)
    relegate: list[int] = Field(default_factory=list)
