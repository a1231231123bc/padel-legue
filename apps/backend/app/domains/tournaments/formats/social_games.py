from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tournaments.formats._scheduler import fmt_clock, parse_start_minutes
from app.domains.tournaments.formats._scoring import bye_counts, pick_byes
from app.domains.tournaments.formats.base import _int, participation_price
from app.domains.tournaments.score import parse_pairs
from app.models.tournament import (
    MatchStatus,
    Tournament,
    TournamentMatch,
    TournamentParticipant,
)
from app.schemas.tournament import LEVEL_RANK


class SocialGamesFormat:
    """No fixed partners. Players are ranked by level on R1 and re-bucketed
    by accumulated points for R2+. The "king of the court 1" wins the
    tournament when ``rounds`` are done.
    """

    needs_partners = False

    def normalize_settings(self, raw: dict) -> dict:
        return {
            "participation_price": participation_price(raw),
            "match_duration_minutes": _int(raw, "match_duration_minutes", 90),
            "sets_to_win": _int(raw, "sets_to_win", 2),
            "rounds": _int(raw, "rounds", 4),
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
        """First round: level-buckets. Court 1 = strongest 4."""
        n_courts = max(1, tournament.courts_count)
        numbers = self._court_numbers(court_numbers, n_courts)

        sorted_parts = sorted(
            participants,
            key=lambda p: (
                -LEVEL_RANK.get(p.user.level if p.user else "C", 4),
                -(p.user.rating if p.user and p.user.rating is not None else 0.0),
                p.user_id,
            ),
        )
        player_ids = [p.user_id for p in sorted_parts if p.user_id]
        if len(player_ids) < 4:
            return

        total_min = parse_start_minutes(tournament.start_time)
        for i in range(n_courts):
            group = player_ids[i * 4 : i * 4 + 4]
            if len(group) < 4:
                break
            self._add_match_for_court(
                db,
                tournament_id=tournament.id,
                court_number=numbers[i],
                round_no=1,
                match_number=i + 1,
                scheduled_time=fmt_clock(total_min),
                group=group,
            )

    async def on_match_completed(
        self,
        db: AsyncSession,
        *,
        tournament: Tournament,
        completed_match: TournamentMatch,
    ) -> list[int] | None:
        """When all matches in current round complete, build R+1 by
        re-bucketing players by accumulated points (winners go up courts,
        losers go down — classic king-of-the-court rotation).

        Stops after ``rounds`` rounds. Champion = top player on court 1
        of the final round.
        """
        s = self.normalize_settings(tournament.format_settings or {})
        max_rounds = s["rounds"]
        match_duration = s["match_duration_minutes"]
        current_round = completed_match.round

        # All matches of current round complete?
        round_rows = (await db.execute(
            select(TournamentMatch)
            .where(
                TournamentMatch.tournament_id == tournament.id,
                TournamentMatch.round == current_round,
            )
            .order_by(TournamentMatch.match_number)
        )).scalars().all()
        if any(m.status != MatchStatus.completed for m in round_rows):
            return None

        # End of tournament: pick champion = team1 of court 1 (winners' court)
        if current_round >= max_rounds:
            top_match = next(iter(round_rows), None)
            if top_match is None:
                return None
            winning_team = (
                (top_match.team1_player1_id, top_match.team1_player2_id)
                if top_match.winner_team == 1
                else (top_match.team2_player1_id, top_match.team2_player2_id)
            )
            return [pid for pid in winning_team if pid]

        # Avoid duplicate generation
        next_round = current_round + 1
        already = (await db.execute(
            select(TournamentMatch.id).where(
                TournamentMatch.tournament_id == tournament.id,
                TournamentMatch.round == next_round,
            ).limit(1)
        )).first()
        if already is not None:
            return None

        # Rank everybody: wins, then game difference, then declared level.
        all_matches = (await db.execute(
            select(TournamentMatch).where(TournamentMatch.tournament_id == tournament.id)
        )).scalars().all()

        confirmed = [
            p for p in tournament.participants
            if p.status == "confirmed" and p.user_id
        ]
        level_of = {
            p.user_id: LEVEL_RANK.get(p.user.level if p.user else "C", 4) for p in confirmed
        }
        ids = [p.user_id for p in confirmed]
        wins = dict.fromkeys(ids, 0)
        diff = dict.fromkeys(ids, 0)
        for m in all_matches:
            if m.status != MatchStatus.completed:
                continue
            t1 = [pid for pid in (m.team1_player1_id, m.team1_player2_id) if pid]
            t2 = [pid for pid in (m.team2_player1_id, m.team2_player2_id) if pid]
            g1 = sum(a for a, _ in parse_pairs(m.score_team1))
            g2 = sum(b for _, b in parse_pairs(m.score_team1))
            for pid in t1:
                if pid in wins:
                    wins[pid] += 1 if m.winner_team == 1 else 0
                    diff[pid] += g1 - g2
            for pid in t2:
                if pid in wins:
                    wins[pid] += 1 if m.winner_team == 2 else 0
                    diff[pid] += g2 - g1

        ranked = sorted(ids, key=lambda pid: (-wins[pid], -diff[pid], -level_of[pid], pid))
        n_courts = max(1, tournament.courts_count)
        numbers = self._court_numbers(tournament.court_numbers, n_courts)
        seats = min(len(ranked) // 4, n_courts) * 4
        # With a head count that is not a multiple of 4 somebody sits out —
        # in turn, not the same people every round.
        sorted_pids, _sitting = pick_byes(
            ranked, seats=seats, byes_so_far=bye_counts(list(all_matches), ids)
        )

        latest_min = max(
            (parse_start_minutes(m.scheduled_time) if m.scheduled_time else 0)
            for m in round_rows
        )
        total_min = latest_min + match_duration

        for i in range(n_courts):
            group = sorted_pids[i * 4 : i * 4 + 4]
            if len(group) < 4:
                break
            self._add_match_for_court(
                db,
                tournament_id=tournament.id,
                court_number=numbers[i],
                round_no=next_round,
                match_number=i + 1,
                scheduled_time=fmt_clock(total_min),
                group=group,
            )
        await db.flush()
        return None

    # ── helpers ────────────────────────────────────────────────────

    @staticmethod
    def _court_numbers(provided: list[int] | None, n_courts: int) -> list[int]:
        if provided and len(provided) == n_courts:
            return provided
        return list(range(1, n_courts + 1))

    @staticmethod
    def _add_match_for_court(
        db: AsyncSession,
        *,
        tournament_id: int,
        court_number: int,
        round_no: int,
        match_number: int,
        scheduled_time: str,
        group: list[int],
    ) -> None:
        # Balanced pairing for a court of 4: (1st & 4th) vs (2nd & 3rd).
        t1 = (group[0], group[3])
        t2 = (group[1], group[2])
        db.add(TournamentMatch(
            tournament_id=tournament_id,
            court_id=None,
            court_number=court_number,
            round=round_no,
            match_number=match_number,
            scheduled_time=scheduled_time,
            team1_player1_id=t1[0],
            team1_player2_id=t1[1],
            team2_player1_id=t2[0],
            team2_player2_id=t2[1],
            status=MatchStatus.scheduled,
        ))
