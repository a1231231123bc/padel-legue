from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tournaments.formats._scheduler import fmt_clock, parse_start_minutes
from app.domains.tournaments.formats.base import _int, participation_price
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
            "participation_price_aed": participation_price(raw),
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
            key=lambda p: LEVEL_RANK.get(p.user.level if p.user else "C", 4),
            reverse=True,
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

        # Score each player by accumulated +1 per win across all completed matches
        all_matches = (await db.execute(
            select(TournamentMatch).where(
                TournamentMatch.tournament_id == tournament.id,
                TournamentMatch.status == MatchStatus.completed,
            )
        )).scalars().all()

        score: dict[int, int] = {}
        for m in all_matches:
            t1 = [pid for pid in (m.team1_player1_id, m.team1_player2_id) if pid]
            t2 = [pid for pid in (m.team2_player1_id, m.team2_player2_id) if pid]
            for pid in t1 + t2:
                score.setdefault(pid, 0)
            if m.winner_team == 1:
                for pid in t1:
                    score[pid] = score.get(pid, 0) + 1
            elif m.winner_team == 2:
                for pid in t2:
                    score[pid] = score.get(pid, 0) + 1

        # Sort players by score desc, then re-bucket into groups of 4
        sorted_pids = sorted(score.keys(), key=lambda pid: -score[pid])
        n_courts = max(1, tournament.courts_count)
        numbers = self._court_numbers(tournament.court_numbers, n_courts)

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
