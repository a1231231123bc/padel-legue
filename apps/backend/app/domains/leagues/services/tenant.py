"""Tenant resolution — figure out which league a request belongs to.

The super-app carries the active league in a request header
(``X-League-Id`` or ``X-League-Slug``). Legacy clients (the Telegram Mini
App) send neither, so we fall back to the default league — this is what
keeps the existing product working while the platform grows tenants.

Isolation rule: every league-scoped query MUST filter by the resolved
``league_id``. Resolve once per request via ``get_current_league`` and pass
it down; never trust a ``league_id`` coming from the request body.
"""

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user
from app.domains.leagues.models.league import (
    League,
    LeagueMembership,
    MembershipStatus,
)
from app.models.user import User

# The tenant every pre-pivot row was backfilled into (migration 0027).
DEFAULT_LEAGUE_SLUG = "padelbook"


async def resolve_league(
    db: AsyncSession,
    *,
    league_id: int | None = None,
    slug: str | None = None,
) -> League | None:
    stmt = select(League)
    if league_id is not None:
        stmt = stmt.where(League.id == league_id)
    elif slug is not None:
        stmt = stmt.where(League.slug == slug)
    else:
        return None
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_current_league(
    x_league_id: int | None = Header(None, alias="X-League-Id"),
    x_league_slug: str | None = Header(None, alias="X-League-Slug"),
    db: AsyncSession = Depends(get_db),
) -> League:
    """Resolve the active league for this request.

    Precedence: X-League-Id → X-League-Slug → default league. Missing/unknown
    headers fall back to the default so legacy Telegram traffic keeps working.
    """
    league: League | None = None
    if x_league_id is not None:
        league = await resolve_league(db, league_id=x_league_id)
    elif x_league_slug:
        league = await resolve_league(db, slug=x_league_slug)

    if league is None:
        league = await resolve_league(db, slug=DEFAULT_LEAGUE_SLUG)

    if league is None:
        # Only happens if the default-league backfill never ran.
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No league resolved and default league is missing",
        )
    return league


async def get_membership(
    db: AsyncSession, league_id: int, user_id: int
) -> LeagueMembership | None:
    stmt = select(LeagueMembership).where(
        LeagueMembership.league_id == league_id,
        LeagueMembership.user_id == user_id,
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_or_create_membership(
    db: AsyncSession, league_id: int, user_id: int
) -> LeagueMembership:
    membership = await get_membership(db, league_id, user_id)
    if membership is None:
        membership = LeagueMembership(league_id=league_id, user_id=user_id)
        db.add(membership)
        await db.flush()
    return membership


async def require_league_member(
    current_user: User = Depends(get_current_user),
    league: League = Depends(get_current_league),
    db: AsyncSession = Depends(get_db),
) -> LeagueMembership:
    """Guard: the caller must be an active member of the resolved league."""
    membership = await get_membership(db, league.id, current_user.id)
    if membership is None or membership.status != MembershipStatus.active.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not a member of this league",
        )
    return membership
