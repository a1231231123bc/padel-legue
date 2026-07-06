"""Seasons HTTP API. Mounted at /api/v1/seasons.

All endpoints are scoped to the resolved league (tenant). A season/division
that belongs to another league is treated as not found — tenant isolation.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user, require_organizer_or_admin
from app.domains.leagues.models.league import League
from app.domains.leagues.services.tenant import get_current_league
from app.domains.seasons.models.season import (
    Division,
    Season,
    SeasonEntry,
    SeasonStatus,
    Standing,
)
from app.domains.seasons.schemas.season import (
    DivisionCreate,
    DivisionOut,
    EnrollBody,
    PromotionPreview,
    SeasonCreate,
    SeasonDetail,
    SeasonOut,
    StandingOut,
)
from app.domains.seasons.services.standings import (
    promotion_relegation,
    recompute_division_standings,
)
from app.models.user import User

router = APIRouter()


async def _get_season_in_league(db: AsyncSession, season_id: int, league: League) -> Season:
    season = await db.get(Season, season_id)
    if season is None or season.league_id != league.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Season not found")
    return season


async def _get_division_in_league(
    db: AsyncSession, division_id: int, league: League
) -> Division:
    division = await db.get(Division, division_id)
    if division is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Division not found")
    await _get_season_in_league(db, division.season_id, league)  # tenant check
    return division


async def _divisions_of(db: AsyncSession, season_id: int) -> list[Division]:
    return list((await db.execute(
        select(Division).where(Division.season_id == season_id).order_by(Division.tier)
    )).scalars().all())


# ── Seasons ────────────────────────────────────────────────────

@router.get("", response_model=list[SeasonOut])
async def list_seasons(
    league: League = Depends(get_current_league),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[Season]:
    return list((await db.execute(
        select(Season).where(Season.league_id == league.id).order_by(Season.id.desc())
    )).scalars().all())


@router.post("", response_model=SeasonOut, status_code=status.HTTP_201_CREATED)
async def create_season(
    body: SeasonCreate,
    league: League = Depends(get_current_league),
    _: User = Depends(require_organizer_or_admin),
    db: AsyncSession = Depends(get_db),
) -> Season:
    season = Season(
        league_id=league.id,
        name=body.name,
        starts_on=body.starts_on,
        ends_on=body.ends_on,
        points_rules=body.points_rules,
        status=SeasonStatus.upcoming.value,
    )
    db.add(season)
    await db.flush()
    return season


@router.get("/{season_id}", response_model=SeasonDetail)
async def get_season(
    season_id: int,
    league: League = Depends(get_current_league),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> SeasonDetail:
    season = await _get_season_in_league(db, season_id, league)
    divisions = await _divisions_of(db, season_id)
    return SeasonDetail(
        **SeasonOut.model_validate(season).model_dump(),
        divisions=[DivisionOut.model_validate(d) for d in divisions],
    )


# ── Divisions ──────────────────────────────────────────────────

@router.post("/{season_id}/divisions", response_model=DivisionOut, status_code=status.HTTP_201_CREATED)
async def create_division(
    season_id: int,
    body: DivisionCreate,
    league: League = Depends(get_current_league),
    _: User = Depends(require_organizer_or_admin),
    db: AsyncSession = Depends(get_db),
) -> Division:
    await _get_season_in_league(db, season_id, league)
    division = Division(
        season_id=season_id,
        name=body.name,
        tier=body.tier,
        promote_count=body.promote_count,
        relegate_count=body.relegate_count,
    )
    db.add(division)
    await db.flush()
    return division


@router.post("/divisions/{division_id}/entries", status_code=status.HTTP_201_CREATED)
async def enroll_entry(
    division_id: int,
    body: EnrollBody,
    league: League = Depends(get_current_league),
    _: User = Depends(require_organizer_or_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _get_division_in_league(db, division_id, league)
    existing = (await db.execute(
        select(SeasonEntry).where(
            SeasonEntry.division_id == division_id,
            SeasonEntry.membership_id == body.membership_id,
        )
    )).scalar_one_or_none()
    if existing:
        return {"status": "already_enrolled", "entry_id": existing.id}
    entry = SeasonEntry(
        division_id=division_id, membership_id=body.membership_id, seed=body.seed
    )
    db.add(entry)
    await db.flush()
    return {"status": "enrolled", "entry_id": entry.id}


# ── Standings ──────────────────────────────────────────────────

@router.get("/divisions/{division_id}/standings", response_model=list[StandingOut])
async def get_standings(
    division_id: int,
    recompute: bool = False,
    league: League = Depends(get_current_league),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[Standing]:
    await _get_division_in_league(db, division_id, league)
    if recompute:
        return await recompute_division_standings(db, division_id)
    return list((await db.execute(
        select(Standing)
        .where(Standing.division_id == division_id)
        .order_by(Standing.rank.asc().nullslast())
    )).scalars().all())


@router.post("/divisions/{division_id}/recompute", response_model=list[StandingOut])
async def recompute_standings(
    division_id: int,
    league: League = Depends(get_current_league),
    _: User = Depends(require_organizer_or_admin),
    db: AsyncSession = Depends(get_db),
) -> list[Standing]:
    await _get_division_in_league(db, division_id, league)
    return await recompute_division_standings(db, division_id)


@router.get("/divisions/{division_id}/promotion", response_model=PromotionPreview)
async def promotion_preview(
    division_id: int,
    league: League = Depends(get_current_league),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> PromotionPreview:
    division = await _get_division_in_league(db, division_id, league)
    standings = list((await db.execute(
        select(Standing)
        .where(Standing.division_id == division_id)
        .order_by(Standing.rank.asc().nullslast())
    )).scalars().all())
    result = promotion_relegation(standings, division)
    return PromotionPreview(division_id=division_id, **result)
