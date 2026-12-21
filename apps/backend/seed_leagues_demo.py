"""Demo seed: two themed public leagues with seasons, divisions and live
standings, so the new app has something to click through.

Run inside the backend container:
    docker compose exec backend python /app/seed_leagues_demo.py
"""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.config import settings
from app.domains.leagues.models.league import League, LeagueMembership, LeagueStatus
from app.domains.seasons.models.season import (
    Division,
    Season,
    SeasonEntry,
    SeasonStatus,
)
from app.domains.seasons.services.standings import recompute_division_standings
from app.models.tournament import MatchStatus, Tournament, TournamentMatch
from app.models.user import User

LEAGUES = [
    {
        "slug": "msk",
        "name": "Московская лига",
        "description": "Падел-лига Москвы",
        "currency": "RUB",
        "branding": {"primary": "#dc2626", "accent": "#f59e0b", "emoji": "🏆", "bg": "#1a1226"},
        "players": ["Иван", "Пётр", "Алексей", "Дмитрий", "Сергей", "Николай"],
    },
    {
        "slug": "dubai",
        "name": "Dubai Padel",
        "description": "Padel league in Dubai",
        "currency": "AED",
        "branding": {"primary": "#0ea5e9", "accent": "#22d3ee", "emoji": "🌴", "bg": "#0c1a2e"},
        "players": ["Omar", "Khalid", "Sami", "Yusuf", "Adam", "Zaid"],
    },
]

# Match results within the top division: (winner_idx, loser_idx) among enrolled.
FIXTURES = [(0, 1), (2, 3), (0, 2), (1, 3), (0, 3), (2, 1)]


async def seed_league(db: AsyncSession, spec: dict, tg_base: int) -> None:
    existing = (await db.execute(select(League).where(League.slug == spec["slug"]))).scalar_one_or_none()
    if existing:
        print(f"  league {spec['slug']} exists, skipping")
        return

    league = League(
        slug=spec["slug"], name=spec["name"], description=spec["description"],
        currency=spec["currency"], branding=spec["branding"],
        status=LeagueStatus.active.value, is_public=True, sport="padel",
    )
    db.add(league)
    await db.flush()

    # players + memberships
    members: list[LeagueMembership] = []
    for i, pname in enumerate(spec["players"]):
        u = User(telegram_id=tg_base + i, first_name=pname)
        db.add(u)
        await db.flush()
        m = LeagueMembership(league_id=league.id, user_id=u.id, level="C", rating=5.0 + i * 0.1)
        db.add(m)
        await db.flush()
        members.append(m)

    # season + two divisions
    season = Season(
        league_id=league.id, name="Сезон 2026", status=SeasonStatus.active.value,
        points_rules={"points_per_win": 3},
    )
    db.add(season)
    await db.flush()

    pro = Division(season_id=season.id, name="Про", tier=1, promote_count=0, relegate_count=2)
    amateur = Division(season_id=season.id, name="Любители", tier=2, promote_count=2, relegate_count=0)
    db.add_all([pro, amateur])
    await db.flush()

    # enrol first 4 into Pro, rest into Amateur
    pro_members = members[:4]
    for seed_no, m in enumerate(pro_members, start=1):
        db.add(SeasonEntry(division_id=pro.id, membership_id=m.id, seed=seed_no))
    for m in members[4:]:
        db.add(SeasonEntry(division_id=amateur.id, membership_id=m.id))
    await db.flush()

    # a completed matchday (tournament) in the Pro division
    matchday = Tournament(
        title="Матчдэй 1", organizer_id=pro_members[0].user_id, format="americano",
        status="completed", date="2026-05-10", start_time="10:00", venue_name=spec["name"],
        courts_count=1, min_level="D-", max_level="C+", format_settings={"participation_price": 500},
        max_participants=8, entry_code=f"{spec['slug'][:4].upper()}MD01"[:8],
        league_id=league.id, season_id=season.id, division_id=pro.id,
    )
    db.add(matchday)
    await db.flush()

    uid = [m.user_id for m in pro_members]
    for n, (w, lost) in enumerate(FIXTURES, start=1):
        db.add(TournamentMatch(
            tournament_id=matchday.id, round=1, match_number=n,
            team1_player1_id=uid[w], team2_player1_id=uid[lost],
            status=MatchStatus.completed, winner_team=1,
        ))
    await db.flush()

    rows = await recompute_division_standings(db, pro.id)
    await db.commit()
    print(f"  seeded {spec['slug']}: {len(members)} players, standings top pts={rows[0].points}")


async def main() -> None:
    print(f"env={settings.environment}")
    eng = create_async_engine(settings.database_url)
    async with AsyncSession(eng, expire_on_commit=False) as db:
        await seed_league(db, LEAGUES[0], tg_base=700000)
        await seed_league(db, LEAGUES[1], tg_base=800000)
    await eng.dispose()
    print("done")


if __name__ == "__main__":
    asyncio.run(main())
