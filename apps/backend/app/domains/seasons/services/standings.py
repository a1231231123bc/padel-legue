"""Standings aggregation — derive the season table from matchday results.

A ``Standing`` row is never authoritative; it is recomputed from the
completed matchdays (tournaments) of a division. Call
``recompute_division_standings`` after a matchday finishes (or on demand).

Scoring is driven by the season's ``points_rules``:

    {"points_per_win": 3, "points_per_match": 0}

Defaults: 3 points per match won, 0 per match played. Ranking is by points,
then wins, then matches played, then membership_id for stability.
"""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.leagues.models.league import LeagueMembership
from app.domains.seasons.models.season import (
    Division,
    Season,
    SeasonEntry,
    Standing,
)
from app.models.tournament import MatchStatus, Tournament, TournamentMatch

DEFAULT_POINTS_PER_WIN = 3
DEFAULT_POINTS_PER_MATCH = 0


def _team_slots(m: TournamentMatch) -> tuple[set[int], set[int]]:
    team1 = {i for i in (m.team1_player1_id, m.team1_player2_id) if i}
    team2 = {i for i in (m.team2_player1_id, m.team2_player2_id) if i}
    return team1, team2


async def recompute_division_standings(
    db: AsyncSession, division_id: int
) -> list[Standing]:
    """Rebuild all Standing rows for a division from its matchday results.

    Returns the standings ordered by rank (rank 1 first).
    """
    division = await db.get(Division, division_id)
    if division is None:
        return []
    season = await db.get(Season, division.season_id)
    rules = (season.points_rules if season else None) or {}
    ppw = rules.get("points_per_win", DEFAULT_POINTS_PER_WIN)
    ppm = rules.get("points_per_match", DEFAULT_POINTS_PER_MATCH)

    # Enrolled members → their global user_id (matches carry user ids).
    entries = (await db.execute(
        select(SeasonEntry.membership_id, LeagueMembership.user_id)
        .join(LeagueMembership, LeagueMembership.id == SeasonEntry.membership_id)
        .where(SeasonEntry.division_id == division_id)
    )).all()
    user_to_membership = {user_id: mid for mid, user_id in entries}

    # Completed matches across this division's matchdays.
    matches = (await db.execute(
        select(TournamentMatch)
        .join(Tournament, Tournament.id == TournamentMatch.tournament_id)
        .where(
            Tournament.division_id == division_id,
            TournamentMatch.status == MatchStatus.completed,
        )
    )).scalars().all()

    played: dict[int, int] = defaultdict(int)
    won: dict[int, int] = defaultdict(int)
    for m in matches:
        team1, team2 = _team_slots(m)
        winners = team1 if m.winner_team == 1 else team2 if m.winner_team == 2 else set()
        for uid in team1 | team2:
            mid = user_to_membership.get(uid)
            if mid is None:
                continue  # a guest not enrolled in this division
            played[mid] += 1
            if uid in winners:
                won[mid] += 1

    # Upsert one Standing per enrolled member (0-filled if they didn't play).
    existing = {
        s.membership_id: s
        for s in (await db.execute(
            select(Standing).where(Standing.division_id == division_id)
        )).scalars().all()
    }

    rows: list[Standing] = []
    for membership_id in {mid for mid, _ in entries}:
        p = played.get(membership_id, 0)
        w = won.get(membership_id, 0)
        pts = w * ppw + p * ppm
        row = existing.get(membership_id)
        if row is None:
            row = Standing(division_id=division_id, membership_id=membership_id)
            db.add(row)
        row.played = p
        row.won = w
        row.points = pts
        rows.append(row)

    # Rank: points desc, wins desc, played asc, membership_id asc (stable).
    rows.sort(key=lambda r: (-r.points, -r.won, r.played, r.membership_id))
    for i, row in enumerate(rows, start=1):
        row.rank = i

    await db.flush()
    return rows


def promotion_relegation(
    standings: list[Standing], division: Division
) -> dict[str, list[int]]:
    """Given ranked standings, return membership_ids to promote / relegate."""
    ordered = sorted(standings, key=lambda r: (r.rank or 10**9))
    promote = [r.membership_id for r in ordered[: division.promote_count]] if division.promote_count else []
    relegate = (
        [r.membership_id for r in ordered[-division.relegate_count:]]
        if division.relegate_count
        else []
    )
    return {"promote": promote, "relegate": relegate}
