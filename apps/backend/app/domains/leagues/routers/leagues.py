"""Leagues HTTP API. Mounted at /api/v1/leagues.

Covers tenant discovery (super-app league picker), the public theming
config the client fetches to adapt itself, and membership join.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user, require_admin
from app.domains.leagues.models.league import (
    League,
    LeagueMembership,
    LeagueStatus,
    MembershipStatus,
)
from app.domains.leagues.schemas.league import (
    JoinBody,
    LeagueConfig,
    LeagueCreate,
    LeagueOut,
    LeaguePublicOut,
    LeagueUpdate,
    MembershipOut,
)
from app.domains.leagues.services.tenant import (
    get_or_create_membership,
    resolve_league,
)
from app.models.user import User

router = APIRouter()


# ── Discovery ──────────────────────────────────────────────────

@router.get("", response_model=list[LeaguePublicOut])
async def list_public_leagues(db: AsyncSession = Depends(get_db)) -> list[LeaguePublicOut]:
    """Public, active leagues — the onboarding league picker feed.

    Each row carries a live member count plus city/brand pulled from the
    league's ``branding`` JSON, so the picker renders exactly like the design.
    """
    active = MembershipStatus.active.value
    rows = (await db.execute(
        select(
            League,
            func.count(LeagueMembership.id).filter(
                LeagueMembership.status == active
            ),
        )
        .outerjoin(LeagueMembership, LeagueMembership.league_id == League.id)
        .where(League.is_public.is_(True), League.status == LeagueStatus.active.value)
        .group_by(League.id)
        .order_by(League.name)
    )).all()
    return [
        LeaguePublicOut(
            id=league.id,
            slug=league.slug,
            name=league.name,
            city=(league.branding or {}).get("city"),
            members_count=count or 0,
            brand=(league.branding or {}).get("brand"),
            is_public=league.is_public,
        )
        for league, count in rows
    ]


@router.get("/me", response_model=list[MembershipOut])
async def my_memberships(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[LeagueMembership]:
    """Leagues the current user belongs to ('Мои лиги')."""
    rows = (await db.execute(
        select(LeagueMembership)
        .where(
            LeagueMembership.user_id == current_user.id,
            LeagueMembership.status == MembershipStatus.active.value,
        )
    )).scalars().all()
    return list(rows)


@router.get("/{slug}/config", response_model=LeagueConfig)
async def league_config(slug: str, db: AsyncSession = Depends(get_db)) -> LeagueConfig:
    """Unauthenticated theming config — how the client adapts to a league."""
    league = await resolve_league(db, slug=slug)
    if league is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="League not found")
    return LeagueConfig(
        slug=league.slug,
        name=league.name,
        sport=league.sport,
        currency=league.currency,
        branding=league.branding,
        feature_flags=league.feature_flags,
        rules_md=league.rules_md,
    )


# ── Membership ─────────────────────────────────────────────────

@router.post("/{slug}/join", response_model=MembershipOut)
async def join_league(
    slug: str,
    body: JoinBody | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LeagueMembership:
    league = await resolve_league(db, slug=slug)
    if league is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="League not found")
    if not league.is_public:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This league is invite-only",
        )
    membership = await get_or_create_membership(db, league.id, current_user.id)
    if membership.status != MembershipStatus.active.value:
        membership.status = MembershipStatus.active.value
    # Apply the level chosen during onboarding.
    if body and body.level:
        membership.level = body.level.strip().upper()
    await db.flush()
    return membership


# ── Admin CRUD ─────────────────────────────────────────────────

@router.post("", response_model=LeagueOut, status_code=status.HTTP_201_CREATED)
async def create_league(
    body: LeagueCreate,
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> League:
    existing = await resolve_league(db, slug=body.slug)
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Slug already taken")
    league = League(
        slug=body.slug,
        name=body.name,
        description=body.description,
        sport=body.sport,
        currency=body.currency,
        branding=body.branding,
        feature_flags=body.feature_flags,
        is_public=body.is_public,
        status=LeagueStatus.draft.value,
    )
    db.add(league)
    await db.flush()
    return league


@router.patch("/{league_id}", response_model=LeagueOut)
async def update_league(
    league_id: int,
    body: LeagueUpdate,
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> League:
    league = await resolve_league(db, league_id=league_id)
    if league is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="League not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(league, field, value)
    await db.flush()
    return league
