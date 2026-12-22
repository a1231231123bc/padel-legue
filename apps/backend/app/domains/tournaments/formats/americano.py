"""Americano — solo registration, partners rotate every round.

Per the rules doc: each player partners with as many different players
as possible; final ranking is the raw sum of games their team scored
across all matches. Players who get a bye (N not a multiple of 4) are
credited the round's average score by the leaderboard.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tournaments.formats._mixed import (
    genders_of,
    is_mixed,
    mixed_americano_rotation,
    split_by_gender,
)
from app.domains.tournaments.formats._rotations import americano_rotation
from app.domains.tournaments.formats._scheduler import fmt_clock, parse_start_minutes
from app.domains.tournaments.formats.base import LeagueFormatMixin, _int, participation_price
from app.models.tournament import (
    MatchStatus,
    Tournament,
    TournamentMatch,
    TournamentParticipant,
)


class AmericanoFormat(LeagueFormatMixin):
    # Americano pairs players on the fly every round; partner_id on
    # TournamentParticipant is unused for this format.
    needs_partners = False

    def normalize_settings(self, raw: dict) -> dict:
        return {
            "participation_price_aed": participation_price(raw),
            "rounds": _int(raw, "rounds", 6),
            "match_duration_minutes": _int(raw, "match_duration_minutes", 20),
            # Score we play to — also used by walkover to award 0:target.
            "target_games": _int(raw, "target_games", 21),
        }

    async def generate_matches(
        self,
        db: AsyncSession,
        *,
        tournament: Tournament,
        teams: list[tuple[int, int]],  # unused — needs_partners=False
        participants: list[TournamentParticipant],
        court_numbers: list[int],
    ) -> None:
        s = self.normalize_settings(tournament.format_settings or {})
        player_ids = [p.user_id for p in participants]

        if is_mixed(tournament):
            women, men = split_by_gender(player_ids, genders_of(participants))
            schedule = mixed_americano_rotation(
                women, men, rounds=s["rounds"], courts=max(1, tournament.courts_count),
            )
        else:
            schedule = americano_rotation(
                player_ids,
                rounds=s["rounds"],
                courts=max(1, tournament.courts_count),
            )

        total_min = parse_start_minutes(tournament.start_time)
        match_dur = s["match_duration_minutes"]

        for round_idx, round_matches in enumerate(schedule, start=1):
            for match_idx, (t1p1, t1p2, t2p1, t2p2) in enumerate(round_matches, start=1):
                court_no = (
                    court_numbers[match_idx - 1]
                    if court_numbers and match_idx - 1 < len(court_numbers)
                    else None
                )
                db.add(TournamentMatch(
                    tournament_id=tournament.id,
                    court_id=None,
                    court_number=court_no,
                    round=round_idx,
                    match_number=match_idx,
                    scheduled_time=fmt_clock(total_min),
                    team1_player1_id=t1p1,
                    team1_player2_id=t1p2,
                    team2_player1_id=t2p1,
                    team2_player2_id=t2p2,
                    status=MatchStatus.scheduled,
                ))
            # Advance the clock once per round, not per match
            total_min += match_dur
