"""Format-independent scoring helpers used during match generation.

Format strategies sometimes need the running point totals before the
tournament finishes (e.g. Mexicano re-seeds players between rounds).
The full leaderboard with tie-break logic lives on the repository, but
that's not reachable from inside a strategy. This module provides a
narrow, dependency-free subset.
"""

from __future__ import annotations

from app.models.tournament import MatchStatus, TournamentMatch


def _parse_total_games(score: str | None) -> int:
    """Sum games won on one side of a match score (e.g. '6-3, 7-5' → 13)."""
    if not score:
        return 0
    total = 0
    for part in (p.strip() for p in score.split(',')):
        try:
            left, _ = part.split('-', 1)
            total += int(left)
        except (ValueError, TypeError):
            continue
    return total


def player_points_from_matches(matches: list[TournamentMatch]) -> dict[int, int]:
    """Per-player sum of games-won across completed matches.

    Walkovers are included via their synthetic score (e.g. 0:21 written
    by ``walkover()`` for solo-per-game formats) — anyone whose team
    has a numeric score gets credit.
    """
    pts: dict[int, int] = {}
    for m in matches:
        if m.status != MatchStatus.completed:
            continue
        t1 = _parse_total_games(m.score_team1)
        t2 = _parse_total_games(m.score_team2)
        for pid in (m.team1_player1_id, m.team1_player2_id):
            if pid is not None:
                pts[pid] = pts.get(pid, 0) + t1
        for pid in (m.team2_player1_id, m.team2_player2_id):
            if pid is not None:
                pts[pid] = pts.get(pid, 0) + t2
    return pts
