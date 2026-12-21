from __future__ import annotations

import math
import random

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

_DEFAULT_MATCH_DURATION = 90


class SingleEliminationFormat:
    """Knockout bracket. Winners advance, losers are out.

    Generates the entire R1 up-front (with byes for non-power-of-two team
    counts). When all matches in a round complete, ``on_match_completed``
    inserts the next round. The final's winner becomes the tournament
    champion.
    """

    needs_partners = True

    def normalize_settings(self, raw: dict) -> dict:
        return {
            "participation_price": participation_price(raw),
            "match_duration_minutes": _int(
                raw, "match_duration_minutes", _DEFAULT_MATCH_DURATION
            ),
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
        s = self.normalize_settings(tournament.format_settings or {})
        match_duration = s["match_duration_minutes"]

        n_teams = len(teams)
        if n_teams < 2:
            return
        bracket_size = 2 ** math.ceil(math.log2(n_teams))
        byes = bracket_size - n_teams

        # A bye is always "team vs nobody" — never "nobody vs nobody", which
        # would leave a match that can't be played and block the bracket.
        shuffled = list(teams)
        random.shuffle(shuffled)
        bye_pairs: list[tuple[tuple[int, int] | None, tuple[int, int] | None]] = [
            (t, None) for t in shuffled[:byes]
        ]
        rest = shuffled[byes:]
        real_pairs: list[tuple[tuple[int, int] | None, tuple[int, int] | None]] = [
            (rest[i], rest[i + 1]) for i in range(0, len(rest), 2)
        ]
        # Spread the byes over the bracket so teams that skipped round 1 meet
        # round-1 winners where possible instead of each other.
        r1_pairs = []
        while bye_pairs or real_pairs:
            if bye_pairs:
                r1_pairs.append(bye_pairs.pop())
            if real_pairs:
                r1_pairs.append(real_pairs.pop())

        total_min = parse_start_minutes(tournament.start_time)
        courts = court_numbers or [1]

        played = 0
        for i, (t1, t2) in enumerate(r1_pairs):
            is_bye = (t1 is None) != (t2 is None)
            match = TournamentMatch(
                tournament_id=tournament.id,
                court_id=None,
                court_number=None if is_bye else courts[played % len(courts)],
                round=1,
                match_number=i + 1,
                scheduled_time=(
                    None if is_bye
                    else fmt_clock(total_min + (played // len(courts)) * match_duration)
                ),
                team1_player1_id=t1[0] if t1 else None,
                team1_player2_id=t1[1] if t1 else None,
                team2_player1_id=t2[0] if t2 else None,
                team2_player2_id=t2[1] if t2 else None,
                status=MatchStatus.scheduled,
            )
            # Bye → match auto-completes; the side with players is the winner.
            if is_bye:
                match.status = MatchStatus.completed
                match.winner_team = 1 if t1 is not None else 2
                match.is_walkover = True
            else:
                played += 1
            db.add(match)

    async def on_match_completed(
        self,
        db: AsyncSession,
        *,
        tournament: Tournament,
        completed_match: TournamentMatch,
    ) -> list[int] | None:
        """When all matches in the current round are done, generate next round.

        Returns the champion's user-ids on final-match completion.
        """
        current_round = completed_match.round

        # All matches of this round
        result = await db.execute(
            select(TournamentMatch)
            .where(
                TournamentMatch.tournament_id == tournament.id,
                TournamentMatch.round == current_round,
            )
            .order_by(TournamentMatch.match_number)
        )
        round_matches = list(result.scalars().all())

        if any(m.status != MatchStatus.completed for m in round_matches):
            return None  # round not finished

        # Final?
        if len(round_matches) == 1:
            m = round_matches[0]
            if m.winner_team == 1:
                return [pid for pid in (m.team1_player1_id, m.team1_player2_id) if pid]
            if m.winner_team == 2:
                return [pid for pid in (m.team2_player1_id, m.team2_player2_id) if pid]
            return None

        # Otherwise: pair winners (m1 vs m2, m3 vs m4, …) into next round.
        next_round = current_round + 1
        # Don't re-generate if we already advanced (idempotency on duplicate triggers).
        existing_next = await db.execute(
            select(TournamentMatch.id)
            .where(
                TournamentMatch.tournament_id == tournament.id,
                TournamentMatch.round == next_round,
            )
            .limit(1)
        )
        if existing_next.first() is not None:
            return None

        s = self.normalize_settings(tournament.format_settings or {})
        match_duration = s["match_duration_minutes"]

        # Schedule next round to start after the latest match in current round
        latest_min = max(
            (
                parse_start_minutes(m.scheduled_time)
                if m.scheduled_time else parse_start_minutes(tournament.start_time) - match_duration
            )
            for m in round_matches
        )
        total_min = latest_min + match_duration
        n_courts = max(1, tournament.courts_count)
        nums = tournament.court_numbers
        courts = nums if nums and len(nums) == n_courts else list(range(1, n_courts + 1))

        new_match_num = 0
        for i in range(0, len(round_matches), 2):
            a, b = round_matches[i], round_matches[i + 1]
            slot = new_match_num
            new_match_num += 1
            db.add(TournamentMatch(
                tournament_id=tournament.id,
                court_id=None,
                court_number=courts[slot % len(courts)],
                round=next_round,
                match_number=new_match_num,
                scheduled_time=fmt_clock(total_min + (slot // len(courts)) * match_duration),
                team1_player1_id=(a.team1_player1_id if a.winner_team == 1 else a.team2_player1_id),
                team1_player2_id=(a.team1_player2_id if a.winner_team == 1 else a.team2_player2_id),
                team2_player1_id=(b.team1_player1_id if b.winner_team == 1 else b.team2_player1_id),
                team2_player2_id=(b.team1_player2_id if b.winner_team == 1 else b.team2_player2_id),
                status=MatchStatus.scheduled,
            ))

        await db.flush()
        return None  # not the final, no champion yet
