from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tournaments.formats._scheduler import fmt_clock, parse_start_minutes
from app.domains.tournaments.formats.base import _int, participation_price
from app.models.tournament import (
    MatchStatus,
    Tournament,
    TournamentMatch,
    TournamentParticipant,
)
from app.schemas.tournament import LEVEL_RANK


class SocialGamesFormat:
    needs_partners = False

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
        """First round only, level-balanced. Court 1 = strongest 4, last court = weakest 4.

        Within a court: pairs (0,3) vs (1,2) — strongest+weakest vs middle.
        Subsequent rounds are arranged dynamically as players score matches.
        """
        n_courts = max(1, tournament.courts_count)
        numbers = (
            court_numbers
            if court_numbers and len(court_numbers) == n_courts
            else list(range(1, n_courts + 1))
        )

        sorted_parts = sorted(
            participants,
            key=lambda p: LEVEL_RANK.get(p.user.level if p.user else "C", 4),
            reverse=True,
        )
        player_ids = [p.user_id for p in sorted_parts if p.user_id]
        if len(player_ids) < 4:
            return

        total_min = parse_start_minutes(tournament.start_time)
        idx = 0
        for i in range(n_courts):
            group = player_ids[idx : idx + 4]
            idx += 4
            if len(group) < 4:
                break
            t1 = (group[0], group[3])
            t2 = (group[1], group[2])
            db.add(TournamentMatch(
                tournament_id=tournament.id,
                court_id=None,
                court_number=numbers[i],
                round=1,
                match_number=i + 1,
                scheduled_time=fmt_clock(total_min),
                team1_player1_id=t1[0],
                team1_player2_id=t1[1],
                team2_player1_id=t2[0],
                team2_player2_id=t2[1],
                status=MatchStatus.scheduled,
            ))
