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

from app.domains.tournaments.formats._mixed import (
    genders_of,
    is_mixed,
    mixed_ladder_order,
    mixed_quad,
)
from app.domains.tournaments.formats._scheduler import fmt_clock, parse_start_minutes
from app.domains.tournaments.formats._scoring import player_points_from_matches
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
    genders: dict[int, str | None] | None = None,
) -> list[TournamentMatch]:
    """Group players into 4s and emit `(1st+4th) vs (2nd+3rd)` matches.

    Excess players (when ``len(ordered_player_ids) % 4 != 0``) bye and
    are simply omitted. Caller caps via ``courts_count`` — we emit
    ``min(courts_count, N // 4)`` matches.
    """
    matches: list[TournamentMatch] = []
    if genders is not None:
        # Mixed pairs: each group of 4 = 2 women + 2 men, teams woman + man.
        ordered_player_ids = mixed_ladder_order(ordered_player_ids, genders)
    full_groups = len(ordered_player_ids) // 4
    cap = min(full_groups, max(1, courts_count))
    for idx in range(cap):
        group = ordered_player_ids[idx * 4 : idx * 4 + 4]
        quad = mixed_quad(group, genders) if genders is not None else None
        if genders is not None and quad is None:
            break  # not enough women/men left for another mixed court
        if quad is not None:
            group = [quad[0], quad[2], quad[3], quad[1]]  # → (0+3) vs (1+2) below
        matches.append(TournamentMatch(
            tournament_id=tournament_id,
            court_id=None,
            court_number=idx + 1,  # court 1 = top group, descending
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
            "participation_price_aed": participation_price(raw),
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
        court_numbers: list[int],  # noqa: ARG002 — Mexicano labels by group rank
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
            genders=genders_of(tournament.participants) if is_mixed(tournament) else None,
        ):
            db.add(m)

    # ── Round 2..N (called by RoundLadderFormatMixin.on_match_completed) ────

    async def build_next_round(self, db, *, tournament, completed_round) -> None:
        s = self.normalize_settings(tournament.format_settings or {})
        next_round = completed_round + 1

        points = player_points_from_matches(list(tournament.matches))
        confirmed = [
            p for p in tournament.participants
            if p.status == "confirmed" and p.user is not None
        ]
        confirmed.sort(
            key=lambda p: (
                -points.get(p.user_id, 0),
                -(p.user.rating if p.user.rating is not None else 0.0),
                p.user_id,
            )
        )
        ordered = [p.user_id for p in confirmed]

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
            courts_count=max(1, tournament.courts_count),
            genders=genders_of(tournament.participants) if is_mixed(tournament) else None,
        ):
            db.add(m)
