from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tournaments.formats.base import LeagueFormatMixin, _int, participation_price
from app.domains.tournaments.formats.round_robin import generate_round_robin_matches
from app.models.tournament import Tournament, TournamentParticipant


class DoublesMatchesFormat(LeagueFormatMixin):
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
