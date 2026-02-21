import itertools
import math
import random
from datetime import date as DateType, time as TimeType, timedelta
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.tournament import (
    Tournament,
    TournamentCourt,
    TournamentParticipant,
    TournamentMatch,
    TournamentStatus,
    MatchStatus,
)
from app.models.booking import Booking, BookingStatus
from app.models.court import Court
from app.schemas.tournament import LeaderboardEntry, UserSnippet


class TournamentRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── helpers ──────────────────────────────────────────────────────────────

    def _load_opts(self):
        return [
            selectinload(Tournament.organizer),
            selectinload(Tournament.courts).selectinload(TournamentCourt.booking),
            selectinload(Tournament.participants).selectinload(TournamentParticipant.user),
            selectinload(Tournament.participants).selectinload(TournamentParticipant.partner),
            selectinload(Tournament.matches).selectinload(TournamentMatch.team1_player1),
            selectinload(Tournament.matches).selectinload(TournamentMatch.team1_player2),
            selectinload(Tournament.matches).selectinload(TournamentMatch.team2_player1),
            selectinload(Tournament.matches).selectinload(TournamentMatch.team2_player2),
        ]

    # ── Available courts ──────────────────────────────────────────────────────

    async def get_available_courts(
        self, booking_date: DateType, start_time: str, duration_hours: float
    ) -> list[Court]:
        """Return all active courts that are free at the given date + time slot."""
        h, m, *_ = [int(x) for x in start_time.split(':')]
        slot_start = TimeType(h, m)
        total_min = h * 60 + m + int(duration_hours * 60)
        slot_end = TimeType(total_min // 60 % 24, total_min % 60)

        # Fetch all courts
        result = await self._db.execute(
            select(Court).where(Court.is_active == True)  # noqa: E712
        )
        courts = list(result.scalars().all())

        # Fetch court_ids that are booked at this slot
        booked_result = await self._db.execute(
            select(Booking.court_id).where(
                Booking.date == booking_date,
                Booking.status.in_([BookingStatus.confirmed, BookingStatus.pending]),
                Booking.start_time <= slot_start,
                Booking.end_time > slot_start,
            )
        )
        booked_ids = {row[0] for row in booked_result.all()}

        # Filter: court open during the slot AND not booked
        available = []
        for court in courts:
            oh, om = map(int, court.open_time.split(':'))
            ch, cm = map(int, court.close_time.split(':'))
            open_t = TimeType(oh, om)
            close_t = TimeType(ch, cm)
            if open_t <= slot_start and slot_end <= close_t and court.id not in booked_ids:
                available.append(court)

        return available

    # ── CRUD ─────────────────────────────────────────────────────────────────

    async def create(
        self,
        *,
        title: str,
        description: Optional[str],
        format: str,
        booking_date: str,
        start_time: str,
        organizer_id: int,
        court_ids: list[int],
        duration_hours: float,
    ) -> Tournament:
        """
        Auto-create bookings for each requested court, then create the tournament
        and link all bookings. Everything in one transaction.
        """
        if not court_ids:
            raise ValueError('Select at least one court')

        # Verify courts exist and are active
        result = await self._db.execute(
            select(Court).where(Court.id.in_(court_ids), Court.is_active == True)  # noqa: E712
        )
        courts = list(result.scalars().all())
        if len(courts) != len(court_ids):
            raise ValueError('Some courts not found or inactive')

        # Parse start/end time
        h, m, *_ = [int(x) for x in start_time.split(':')]
        total_min = h * 60 + m + int(duration_hours * 60)
        end_h, end_m = total_min // 60 % 24, total_min % 60
        end_time_str = f"{end_h:02d}:{end_m:02d}:00"

        # Check availability for each court
        from app.repositories.booking import BookingRepository
        booking_repo = BookingRepository(self._db)

        bookings: list[Booking] = []
        for court in courts:
            # Check no overlap
            overlap = await self._db.execute(
                select(Booking).where(
                    Booking.court_id == court.id,
                    Booking.date == booking_date,
                    Booking.status.in_([BookingStatus.confirmed, BookingStatus.pending]),
                    Booking.start_time == start_time,
                )
            )
            if overlap.scalar_one_or_none():
                raise ValueError(f'Court "{court.name}" is already booked at this time')

            booking = await booking_repo.create(
                court_id=court.id,
                organizer_id=organizer_id,
                date=booking_date,
                start_time=start_time,
                duration_hours=duration_hours,
                player_ids=[],
                payment_method='tournament',
            )
            bookings.append(booking)

        max_participants = len(bookings) * 4

        tournament = Tournament(
            title=title,
            description=description,
            format=format,
            status=TournamentStatus.draft,
            date=booking_date,
            start_time=start_time,
            organizer_id=organizer_id,
            max_participants=max_participants,
        )
        self._db.add(tournament)
        await self._db.flush()

        for booking in bookings:
            self._db.add(TournamentCourt(tournament_id=tournament.id, booking_id=booking.id))

        await self._db.commit()
        return await self.get(tournament.id)  # type: ignore[return-value]

    async def get(self, tournament_id: int) -> Optional[Tournament]:
        result = await self._db.execute(
            select(Tournament)
            .options(*self._load_opts())
            .where(Tournament.id == tournament_id)
        )
        return result.scalar_one_or_none()

    async def get_by_code(self, code: str) -> Optional[Tournament]:
        result = await self._db.execute(
            select(Tournament)
            .options(*self._load_opts())
            .where(Tournament.entry_code == code)
        )
        return result.scalar_one_or_none()

    async def list_open(self) -> list[Tournament]:
        result = await self._db.execute(
            select(Tournament)
            .options(selectinload(Tournament.organizer), selectinload(Tournament.participants))
            .where(Tournament.status.in_([TournamentStatus.draft, TournamentStatus.registration]))
            .order_by(Tournament.date.asc())
        )
        return list(result.scalars().all())

    async def list_all(self) -> list[Tournament]:
        result = await self._db.execute(
            select(Tournament)
            .options(selectinload(Tournament.organizer), selectinload(Tournament.participants))
            .order_by(Tournament.date.desc())
        )
        return list(result.scalars().all())

    async def set_status(self, tournament: Tournament, status: TournamentStatus) -> Tournament:
        tournament.status = status
        await self._db.commit()
        await self._db.refresh(tournament)
        return tournament

    # ── Registration ─────────────────────────────────────────────────────────

    async def join(self, tournament: Tournament, user_id: int) -> TournamentParticipant:
        if tournament.status != TournamentStatus.registration:
            raise ValueError('Tournament is not open for registration')
        if len(tournament.participants) >= tournament.max_participants:
            raise ValueError('Tournament is full')
        # check already joined
        already = any(p.user_id == user_id for p in tournament.participants)
        if already:
            raise ValueError('Already registered')

        participant = TournamentParticipant(tournament_id=tournament.id, user_id=user_id)
        self._db.add(participant)
        await self._db.commit()
        return participant

    # ── Start tournament ─────────────────────────────────────────────────────

    async def start(self, tournament: Tournament) -> Tournament:
        if tournament.status != TournamentStatus.registration:
            raise ValueError('Tournament must be in registration status to start')

        participants = tournament.participants
        if len(participants) < 4:
            raise ValueError('Need at least 4 participants to start')

        # Assign random pairs (partners)
        shuffled = participants.copy()
        random.shuffle(shuffled)
        for i in range(0, len(shuffled) - 1, 2):
            shuffled[i].partner_id = shuffled[i + 1].user_id
            shuffled[i + 1].partner_id = shuffled[i].user_id

        await self._db.flush()

        # Build teams: list of (player1_id, player2_id)
        teams: list[tuple[int, int]] = []
        seen = set()
        for p in participants:
            if p.user_id not in seen and p.partner_id is not None:
                teams.append((p.user_id, p.partner_id))
                seen.add(p.user_id)
                seen.add(p.partner_id)

        courts = [tc.booking.court_id for tc in tournament.courts]

        if tournament.format.value == 'round_robin':
            await self._generate_round_robin(tournament.id, teams, courts, tournament.start_time)
        else:
            await self._generate_single_elimination(tournament.id, teams, courts, tournament.start_time)

        tournament.status = TournamentStatus.active
        await self._db.commit()
        return await self.get(tournament.id)  # type: ignore[return-value]

    async def _generate_round_robin(
        self,
        tournament_id: int,
        teams: list[tuple[int, int]],
        court_ids: list[int],
        start_time: str,
    ) -> None:
        """Generate all pairings: every team plays every other team once."""
        pairs = list(itertools.combinations(range(len(teams)), 2))
        random.shuffle(pairs)

        # Parse start time, schedule matches every 90 min
        h, m, *_ = [int(x) for x in start_time.split(':')]
        total_min = h * 60 + m

        for match_num, (i, j) in enumerate(pairs):
            court_id = court_ids[match_num % len(court_ids)] if court_ids else None
            t_h = (total_min // 60) % 24
            t_m = total_min % 60
            sched = f"{t_h:02d}:{t_m:02d}:00"

            self._db.add(TournamentMatch(
                tournament_id=tournament_id,
                court_id=court_id,
                round=1,
                match_number=match_num + 1,
                scheduled_time=sched,
                team1_player1_id=teams[i][0],
                team1_player2_id=teams[i][1],
                team2_player1_id=teams[j][0],
                team2_player2_id=teams[j][1],
                status=MatchStatus.scheduled,
            ))
            total_min += 90  # next match 90 min later

    async def _generate_single_elimination(
        self,
        tournament_id: int,
        teams: list[tuple[int, int]],
        court_ids: list[int],
        start_time: str,
    ) -> None:
        """Generate first-round bracket (bye slots left as None teams)."""
        import math
        n_teams = len(teams)
        bracket_size = 2 ** math.ceil(math.log2(max(n_teams, 2)))
        # pad with None for byes
        padded = teams + [(0, 0)] * (bracket_size - n_teams)
        random.shuffle(padded)

        h, m, *_ = [int(x) for x in start_time.split(':')]
        total_min = h * 60 + m

        match_num = 0
        for i in range(0, bracket_size, 2):
            t1, t2 = padded[i], padded[i + 1]
            court_id = court_ids[match_num % len(court_ids)] if court_ids else None
            t_h = (total_min // 60) % 24
            t_m = total_min % 60
            sched = f"{t_h:02d}:{t_m:02d}:00"

            self._db.add(TournamentMatch(
                tournament_id=tournament_id,
                court_id=court_id,
                round=1,
                match_number=match_num + 1,
                scheduled_time=sched,
                team1_player1_id=t1[0] or None,
                team1_player2_id=t1[1] or None,
                team2_player1_id=t2[0] or None,
                team2_player2_id=t2[1] or None,
                status=MatchStatus.scheduled,
            ))
            total_min += 90
            match_num += 1

    # ── Score submission ──────────────────────────────────────────────────────

    async def submit_score(
        self,
        match: TournamentMatch,
        submitter_id: int,
        score_team1: str,
        score_team2: str,
        winner_team: int,
    ) -> TournamentMatch:
        player_ids = {
            match.team1_player1_id,
            match.team1_player2_id,
            match.team2_player1_id,
            match.team2_player2_id,
        }
        if submitter_id not in player_ids:
            raise ValueError('You are not a participant of this match')
        if match.status == MatchStatus.completed:
            raise ValueError('Match already completed')

        if match.status == MatchStatus.scheduled:
            # first submission — wait for confirmation
            match.score_team1 = score_team1
            match.score_team2 = score_team2
            match.winner_team = winner_team
            match.submitted_by_id = submitter_id
            match.status = MatchStatus.pending_confirmation
        else:
            # second submission — confirm if agrees, else reset
            if match.winner_team == winner_team:
                match.status = MatchStatus.completed
                await self._update_leaderboard_stats(match)
            else:
                # disagreement — reset
                match.status = MatchStatus.scheduled
                match.score_team1 = None
                match.score_team2 = None
                match.winner_team = None
                match.submitted_by_id = None

        await self._db.commit()
        await self._db.refresh(match)
        return match

    async def _update_leaderboard_stats(self, match: TournamentMatch) -> None:
        """Update games_count and wins_count on User after match completes."""
        from app.models.user import User

        winner_ids: list[int] = []
        loser_ids: list[int] = []

        t1 = [match.team1_player1_id, match.team1_player2_id]
        t2 = [match.team2_player1_id, match.team2_player2_id]

        if match.winner_team == 1:
            winner_ids, loser_ids = [i for i in t1 if i], [i for i in t2 if i]
        else:
            winner_ids, loser_ids = [i for i in t2 if i], [i for i in t1 if i]

        for uid in winner_ids + loser_ids:
            result = await self._db.execute(select(User).where(User.id == uid))
            user = result.scalar_one_or_none()
            if user:
                user.games_count += 1
                if uid in winner_ids:
                    user.wins_count += 1

    # ── Leaderboard ───────────────────────────────────────────────────────────

    async def get_match(self, match_id: int) -> Optional[TournamentMatch]:
        result = await self._db.execute(
            select(TournamentMatch)
            .options(
                selectinload(TournamentMatch.team1_player1),
                selectinload(TournamentMatch.team1_player2),
                selectinload(TournamentMatch.team2_player1),
                selectinload(TournamentMatch.team2_player2),
            )
            .where(TournamentMatch.id == match_id)
        )
        return result.scalar_one_or_none()

    def compute_leaderboard(self, tournament: Tournament) -> list[LeaderboardEntry]:
        """Compute Round Robin leaderboard from completed matches."""
        # {user_id: {wins, losses, points, sets_won, sets_lost}}
        stats: dict[int, dict] = {}

        def ensure(uid: int, user_obj) -> None:
            if uid not in stats:
                stats[uid] = {
                    'user': user_obj,
                    'wins': 0, 'losses': 0, 'points': 0,
                    'sets_won': 0, 'sets_lost': 0,
                }

        for match in tournament.matches:
            if match.status != MatchStatus.completed:
                continue

            t1 = [match.team1_player1, match.team1_player2]
            t2 = [match.team2_player1, match.team2_player2]

            for p in t1:
                if p:
                    ensure(p.id, p)
            for p in t2:
                if p:
                    ensure(p.id, p)

            # Parse sets from score strings like "6-4, 7-5"
            def parse_sets(s1: Optional[str], s2: Optional[str]) -> tuple[int, int]:
                if not s1 or not s2:
                    return 0, 0
                sw, sl = 0, 0
                parts1 = [x.strip() for x in s1.split(',')]
                parts2 = [x.strip() for x in s2.split(',')]
                for p1, p2 in zip(parts1, parts2):
                    try:
                        g1, g2 = int(p1), int(p2)
                        sw += g1
                        sl += g2
                    except ValueError:
                        pass
                return sw, sl

            sw1, sl1 = parse_sets(match.score_team1, match.score_team2)

            winner_team = match.winner_team
            for p in t1:
                if p and p.id in stats:
                    if winner_team == 1:
                        stats[p.id]['wins'] += 1
                        stats[p.id]['points'] += 3
                    else:
                        stats[p.id]['losses'] += 1
                    stats[p.id]['sets_won'] += sw1
                    stats[p.id]['sets_lost'] += sl1
            for p in t2:
                if p and p.id in stats:
                    if winner_team == 2:
                        stats[p.id]['wins'] += 1
                        stats[p.id]['points'] += 3
                    else:
                        stats[p.id]['losses'] += 1
                    stats[p.id]['sets_won'] += sl1
                    stats[p.id]['sets_lost'] += sw1

        sorted_entries = sorted(
            stats.values(),
            key=lambda x: (-x['points'], -(x['sets_won'] - x['sets_lost'])),
        )

        leaderboard = []
        # Build partner map
        partner_map: dict[int, object] = {}
        for p in tournament.participants:
            if p.partner:
                partner_map[p.user_id] = p.partner

        for rank, entry in enumerate(sorted_entries, 1):
            user = entry['user']
            partner = partner_map.get(user.id)
            leaderboard.append(LeaderboardEntry(
                rank=rank,
                user=UserSnippet(
                    id=user.id,
                    first_name=user.first_name,
                    last_name=user.last_name,
                    username=user.username,
                    rating=user.rating,
                ),
                partner=UserSnippet(
                    id=partner.id,
                    first_name=partner.first_name,
                    last_name=partner.last_name,
                    username=partner.username,
                    rating=partner.rating,
                ) if partner else None,
                wins=entry['wins'],
                losses=entry['losses'],
                points=entry['points'],
                sets_won=entry['sets_won'],
                sets_lost=entry['sets_lost'],
                set_diff=entry['sets_won'] - entry['sets_lost'],
            ))

        return leaderboard
