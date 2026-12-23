from __future__ import annotations

import itertools
import random

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tournaments.formats._rotations import fixed_pair_rounds
from app.domains.tournaments.formats._scheduler import fmt_clock, parse_start_minutes
from app.domains.tournaments.formats.base import LeagueFormatMixin, _int, participation_price
from app.models.tournament import (
    MatchStatus,
    Tournament,
    TournamentMatch,
    TournamentParticipant,
)


async def generate_round_robin_matches(
    db: AsyncSession,
    *,
    tournament_id: int,
    teams: list[tuple[int, int]],
    start_time: str,
    match_duration_minutes: int,
    match_limit: int | None,
) -> None:
    """Every team plays every other team once. Optional cap by `match_limit`."""
    pairs = list(itertools.combinations(range(len(teams)), 2))
    random.shuffle(pairs)
    if match_limit is not None:
        pairs = pairs[: max(0, match_limit)]

    total_min = parse_start_minutes(start_time)
    for match_num, (i, j) in enumerate(pairs):
        db.add(TournamentMatch(
            tournament_id=tournament_id,
            court_id=None,
            round=1,
            match_number=match_num + 1,
            scheduled_time=fmt_clock(total_min),
            team1_player1_id=teams[i][0],
            team1_player2_id=teams[i][1],
            team2_player1_id=teams[j][0],
            team2_player2_id=teams[j][1],
            status=MatchStatus.scheduled,
        ))
        total_min += match_duration_minutes


class RoundRobinFormat(LeagueFormatMixin):
    needs_partners = True

    def normalize_settings(self, raw: dict) -> dict:
        return {
            "participation_price_aed": participation_price(raw),
            "match_duration_minutes": _int(raw, "match_duration_minutes", 90),
            "sets_to_win": _int(raw, "sets_to_win", 2),
        }

    async def generate_matches(
        self,
        db: AsyncSession,
        *,
        tournament: Tournament,
        teams: list[tuple[int, int]],
        participants: list[TournamentParticipant],
        court_numbers: list[int],
    ) -> None:
        """Every pair meets every other pair once, in rounds played on all courts."""
        settings = self.normalize_settings(tournament.format_settings or {})
        random.shuffle(teams)
        start = parse_start_minutes(tournament.start_time)
        for round_idx, pairings in enumerate(fixed_pair_rounds(len(teams), len(court_numbers))):
            for number, (a, b) in enumerate(pairings, start=1):
                db.add(TournamentMatch(
                    tournament_id=tournament.id,
                    court_id=None,
                    court_number=court_numbers[number - 1],
                    round=round_idx + 1,
                    match_number=number,
                    scheduled_time=fmt_clock(start + round_idx * settings["match_duration_minutes"]),
                    team1_player1_id=teams[a][0],
                    team1_player2_id=teams[a][1],
                    team2_player1_id=teams[b][0],
                    team2_player2_id=teams[b][1],
                    status=MatchStatus.scheduled,
                ))
