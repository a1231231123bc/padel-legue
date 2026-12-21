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


def _round_players(matches: list[TournamentMatch]) -> dict[int, set[int]]:
    """round → ids of everybody who had a match in it (played or not yet)."""
    out: dict[int, set[int]] = {}
    for m in matches:
        bucket = out.setdefault(m.round, set())
        for pid in (m.team1_player1_id, m.team1_player2_id, m.team2_player1_id, m.team2_player2_id):
            if pid is not None:
                bucket.add(pid)
    return out


def bye_counts(matches: list[TournamentMatch], player_ids: list[int]) -> dict[int, int]:
    """How many rounds each player has sat out so far."""
    counts = dict.fromkeys(player_ids, 0)
    for players in _round_players(matches).values():
        for pid in player_ids:
            if pid not in players:
                counts[pid] += 1
    return counts


def player_points_with_bye_credit(
    matches: list[TournamentMatch], player_ids: list[int]
) -> dict[int, int]:
    """Games won per player, plus the round's average for a round sat out.

    Mirrors the leaderboard rule for Americano / Mexicano so that re-seeding
    between rounds uses the same numbers the players see in the table — a
    player who had to sit out must not sink to the bottom because of it.
    """
    pts = dict.fromkeys(player_ids, 0)
    for pid, value in player_points_from_matches(matches).items():
        pts[pid] = pts.get(pid, 0) + value

    by_round: dict[int, list[TournamentMatch]] = {}
    for m in matches:
        by_round.setdefault(m.round, []).append(m)
    for round_matches in by_round.values():
        played: set[int] = set()
        total = 0
        counted = 0
        for m in round_matches:
            ids = [
                pid for pid in (
                    m.team1_player1_id, m.team1_player2_id,
                    m.team2_player1_id, m.team2_player2_id,
                ) if pid is not None
            ]
            played.update(ids)
            if m.status != MatchStatus.completed or m.is_walkover:
                continue
            t1 = _parse_total_games(m.score_team1)
            t2 = _parse_total_games(m.score_team2)
            total += 2 * t1 + 2 * t2
            counted += 4
        if not counted:
            continue
        avg = round(total / counted)
        for pid in player_ids:
            if pid not in played:
                pts[pid] += avg
    return pts


def pick_byes(
    ranked_player_ids: list[int],
    *,
    seats: int,
    byes_so_far: dict[int, int],
) -> tuple[list[int], list[int]]:
    """Split a ranked list into (playing, sitting out) for the next round.

    Whoever has sat out the least sits out now; between equals the lower
    ranked player does. The playing list keeps the ranking order.
    """
    surplus = len(ranked_player_ids) - seats
    if surplus <= 0:
        return list(ranked_player_ids), []
    rank = {pid: i for i, pid in enumerate(ranked_player_ids)}
    order = sorted(ranked_player_ids, key=lambda pid: (byes_so_far.get(pid, 0), -rank[pid]))
    sitting = set(order[:surplus])
    return (
        [pid for pid in ranked_player_ids if pid not in sitting],
        [pid for pid in ranked_player_ids if pid in sitting],
    )
