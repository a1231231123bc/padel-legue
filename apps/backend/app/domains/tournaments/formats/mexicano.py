"""Mexicano — Americano with between-round re-seeding.

Per the rules doc:
  * Solo registration; same per-game scoring as Americano.
  * Round 1 seeded by participant seed / player rating.
  * After every round, players are re-sorted by accumulated points
    (rating breaks ties). Each successive group of 4 plays one court;
    inside the group teams are (1st + 4th) vs (2nd + 3rd).
  * Court 1 hosts the current top 4 — leaders meet leaders by the
    final round.
  * Walkover punishes the no-show with 0:target_games (same as
    Americano).
  * N not a multiple of 4 → the lowest-ranked surplus sits out the
    round and gets the round-average credit on the leaderboard.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tournaments.formats._scheduler import fmt_clock, parse_start_minutes
from app.domains.tournaments.formats._scoring import (
    bye_counts,
    pick_byes,
    player_points_with_bye_credit,
)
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


def _round_clock(
    start_time: str,
    round_idx_zero_based: int,
    *,
    round_dur: int,
    rest: int,
) -> str:
    base = parse_start_minutes(start_time)
    return fmt_clock(base + round_idx_zero_based * (round_dur + rest))


def _build_court_matches(
    *,
    tournament_id: int,
    ordered_player_ids: list[int],
    round_no: int,
    scheduled_time: str,
    courts_count: int,
    court_numbers: list[int] | None = None,
) -> list[TournamentMatch]:
    """Group players into 4s and emit `(1st+4th) vs (2nd+3rd)` matches.

    Excess players (when ``len(ordered_player_ids) % 4 != 0``) bye and
    are simply omitted. Caller caps via ``courts_count`` — we emit
    ``min(courts_count, N // 4)`` matches.
    """
    matches: list[TournamentMatch] = []
    full_groups = len(ordered_player_ids) // 4
    cap = min(full_groups, max(1, courts_count))
    for idx in range(cap):
        group = ordered_player_ids[idx * 4 : idx * 4 + 4]
        matches.append(TournamentMatch(
            tournament_id=tournament_id,
            court_id=None,
            # first court in the list = top group, descending
            court_number=(
                court_numbers[idx] if court_numbers and idx < len(court_numbers) else idx + 1
            ),
            round=round_no,
            match_number=idx + 1,
            scheduled_time=scheduled_time,
            team1_player1_id=group[0],  # 1st (leader)
            team1_player2_id=group[3],  # 4th (underdog)
            team2_player1_id=group[1],  # 2nd
            team2_player2_id=group[2],  # 3rd
            status=MatchStatus.scheduled,
        ))
    return matches


def _seed_initial(participants: list[TournamentParticipant]) -> list[int]:
    """Sort participants for round 1: by seed if set, else by user rating desc."""
    confirmed = [
        p for p in participants
        if p.status == "confirmed" and p.user is not None
    ]
    if any(p.seed is not None for p in confirmed):
        confirmed.sort(key=lambda p: (p.seed if p.seed is not None else 9999, p.user_id))
    else:
        confirmed.sort(
            key=lambda p: (
                -(p.user.rating if p.user.rating is not None else 0.0),
                p.user_id,
            )
        )
    return [p.user_id for p in confirmed]


class MexicanoFormat(RoundLadderFormatMixin):
    needs_partners = False
    DEFAULT_ROUNDS = 6

    def normalize_settings(self, raw: dict) -> dict:
        return {
            "participation_price": participation_price(raw),
            "rounds": _int(raw, "rounds", 6),
            "round_duration_minutes": _int(raw, "round_duration_minutes", 15),
            "rest_between_rounds_minutes": _int(raw, "rest_between_rounds_minutes", 3),
            "target_games": _int(raw, "target_games", 21),
        }

    # ── Round 1 ──────────────────────────────────────────────────────────────

    async def generate_matches(
        self,
        db: AsyncSession,
        *,
        tournament: Tournament,
        teams: list[tuple[int, int]],  # noqa: ARG002 — needs_partners=False
        participants: list[TournamentParticipant],
        court_numbers: list[int],
    ) -> None:
        s = self.normalize_settings(tournament.format_settings or {})
        ordered = _seed_initial(participants)
        clock = _round_clock(
            tournament.start_time, 0,
            round_dur=s["round_duration_minutes"],
            rest=s["rest_between_rounds_minutes"],
        )
        for m in _build_court_matches(
            tournament_id=tournament.id,
            ordered_player_ids=ordered,
            round_no=1,
            scheduled_time=clock,
            courts_count=max(1, tournament.courts_count),
            court_numbers=court_numbers,
        ):
            db.add(m)

    # ── Round 2..N (called by RoundLadderFormatMixin.on_match_completed) ────

    async def build_next_round(self, db, *, tournament, completed_round) -> None:
        s = self.normalize_settings(tournament.format_settings or {})
        next_round = completed_round + 1

        confirmed = [
            p for p in tournament.participants
            if p.status == "confirmed" and p.user is not None
        ]
        all_ids = [p.user_id for p in confirmed]
        matches = list(tournament.matches)
        points = player_points_with_bye_credit(matches, all_ids)
        confirmed.sort(
            key=lambda p: (
                -points.get(p.user_id, 0),
                -(p.user.rating if p.user.rating is not None else 0.0),
                p.user_id,
            )
        )
        courts_count = max(1, tournament.courts_count)
        seats = min(len(confirmed) // 4, courts_count) * 4
        # Sitting out rotates: nobody misses a second round before everyone
        # else has missed one.
        ordered, _sitting = pick_byes(
            [p.user_id for p in confirmed],
            seats=seats,
            byes_so_far=bye_counts(matches, all_ids),
        )
        nums = tournament.court_numbers
        court_numbers = nums if nums and len(nums) == courts_count else None

        clock = _round_clock(
            tournament.start_time, completed_round,
            round_dur=s["round_duration_minutes"],
            rest=s["rest_between_rounds_minutes"],
        )
        for m in _build_court_matches(
            tournament_id=tournament.id,
            ordered_player_ids=ordered,
            round_no=next_round,
            scheduled_time=clock,
            courts_count=courts_count,
            court_numbers=court_numbers,
        ):
            db.add(m)
