from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tournaments.formats.base import LeagueFormatMixin, _int, participation_price
from app.domains.tournaments.formats.round_robin import generate_round_robin_matches
from app.models.tournament import Tournament, TournamentParticipant


class AmericanoFormat(LeagueFormatMixin):
    needs_partners = True

    def normalize_settings(self, raw: dict) -> dict:
        return {
            "participation_price_aed": participation_price(raw),
            "points_per_match": _int(raw, "points_per_match", 24),
            "rounds": _int(raw, "rounds", 6),
            "match_duration_minutes": _int(raw, "match_duration_minutes", 20),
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
        s = self.normalize_settings(tournament.format_settings or {})
        await generate_round_robin_matches(
            db,
            tournament_id=tournament.id,
            teams=teams,
            start_time=tournament.start_time,
            match_duration_minutes=s["match_duration_minutes"],
            match_limit=s["rounds"] * max(1, tournament.courts_count),
        )
