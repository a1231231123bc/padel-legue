"""King of Court — court-ladder format.

Per the rules doc:
  * Courts are ordered top → bottom (Court 1 = "throne", last = "basement").
  * R1: initial distribution by rating (or random) — top 4 → Court 1,
    next 4 → Court 2, etc.
  * After every round:
      - Winners on Court 1 stay; losers move down.
      - Losers on the bottom court stay; winners move up.
      - Anywhere in the middle: winners move up one court, losers
        move down one.
  * Pairs are re-formed inside each court at the start of every
    round (default: winner partners with loser, so each side is a
    mixed pair).
  * Scoring: each court has a value — Court 1 = N (number of courts),
    Court 2 = N−1, ..., last = 1. Match winners get the full court
    value, losers get half. Final rank = sum across rounds.
  * Walkover: no-show team takes a 0:target loss (same encoding as
    Americano/Mexicano).
"""

from __future__ import annotations

import random
from collections.abc import Iterable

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


def _pair_court(
    players_with_status: list[tuple[int, bool | None]],
) -> tuple[int, int, int, int]:
    """Pair 4 players into ``(t1p1, t1p2, t2p1, t2p2)``.

    ``status`` is ``True`` for the previous-round winner, ``False`` for
    loser, ``None`` for R1 (no prior round). When the court has exactly
    2 winners + 2 losers, pairs are W+L vs W+L. Otherwise (Court 1
    after R1 has all winners; bottom court has all losers) fall back
    to the Mexicano-style (1st+4th) vs (2nd+3rd) by the input order
    (which is already sorted by skill upstream).
    """
    winners = [p for p, s in players_with_status if s is True]
    losers = [p for p, s in players_with_status if s is False]
    if len(winners) == 2 and len(losers) == 2:
        # Mixed pair — winner vs loser on each side
        return (winners[0], losers[0], winners[1], losers[1])
    # Uniform court (all winners or all losers, or R1): fall back to
    # 1st+4th vs 2nd+3rd over the provided order.
    ordered = [p for p, _ in players_with_status]
    return (ordered[0], ordered[3], ordered[1], ordered[2])


def _seed_initial(
    participants: list[TournamentParticipant], mode: str
) -> list[int]:
    """Sort participants for R1 distribution. ``mode``: 'rating' or 'random'."""
    confirmed = [
        p for p in participants
        if p.status == "confirmed" and p.user is not None
    ]
    if mode == "random":
        random.shuffle(confirmed)
    elif any(p.seed is not None for p in confirmed):
        confirmed.sort(key=lambda p: (p.seed if p.seed is not None else 9999, p.user_id))
    else:
        confirmed.sort(
            key=lambda p: (
                -(p.user.rating if p.user.rating is not None else 0.0),
                p.user_id,
            )
        )
    return [p.user_id for p in confirmed]


def _winners_losers(m: TournamentMatch) -> tuple[list[int], list[int]]:
    """Return (winner_player_ids, loser_player_ids) for a completed match."""
    team1 = [pid for pid in (m.team1_player1_id, m.team1_player2_id) if pid is not None]
    team2 = [pid for pid in (m.team2_player1_id, m.team2_player2_id) if pid is not None]
    if m.winner_team == 1:
        return team1, team2
    if m.winner_team == 2:
        return team2, team1
    # No winner recorded — shouldn't happen post-completion but be safe.
    return [], team1 + team2


def _redistribute(
    *,
    previous_round_matches: Iterable[TournamentMatch],
    num_courts: int,
) -> dict[int, list[tuple[int, bool]]]:
    """Compute new court assignments after a round per the ladder rules.

    Returns ``{court_no: [(player_id, was_winner_in_prev), ...]}``.
    """
    new_courts: dict[int, list[tuple[int, bool]]] = {i: [] for i in range(1, num_courts + 1)}
    for m in previous_round_matches:
        old_court = m.court_number or 1
        winners, losers = _winners_losers(m)
        # Winners move up unless they're on Court 1 (stay).
        winner_dest = 1 if old_court == 1 else max(1, old_court - 1)
        for p in winners:
            new_courts[winner_dest].append((p, True))
        # Losers move down unless they're on the bottom (stay).
        loser_dest = num_courts if old_court == num_courts else min(num_courts, old_court + 1)
        for p in losers:
            new_courts[loser_dest].append((p, False))
    return new_courts


class KingOfCourtFormat(RoundLadderFormatMixin):
    needs_partners = False
    DEFAULT_ROUNDS = 8

    def normalize_settings(self, raw: dict) -> dict:
        return {
            "participation_price": participation_price(raw),
            "rounds": _int(raw, "rounds", 8),
            "round_duration_minutes": _int(raw, "round_duration_minutes", 10),
            "target_games": _int(raw, "target_games", 11),
            # Initial distribution mode: 'rating' (default) or 'random'.
            "seeding": str((raw or {}).get("seeding", "rating")),
        }

    # ── Round 1 ──────────────────────────────────────────────────────────────

    async def generate_matches(
        self,
        db: AsyncSession,
        *,
        tournament: Tournament,
        teams: list[tuple[int, int]],  # noqa: ARG002 — needs_partners=False
        participants: list[TournamentParticipant],
        court_numbers: list[int],  # noqa: ARG002 — court_number = ladder rank
    ) -> None:
        s = self.normalize_settings(tournament.format_settings or {})
        ordered = _seed_initial(participants, s["seeding"])
        clock = _clock_for_round(tournament.start_time, 0, s["round_duration_minutes"])

        full_groups = len(ordered) // 4
        cap = min(full_groups, max(1, tournament.courts_count))
        for idx in range(cap):
            group = ordered[idx * 4 : idx * 4 + 4]
            # R1 has no prior winner/loser — use None status so the
            # pairing helper falls back to 1+4 vs 2+3.
            t1p1, t1p2, t2p1, t2p2 = _pair_court([(p, None) for p in group])
            db.add(TournamentMatch(
                tournament_id=tournament.id,
                court_id=None,
                court_number=idx + 1,  # Court 1 = top
                round=1,
                match_number=idx + 1,
                scheduled_time=clock,
                team1_player1_id=t1p1,
                team1_player2_id=t1p2,
                team2_player1_id=t2p1,
                team2_player2_id=t2p2,
                status=MatchStatus.scheduled,
            ))

    # ── Round 2..N ───────────────────────────────────────────────────────────

    async def build_next_round(self, db, *, tournament, completed_round) -> None:
        s = self.normalize_settings(tournament.format_settings or {})
        next_round = completed_round + 1

        prev_matches = sorted(
            (m for m in tournament.matches if m.round == completed_round),
            key=lambda m: m.court_number or 1,
        )
        # The ladder has as many courts as are actually in play — with 6
        # players on 2 booked courts only one court can be filled.
        num_courts = max(1, len(prev_matches))
        new_courts = _redistribute(previous_round_matches=prev_matches, num_courts=num_courts)
        self._rotate_bench(tournament, prev_matches, new_courts, num_courts)

        clock = _clock_for_round(
            tournament.start_time, completed_round, s["round_duration_minutes"]
        )
        for court_no in sorted(new_courts):
            players = new_courts[court_no]
            if len(players) != 4:
                continue
            t1p1, t1p2, t2p1, t2p2 = _pair_court(players)
            db.add(TournamentMatch(
                tournament_id=tournament.id,
                court_id=None,
                court_number=court_no,
                round=next_round,
                match_number=court_no,
                scheduled_time=clock,
                team1_player1_id=t1p1,
                team1_player2_id=t1p2,
                team2_player1_id=t2p1,
                team2_player2_id=t2p2,
                status=MatchStatus.scheduled,
            ))

    @staticmethod
    def _rotate_bench(tournament, prev_matches, new_courts, num_courts) -> None:
        """Players without a court (N not a multiple of 4) come in on the
        bottom court in place of the pair that just lost there; whoever has
        waited longest goes first. Mutates ``new_courts``."""
        in_prev = {
            pid
            for m in prev_matches
            for pid in (
                m.team1_player1_id, m.team1_player2_id,
                m.team2_player1_id, m.team2_player2_id,
            )
            if pid is not None
        }
        bench = [
            p.user_id for p in tournament.participants
            if p.status == "confirmed" and p.user_id not in in_prev
        ]
        if not bench or not prev_matches:
            return
        last_played: dict[int, int] = {}
        games: dict[int, int] = {}
        for m in tournament.matches:
            for pid in (
                m.team1_player1_id, m.team1_player2_id,
                m.team2_player1_id, m.team2_player2_id,
            ):
                if pid is not None:
                    last_played[pid] = max(last_played.get(pid, 0), m.round)
                    games[pid] = games.get(pid, 0) + 1
        bench.sort(key=lambda pid: (last_played.get(pid, 0), pid))

        bottom_match = prev_matches[-1]
        _, bottom_losers = _winners_losers(bottom_match)
        # If only one player is waiting, the loser who has played more rests.
        bottom_losers.sort(key=lambda pid: (-games.get(pid, 0), pid))
        swaps = min(len(bench), len(bottom_losers))
        leaving = set(bottom_losers[:swaps])
        entering = bench[:swaps]
        bottom = [entry for entry in new_courts[num_courts] if entry[0] not in leaving]
        bottom.extend((pid, False) for pid in entering)
        new_courts[num_courts] = bottom
