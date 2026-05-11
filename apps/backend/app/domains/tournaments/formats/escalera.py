"""Escalera — team ladder.

Per the rules doc:
  * Exactly 16 players → 8 fixed pairs across 4 courts. Partner is set
    once at registration and doesn't change.
  * R1: pairs sorted by average player rating; pairs 1-2 → Court 1,
    3-4 → Court 2, etc.
  * Each subsequent round: winners move up one court (Court 1 winners
    stay), losers move down (basement losers stay). Pairs stay
    together — only the court they play on changes.
  * Scoring: each player gets the team's final-round court value
    (Court 1 = 4, Court 2 = 3, Court 3 = 2, Court 4 = 1) plus +1
    for every match the team won.
  * Default 4 rounds.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tournaments.formats._scheduler import fmt_clock, parse_start_minutes
from app.domains.tournaments.formats.base import (
    RoundLadderFormatMixin,
    _int,
    participation_price,
)
from app.models.tournament import (
    MatchStatus,
    Tournament,
    TournamentMatch,
    TournamentParticipant,
)


def _clock_for_round(start_time: str, round_idx_zero_based: int, round_dur: int) -> str:
    base = parse_start_minutes(start_time)
    return fmt_clock(base + round_idx_zero_based * round_dur)


def _avg_pair_rating(p1: TournamentParticipant, p2_user) -> float:
    r1 = p1.user.rating if p1.user and p1.user.rating is not None else 0.0
    r2 = p2_user.rating if p2_user and p2_user.rating is not None else 0.0
    return (r1 + r2) / 2.0


def _teams_sorted_by_rating(
    teams: list[tuple[int, int]],
    participants: list[TournamentParticipant],
) -> list[tuple[int, int]]:
    """Sort fixed pairs by descending average rating, deterministic on ties."""
    user_map: dict[int, object] = {p.user_id: p.user for p in participants}
    decorated: list[tuple[float, int, int, int]] = []
    for p1_id, p2_id in teams:
        r1 = user_map.get(p1_id)
        r2 = user_map.get(p2_id)
        rating1 = r1.rating if r1 and r1.rating is not None else 0.0
        rating2 = r2.rating if r2 and r2.rating is not None else 0.0
        avg = (rating1 + rating2) / 2.0
        decorated.append((-avg, p1_id, p2_id, p1_id))
    decorated.sort()
    return [(t[1], t[2]) for t in decorated]


class EscaleraFormat(RoundLadderFormatMixin):
    needs_partners = True
    DEFAULT_ROUNDS = 4

    def normalize_settings(self, raw: dict) -> dict:
        return {
            "participation_price_aed": participation_price(raw),
            "rounds": _int(raw, "rounds", 4),
            "round_duration_minutes": _int(raw, "round_duration_minutes", 15),
            "target_games": _int(raw, "target_games", 6),
        }

    # ── Round 1 ──────────────────────────────────────────────────────────────

    async def generate_matches(
        self,
        db: AsyncSession,
        *,
        tournament: Tournament,
        teams: list[tuple[int, int]],
        participants: list[TournamentParticipant],
        court_numbers: list[int],  # noqa: ARG002 — court_number = ladder rank
    ) -> None:
        # Escalera invariant: exactly 16 players → 8 pairs → 4 courts.
        if len(teams) != 8:
            raise ValueError(
                f"Escalera requires exactly 8 pairs (16 players); got {len(teams)}"
            )
        if max(1, tournament.courts_count) < 4:
            raise ValueError(
                f"Escalera requires at least 4 courts; got {tournament.courts_count}"
            )

        s = self.normalize_settings(tournament.format_settings or {})
        sorted_teams = _teams_sorted_by_rating(teams, participants)
        clock = _clock_for_round(tournament.start_time, 0, s["round_duration_minutes"])

        # Pairs 1-2 → Court 1, 3-4 → Court 2, ...
        for court_idx in range(4):
            team_a = sorted_teams[court_idx * 2]
            team_b = sorted_teams[court_idx * 2 + 1]
            db.add(TournamentMatch(
                tournament_id=tournament.id,
                court_id=None,
                court_number=court_idx + 1,
                round=1,
                match_number=court_idx + 1,
                scheduled_time=clock,
                team1_player1_id=team_a[0],
                team1_player2_id=team_a[1],
                team2_player1_id=team_b[0],
                team2_player2_id=team_b[1],
                status=MatchStatus.scheduled,
            ))

    # ── Round 2..N ───────────────────────────────────────────────────────────

    async def build_next_round(self, db, *, tournament, completed_round) -> None:
        s = self.normalize_settings(tournament.format_settings or {})
        next_round = completed_round + 1
        num_courts = max(1, tournament.courts_count)

        prev = [m for m in tournament.matches if m.round == completed_round]
        new_courts: dict[int, list[tuple[int, int]]] = {i: [] for i in range(1, num_courts + 1)}
        for m in prev:
            old_court = m.court_number or 1
            team1 = (m.team1_player1_id, m.team1_player2_id)
            team2 = (m.team2_player1_id, m.team2_player2_id)
            if m.winner_team == 1:
                winner, loser = team1, team2
            else:
                winner, loser = team2, team1
            winner_dest = 1 if old_court == 1 else max(1, old_court - 1)
            loser_dest = num_courts if old_court == num_courts else min(num_courts, old_court + 1)
            new_courts[winner_dest].append(winner)
            new_courts[loser_dest].append(loser)

        clock = _clock_for_round(
            tournament.start_time, completed_round, s["round_duration_minutes"]
        )
        for court_no in sorted(new_courts):
            teams_here = new_courts[court_no]
            if len(teams_here) != 2:
                continue  # malformed — shouldn't happen for canonical 16-player Escalera
            team_a, team_b = teams_here
            db.add(TournamentMatch(
                tournament_id=tournament.id,
                court_id=None,
                court_number=court_no,
                round=next_round,
                match_number=court_no,
                scheduled_time=clock,
                team1_player1_id=team_a[0],
                team1_player2_id=team_a[1],
                team2_player1_id=team_b[0],
                team2_player2_id=team_b[1],
                status=MatchStatus.scheduled,
            ))
