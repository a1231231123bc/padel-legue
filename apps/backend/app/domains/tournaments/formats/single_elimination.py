from __future__ import annotations

import math
import random

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tournaments.formats._scheduler import fmt_clock, parse_start_minutes
from app.domains.tournaments.formats.base import _int, participation_price
from app.models.tournament import (
    MatchStatus,
    Tournament,
    TournamentMatch,
    TournamentParticipant,
)

_MATCH_DURATION = 90


class SingleEliminationFormat:
    needs_partners = True

    def normalize_settings(self, raw: dict) -> dict:
        return {
            "participation_price_aed": participation_price(raw),
            "match_duration_minutes": _int(raw, "match_duration_minutes", _MATCH_DURATION),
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
        n_teams = len(teams)
        bracket_size = 2 ** math.ceil(math.log2(max(n_teams, 2)))
        padded = teams + [(0, 0)] * (bracket_size - n_teams)
        random.shuffle(padded)

        total_min = parse_start_minutes(tournament.start_time)

        match_num = 0
        for i in range(0, bracket_size, 2):
            t1, t2 = padded[i], padded[i + 1]
            db.add(TournamentMatch(
                tournament_id=tournament.id,
                court_id=None,
                round=1,
                match_number=match_num + 1,
                scheduled_time=fmt_clock(total_min),
                team1_player1_id=t1[0] or None,
                team1_player2_id=t1[1] or None,
                team2_player1_id=t2[0] or None,
                team2_player2_id=t2[1] or None,
                status=MatchStatus.scheduled,
            ))
            total_min += _MATCH_DURATION
            match_num += 1
