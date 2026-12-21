from __future__ import annotations

import random

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tournaments.formats._scheduler import fmt_clock, parse_start_minutes
from app.domains.tournaments.formats.base import LeagueFormatMixin, _int, participation_price
from app.models.tournament import (
    MatchStatus,
    Tournament,
    TournamentMatch,
    TournamentParticipant,
)


def round_robin_rounds(n_teams: int) -> list[list[tuple[int, int]]]:
    """Circle method: every team meets every other once, and no team plays
    twice in the same round. With an odd count one team rests per round."""
    slots: list[int | None] = list(range(n_teams))
    if len(slots) % 2:
        slots.append(None)
    rounds: list[list[tuple[int, int]]] = []
    for _ in range(max(0, len(slots) - 1)):
        pairs: list[tuple[int, int]] = []
        for i in range(len(slots) // 2):
            a, b = slots[i], slots[-1 - i]
            if a is not None and b is not None:
                pairs.append((a, b))
        rounds.append(pairs)
        slots = [slots[0], slots[-1], *slots[1:-1]]
    return rounds


async def generate_round_robin_matches(
    db: AsyncSession,
    *,
    tournament_id: int,
    teams: list[tuple[int, int]],
    start_time: str,
    match_duration_minutes: int,
    match_limit: int | None,
    court_numbers: list[int] | None = None,
) -> None:
    """Every team plays every other team once, laid out in rounds.

    Matches of a round are spread over the available courts; if there are
    more matches than courts the rest of the round follows in the next
    time slot. ``match_limit`` optionally caps the total number of matches.
    """
    teams = list(teams)
    random.shuffle(teams)
    courts = court_numbers or [1]

    total_min = parse_start_minutes(start_time)
    created = 0
    for round_idx, pairs in enumerate(round_robin_rounds(len(teams)), start=1):
        slots_used = 0
        for k, (i, j) in enumerate(pairs):
            if match_limit is not None and created >= max(0, match_limit):
                return
            slot = k // len(courts)
            slots_used = max(slots_used, slot + 1)
            db.add(TournamentMatch(
                tournament_id=tournament_id,
                court_id=None,
                court_number=courts[k % len(courts)],
                round=round_idx,
                match_number=k + 1,
                scheduled_time=fmt_clock(total_min + slot * match_duration_minutes),
                team1_player1_id=teams[i][0],
                team1_player2_id=teams[i][1],
                team2_player1_id=teams[j][0],
                team2_player2_id=teams[j][1],
                status=MatchStatus.scheduled,
            ))
            created += 1
        total_min += slots_used * match_duration_minutes


class RoundRobinFormat(LeagueFormatMixin):
    needs_partners = True

    def normalize_settings(self, raw: dict) -> dict:
        return {
            "participation_price": participation_price(raw),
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
        settings = self.normalize_settings(tournament.format_settings or {})
        await generate_round_robin_matches(
            db,
            tournament_id=tournament.id,
            teams=teams,
            start_time=tournament.start_time,
            match_duration_minutes=settings["match_duration_minutes"],
            match_limit=None,
            court_numbers=court_numbers,
        )
