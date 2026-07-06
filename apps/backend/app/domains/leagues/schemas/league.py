"""Pydantic IO for the leagues domain."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class LeagueConfig(BaseModel):
    """Public, unauthenticated config the client fetches to theme itself.

    This is what makes the super-app "adapt" to a league at runtime:
    branding + feature flags + which formats/currency are enabled.
    """

    slug: str
    name: str
    sport: str
    currency: str
    branding: dict = Field(default_factory=dict)
    feature_flags: dict = Field(default_factory=dict)
    rules_md: str | None = None


class LeagueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    name: str
    description: str | None = None
    sport: str
    currency: str
    status: str
    is_public: bool
    branding: dict = Field(default_factory=dict)
    feature_flags: dict = Field(default_factory=dict)
    custom_domain: str | None = None
    created_at: datetime


class LeaguePublicOut(BaseModel):
    """League row for the onboarding picker: adds city + member count.

    ``city`` is read from ``branding.city``; ``members_count`` is computed.
    ``brand`` is the per-league accent (``branding.brand``) for re-theming.
    """

    id: int
    slug: str
    name: str
    city: str | None = None
    members_count: int = 0
    brand: str | None = None
    is_public: bool = True


class JoinBody(BaseModel):
    # Optional level picked during onboarding — applied to the new membership.
    level: str | None = None


class LeagueCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9][a-z0-9-]*$")
    name: str = Field(min_length=2, max_length=200)
    description: str | None = None
    sport: str = "padel"
    currency: str = "RUB"
    branding: dict = Field(default_factory=dict)
    feature_flags: dict = Field(default_factory=dict)
    is_public: bool = False


class LeagueUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = None
    currency: str | None = None
    branding: dict | None = None
    feature_flags: dict | None = None
    is_public: bool | None = None
    rules_md: str | None = None
    status: str | None = None


class MembershipOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    league_id: int
    user_id: int
    role: str
    status: str
    level: str
    rating: float
    games_count: int
    wins_count: int
    joined_at: datetime
