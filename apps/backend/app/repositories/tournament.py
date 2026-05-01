import itertools
import math
import random
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.tournament import (
    MatchStatus,
    ParticipantStatus,
    Tournament,
    TournamentFormat,
    TournamentMatch,
    TournamentParticipant,
    TournamentStatus,
)
from app.models.user import User
from app.schemas.tournament import LEVEL_RANK, LeaderboardEntry, UserSnippet


def _court_numbers_for_start(tournament) -> list[int]:
    """Return court numbers for match distribution. Default [1,2,...,courts_count]."""
    nums = tournament.court_numbers
    n = max(1, tournament.courts_count)
    if nums and len(nums) == n and all(isinstance(x, int) and 1 <= x <= 99 for x in nums):
        return list(nums)
    return list(range(1, n + 1))


class TournamentRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── helpers ──────────────────────────────────────────────────────────────

    def _load_opts(self):
        return [
            selectinload(Tournament.organizer),
            selectinload(Tournament.participants).selectinload(TournamentParticipant.user),
            selectinload(Tournament.participants).selectinload(TournamentParticipant.partner),
            selectinload(Tournament.matches).selectinload(TournamentMatch.team1_player1),
            selectinload(Tournament.matches).selectinload(TournamentMatch.team1_player2),
            selectinload(Tournament.matches).selectinload(TournamentMatch.team2_player1),
            selectinload(Tournament.matches).selectinload(TournamentMatch.team2_player2),
        ]

    # ── CRUD ─────────────────────────────────────────────────────────────────

    async def ensure_participant(self, tournament_id: int, user_id: int) -> None:
        """Idempotently ensure user is registered in tournament participants."""
        result = await self._db.execute(
            select(TournamentParticipant).where(
                TournamentParticipant.tournament_id == tournament_id,
                TournamentParticipant.user_id == user_id,
            )
        )
        participant = result.scalar_one_or_none()
        if participant is not None:
            return

        self._db.add(TournamentParticipant(tournament_id=tournament_id, user_id=user_id))
        await self._db.flush()

    async def create(
        self,
        *,
        title: str,
        description: str | None,
        format: str,
        booking_date: str,
        start_time: str,
        organizer_id: int,
        venue_name: str,
        courts_count: int,
        min_level: str,
        max_level: str,
        format_settings: dict,
    ) -> Tournament:
        """Create a tournament. Organizer books courts offline; we just store venue + count."""
        if courts_count < 1:
            raise ValueError('courts_count must be at least 1')

        normalized_settings = self._normalize_format_settings(TournamentFormat(format), format_settings)

        tournament = Tournament(
            title=title,
            description=description,
            format=format,
            status=TournamentStatus.draft,
            date=booking_date,
            start_time=start_time,
            organizer_id=organizer_id,
            venue_name=venue_name,
            courts_count=courts_count,
            min_level=min_level,
            max_level=max_level,
            format_settings=normalized_settings,
            max_participants=courts_count * 4,
        )
        self._db.add(tournament)
        await self._db.flush()
        await self._db.commit()
        return await self.get(tournament.id)  # type: ignore[return-value]

    async def update(
        self,
        tournament: Tournament,
        *,
        title: str,
        description: str | None,
        format: str,
        booking_date: str,
        start_time: str,
        venue_name: str,
        courts_count: int,
        min_level: str,
        max_level: str,
        format_settings: dict,
    ) -> Tournament:
        if courts_count < 1:
            raise ValueError('courts_count must be at least 1')
        max_participants = courts_count * 4
        if self._confirmed_count(tournament) > max_participants:
            raise ValueError('Cannot reduce courts_count below already registered participants')

        normalized_settings = self._normalize_format_settings(TournamentFormat(format), format_settings)

        tournament.title = title
        tournament.description = description
        tournament.format = format
        tournament.date = booking_date
        tournament.start_time = start_time
        tournament.venue_name = venue_name
        tournament.courts_count = courts_count
        tournament.min_level = min_level
        tournament.max_level = max_level
        tournament.format_settings = normalized_settings
        tournament.max_participants = max_participants

        await self._db.commit()
        return await self.get(tournament.id)  # type: ignore[return-value]

    async def get(self, tournament_id: int) -> Tournament | None:
        result = await self._db.execute(
            select(Tournament)
            .options(*self._load_opts())
            .where(Tournament.id == tournament_id)
        )
        return result.scalar_one_or_none()

    async def get_by_code(self, code: str) -> Tournament | None:
        result = await self._db.execute(
            select(Tournament)
            .options(*self._load_opts())
            .where(Tournament.entry_code == code)
        )
        return result.scalar_one_or_none()

    async def count_participants(self, tournament_id: int) -> int:
        """Count confirmed + invited participants (not waitlisted)."""
        result = await self._db.execute(
            select(func.count(TournamentParticipant.id))
            .where(
                TournamentParticipant.tournament_id == tournament_id,
                TournamentParticipant.status.in_([
                    ParticipantStatus.confirmed.value,
                    ParticipantStatus.invited.value,
                ]),
            )
        )
        return int(result.scalar_one())

    async def get_confirmed_participant_names(self, tournament_id: int) -> list[str]:
        """Get display names of confirmed+invited participants, fresh from DB."""
        result = await self._db.execute(
            select(TournamentParticipant)
            .options(selectinload(TournamentParticipant.user))
            .where(
                TournamentParticipant.tournament_id == tournament_id,
                TournamentParticipant.status.in_([
                    ParticipantStatus.confirmed.value,
                    ParticipantStatus.invited.value,
                ]),
            )
            .order_by(TournamentParticipant.id)
        )
        participants = list(result.scalars().all())
        return [p.user.full_name for p in participants if p.user]

    async def get_waitlisted_participant_names(self, tournament_id: int) -> list[str]:
        """Get display names of waitlisted participants, ordered by waitlisted_at."""
        result = await self._db.execute(
            select(TournamentParticipant)
            .options(selectinload(TournamentParticipant.user))
            .where(
                TournamentParticipant.tournament_id == tournament_id,
                TournamentParticipant.status == ParticipantStatus.waitlisted.value,
            )
            .order_by(TournamentParticipant.waitlisted_at.asc().nulls_last())
        )
        participants = list(result.scalars().all())
        return [p.user.full_name for p in participants if p.user]

    async def list_open(self) -> list[Tournament]:
        result = await self._db.execute(
            select(Tournament)
            .options(
                selectinload(Tournament.organizer),
                selectinload(Tournament.participants).selectinload(TournamentParticipant.user),
                selectinload(Tournament.participants).selectinload(TournamentParticipant.partner),
            )
            .where(
                Tournament.status.in_([
                    TournamentStatus.draft,
                    TournamentStatus.registration,
                    TournamentStatus.active,
                ])
            )
            .order_by(Tournament.date.asc())
        )
        return list(result.scalars().all())

    async def list_all(self) -> list[Tournament]:
        result = await self._db.execute(
            select(Tournament)
            .options(
                selectinload(Tournament.organizer),
                selectinload(Tournament.participants).selectinload(TournamentParticipant.user),
                selectinload(Tournament.participants).selectinload(TournamentParticipant.partner),
            )
            .order_by(Tournament.date.desc())
        )
        return list(result.scalars().all())

    async def set_status(self, tournament: Tournament, status: TournamentStatus) -> Tournament:
        tournament.status = status
        await self._db.commit()
        await self._db.refresh(tournament)
        return tournament

    async def maybe_auto_complete_if_overdue(self, tournament: Tournament) -> bool:
        """If tournament is active and 2h past planned start, set to completed. Return True if updated."""
        if tournament.status != TournamentStatus.active:
            return False
        try:
            dt_str = f"{tournament.date}T{tournament.start_time}"
            start_dt = datetime.fromisoformat(dt_str.replace('Z', '+00:00'))
            if start_dt.tzinfo is None:
                start_dt = start_dt.replace(tzinfo=UTC)
            cutoff = start_dt + timedelta(hours=2)
            if datetime.now(UTC) >= cutoff:
                tournament.status = TournamentStatus.completed
                await self._db.commit()
                await self._db.refresh(tournament)
                return True
        except (ValueError, TypeError):
            pass
        return False

    async def delete(self, tournament: Tournament) -> None:
        await self._db.delete(tournament)
        await self._db.commit()

    # ── Registration ─────────────────────────────────────────────────────────

    def _confirmed_count(self, tournament: Tournament) -> int:
        """Count participants with status confirmed or invited (they occupy a slot)."""
        return sum(
            1 for p in tournament.participants
            if p.status in (ParticipantStatus.confirmed.value, ParticipantStatus.invited.value)
        )

    async def _lock_tournament(self, tournament_id: int) -> Tournament | None:
        """Acquire a row-level lock on the tournament to serialize roster mutations."""
        result = await self._db.execute(
            select(Tournament).where(Tournament.id == tournament_id).with_for_update()
        )
        return result.scalar_one_or_none()

    async def _confirmed_count_fresh(self, tournament_id: int) -> int:
        """Count confirmed+invited participants from DB (bypasses session cache)."""
        result = await self._db.execute(
            select(func.count(TournamentParticipant.id)).where(
                TournamentParticipant.tournament_id == tournament_id,
                TournamentParticipant.status.in_([
                    ParticipantStatus.confirmed.value,
                    ParticipantStatus.invited.value,
                ]),
            )
        )
        return int(result.scalar_one())

    async def _find_participant_fresh(
        self, tournament_id: int, user_id: int
    ) -> TournamentParticipant | None:
        result = await self._db.execute(
            select(TournamentParticipant).where(
                TournamentParticipant.tournament_id == tournament_id,
                TournamentParticipant.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def join(self, tournament: Tournament, user_id: int) -> TournamentParticipant:
        if tournament.status != TournamentStatus.registration:
            raise ValueError('Tournament is not open for registration')

        # Lock tournament row to serialize concurrent joins on the same tournament.
        locked = await self._lock_tournament(tournament.id)
        if locked is None:
            raise ValueError('Tournament not found')
        if locked.status != TournamentStatus.registration:
            raise ValueError('Tournament is not open for registration')

        if await self._find_participant_fresh(tournament.id, user_id) is not None:
            raise ValueError('Already registered')

        is_full = await self._confirmed_count_fresh(tournament.id) >= locked.max_participants
        if is_full:
            participant = TournamentParticipant(
                tournament_id=tournament.id,
                user_id=user_id,
                status=ParticipantStatus.waitlisted.value,
                waitlisted_at=datetime.now(UTC),
            )
        else:
            participant = TournamentParticipant(
                tournament_id=tournament.id,
                user_id=user_id,
                status=ParticipantStatus.confirmed.value,
            )
        self._db.add(participant)
        await self._db.commit()
        return participant

    async def leave(self, tournament: Tournament, user_id: int) -> TournamentParticipant | None:
        """Remove participant. If they were confirmed, promote next waitlisted. Returns promoted participant or None."""
        if tournament.status not in {TournamentStatus.draft, TournamentStatus.registration}:
            raise ValueError('Leaving is allowed only before tournament start')

        locked = await self._lock_tournament(tournament.id)
        if locked is None:
            raise ValueError('Tournament not found')

        participant = await self._find_participant_fresh(tournament.id, user_id)
        if not participant:
            raise ValueError('You are not registered in this tournament')
        was_confirmed = participant.status in (ParticipantStatus.confirmed.value, ParticipantStatus.invited.value)
        await self._db.delete(participant)
        await self._db.flush()
        promoted = None
        if was_confirmed:
            promoted = await self._promote_next_waitlisted(tournament)
        await self._db.commit()
        return promoted

    async def kick_participant(self, tournament: Tournament, user_id: int) -> TournamentParticipant | None:
        """Kick participant. Returns promoted waitlisted participant or None."""
        locked = await self._lock_tournament(tournament.id)
        if locked is None:
            raise ValueError('Tournament not found')

        participant = await self._find_participant_fresh(tournament.id, user_id)
        if not participant:
            raise ValueError('Participant not found')
        was_confirmed = participant.status in (ParticipantStatus.confirmed.value, ParticipantStatus.invited.value)
        await self._db.delete(participant)
        await self._db.flush()
        promoted = None
        if was_confirmed:
            promoted = await self._promote_next_waitlisted(tournament)
        await self._db.commit()
        return promoted

    async def replace_participant(
        self,
        tournament: Tournament,
        old_user_id: int,
        new_user: User,
    ) -> None:
        participant = next((p for p in tournament.participants if p.user_id == old_user_id), None)
        if not participant:
            raise ValueError('Participant not found')
        if any(p.user_id == new_user.id for p in tournament.participants):
            raise ValueError('Replacement user is already in tournament')

        participant.user_id = new_user.id
        participant.partner_id = None
        participant.seed = None
        await self._db.commit()

    async def add_participant_manual(self, tournament: Tournament, user_id: int) -> TournamentParticipant:
        if tournament.status not in {TournamentStatus.draft, TournamentStatus.registration}:
            raise ValueError('Adding participants is allowed only before tournament start')

        locked = await self._lock_tournament(tournament.id)
        if locked is None:
            raise ValueError('Tournament not found')
        if await self._confirmed_count_fresh(tournament.id) >= locked.max_participants:
            raise ValueError('Tournament is full')
        if await self._find_participant_fresh(tournament.id, user_id) is not None:
            raise ValueError('Participant is already in tournament')

        participant = TournamentParticipant(
            tournament_id=tournament.id,
            user_id=user_id,
            status=ParticipantStatus.confirmed.value,
        )
        self._db.add(participant)
        await self._db.commit()
        return participant

    # ── Waitlist ──────────────────────────────────────────────────────────────

    async def _promote_next_waitlisted(self, tournament: Tournament) -> TournamentParticipant | None:
        """Find first waitlisted participant (by waitlisted_at) and set status to invited."""
        result = await self._db.execute(
            select(TournamentParticipant)
            .options(selectinload(TournamentParticipant.user))
            .where(
                TournamentParticipant.tournament_id == tournament.id,
                TournamentParticipant.status == ParticipantStatus.waitlisted.value,
            )
            .order_by(TournamentParticipant.waitlisted_at.asc())
            .limit(1)
        )
        next_in_line = result.scalar_one_or_none()
        if next_in_line:
            next_in_line.status = ParticipantStatus.invited.value
            await self._db.flush()
        return next_in_line

    async def confirm_waitlist(self, tournament: Tournament, user_id: int) -> TournamentParticipant:
        """Confirm invitation from waitlist — move to confirmed."""
        if await self._lock_tournament(tournament.id) is None:
            raise ValueError('Tournament not found')
        participant = await self._find_participant_fresh(tournament.id, user_id)
        if not participant:
            raise ValueError('You are not in this tournament')
        if participant.status != ParticipantStatus.invited.value:
            raise ValueError('No pending invitation')
        participant.status = ParticipantStatus.confirmed.value
        participant.waitlisted_at = None
        await self._db.commit()
        return participant

    async def decline_waitlist(self, tournament: Tournament, user_id: int) -> TournamentParticipant | None:
        """Decline invitation — remove participant and promote next. Returns promoted or None."""
        if await self._lock_tournament(tournament.id) is None:
            raise ValueError('Tournament not found')
        participant = await self._find_participant_fresh(tournament.id, user_id)
        if not participant:
            raise ValueError('You are not in this tournament')
        if participant.status != ParticipantStatus.invited.value:
            raise ValueError('No pending invitation')
        await self._db.delete(participant)
        await self._db.flush()
        promoted = await self._promote_next_waitlisted(tournament)
        await self._db.commit()
        return promoted

    # ── Start tournament ─────────────────────────────────────────────────────

    async def start(self, tournament: Tournament) -> Tournament:
        if tournament.status != TournamentStatus.registration:
            raise ValueError('Tournament must be in registration status to start')

        participants = [p for p in tournament.participants if p.status == ParticipantStatus.confirmed.value]
        if len(participants) < 4:
            raise ValueError('Need at least 4 participants to start')
        if len(participants) % 2 != 0:
            raise ValueError('Need even number of participants')

        teams: list[tuple[int, int]] = []
        if tournament.format.value != 'social_games':
            # Assign random pairs (partners) for formats that use fixed teams
            shuffled = participants.copy()
            random.shuffle(shuffled)
            for i in range(0, len(shuffled) - 1, 2):
                shuffled[i].partner_id = shuffled[i + 1].user_id
                shuffled[i + 1].partner_id = shuffled[i].user_id

            await self._db.flush()

            # Build teams: list of (player1_id, player2_id)
            seen = set()
            for p in participants:
                if p.user_id not in seen and p.partner_id is not None:
                    teams.append((p.user_id, p.partner_id))
                    seen.add(p.user_id)
                    seen.add(p.partner_id)

        if tournament.format.value == 'round_robin':
            settings = self._normalize_format_settings(TournamentFormat.round_robin, tournament.format_settings or {})
            await self._generate_round_robin(
                tournament.id,
                teams,
                [],
                tournament.start_time,
                match_duration_minutes=settings['match_duration_minutes'],
                match_limit=None,
            )
        elif tournament.format.value == 'single_elimination':
            await self._generate_single_elimination(tournament.id, teams, [], tournament.start_time)
        elif tournament.format.value == 'doubles_matches':
            settings = self._normalize_format_settings(TournamentFormat.doubles_matches, tournament.format_settings or {})
            await self._generate_round_robin(
                tournament.id,
                teams,
                [],
                tournament.start_time,
                match_duration_minutes=settings['match_duration_minutes'],
                match_limit=None,
            )
        elif tournament.format.value == 'americano':
            settings = self._normalize_format_settings(TournamentFormat.americano, tournament.format_settings or {})
            await self._generate_round_robin(
                tournament.id,
                teams,
                [],
                tournament.start_time,
                match_duration_minutes=settings['match_duration_minutes'],
                match_limit=settings['rounds'] * max(1, tournament.courts_count),
            )
        elif tournament.format.value == 'mexicano':
            settings = self._normalize_format_settings(TournamentFormat.mexicano, tournament.format_settings or {})
            await self._generate_round_robin(
                tournament.id,
                teams,
                [],
                tournament.start_time,
                match_duration_minutes=settings['round_duration_minutes'] + settings['rest_between_rounds_minutes'],
                match_limit=settings['rounds'] * max(1, tournament.courts_count),
            )
        elif tournament.format.value == 'king_of_court':
            settings = self._normalize_format_settings(TournamentFormat.king_of_court, tournament.format_settings or {})
            await self._generate_round_robin(
                tournament.id,
                teams,
                [],
                tournament.start_time,
                match_duration_minutes=settings['round_duration_minutes'],
                match_limit=settings['rounds'] * max(1, tournament.courts_count),
            )
        elif tournament.format.value == 'social_games':
            # Social games: no fixed partners, generate first round only (level-based distribution)
            court_numbers = _court_numbers_for_start(tournament)
            await self._generate_social_games_first_round(
                tournament.id,
                participants,
                tournament.courts_count,
                tournament.start_time,
                court_numbers=court_numbers,
            )
        else:
            await self._generate_round_robin(tournament.id, teams, [], tournament.start_time, 90, None)

        tournament.status = TournamentStatus.active
        await self._db.commit()
        return await self.get(tournament.id)  # type: ignore[return-value]

    async def _generate_round_robin(
        self,
        tournament_id: int,
        teams: list[tuple[int, int]],
        court_ids: list[int],
        start_time: str,
        match_duration_minutes: int = 90,
        match_limit: int | None = None,
    ) -> None:
        """Generate all pairings: every team plays every other team once."""
        pairs = list(itertools.combinations(range(len(teams)), 2))
        random.shuffle(pairs)
        if match_limit is not None:
            pairs = pairs[: max(0, match_limit)]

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
            total_min += match_duration_minutes

    async def _generate_single_elimination(
        self,
        tournament_id: int,
        teams: list[tuple[int, int]],
        court_ids: list[int],
        start_time: str,
    ) -> None:
        """Generate first-round bracket (bye slots left as None teams)."""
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

    async def _generate_social_games_first_round(
        self,
        tournament_id: int,
        participants: list[TournamentParticipant],
        courts_count: int,
        start_time: str,
        *,
        court_numbers: list[int] | None = None,
    ) -> None:
        """Generate only first round: level-based distribution.
        Players sorted by level (strongest first). Court 1 = strongest 4, last court = weakest 4.
        Within each court: 1 match, balanced pairs (0,3) vs (1,2) by strength."""
        n_courts = max(1, courts_count)
        numbers = court_numbers if court_numbers and len(court_numbers) == n_courts else list(range(1, n_courts + 1))
        # Sort by level descending (strongest first)
        sorted_parts = sorted(
            participants,
            key=lambda p: LEVEL_RANK.get(p.user.level if p.user else 'C', 4),
            reverse=True,
        )
        player_ids = [p.user_id for p in sorted_parts if p.user_id]
        if len(player_ids) < 4:
            return
        players_per_court = 4
        h, m, *_ = [int(x) for x in start_time.split(':')]
        total_min = h * 60 + m
        idx = 0
        for i in range(n_courts):
            group = player_ids[idx : idx + players_per_court]
            idx += players_per_court
            if len(group) < 4:
                break
            # Balanced pairs: (0,3) vs (1,2) — strongest+weakest vs middle
            t1 = (group[0], group[3])
            t2 = (group[1], group[2])
            t_h = (total_min // 60) % 24
            t_m = total_min % 60
            sched = f"{t_h:02d}:{t_m:02d}:00"
            self._db.add(TournamentMatch(
                tournament_id=tournament_id,
                court_id=None,
                court_number=numbers[i],
                round=1,
                match_number=i + 1,
                scheduled_time=sched,
                team1_player1_id=t1[0],
                team1_player2_id=t1[1],
                team2_player1_id=t2[0],
                team2_player2_id=t2[1],
                status=MatchStatus.scheduled,
            ))

    # ── Score submission ──────────────────────────────────────────────────────

    async def submit_score(
        self,
        match: TournamentMatch,
        submitter_id: int,
        score_team1: str,
        score_team2: str,
        winner_team: int,
        force_complete: bool = False,
    ) -> TournamentMatch:
        player_ids = {
            match.team1_player1_id,
            match.team1_player2_id,
            match.team2_player1_id,
            match.team2_player2_id,
        }
        if not force_complete and submitter_id not in player_ids:
            raise ValueError('You are not a participant of this match')
        if match.status == MatchStatus.completed:
            raise ValueError('Match already completed')

        if force_complete:
            match.score_team1 = score_team1
            match.score_team2 = score_team2
            match.winner_team = winner_team
            match.submitted_by_id = submitter_id
            match.status = MatchStatus.completed
            await self._update_leaderboard_stats(match)
            await self._maybe_complete_tournament(match.tournament_id)
        elif match.status == MatchStatus.scheduled:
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
                await self._maybe_complete_tournament(match.tournament_id)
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

    async def _maybe_complete_tournament(self, tournament_id: int) -> None:
        """Mark tournament as completed when all playable matches are completed."""
        remaining_result = await self._db.execute(
            select(func.count(TournamentMatch.id)).where(
                TournamentMatch.tournament_id == tournament_id,
                TournamentMatch.team1_player1_id.is_not(None),
                TournamentMatch.team1_player2_id.is_not(None),
                TournamentMatch.team2_player1_id.is_not(None),
                TournamentMatch.team2_player2_id.is_not(None),
                TournamentMatch.status != MatchStatus.completed,
            )
        )
        remaining = remaining_result.scalar_one()
        if remaining != 0:
            return

        tournament_result = await self._db.execute(
            select(Tournament).where(Tournament.id == tournament_id)
        )
        tournament = tournament_result.scalar_one_or_none()
        if tournament and tournament.status == TournamentStatus.active:
            tournament.status = TournamentStatus.completed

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

    async def get_match(self, match_id: int) -> TournamentMatch | None:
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
        """Compute leaderboard from completed matches with format-specific scoring."""
        # {user_id: {wins, losses, points, sets_won, sets_lost}}
        stats: dict[int, dict] = {}
        tournament_format = tournament.format
        format_settings = tournament.format_settings or {}

        def ensure(uid: int, user_obj) -> None:
            if uid not in stats:
                stats[uid] = {
                    'user': user_obj,
                    'wins': 0, 'losses': 0, 'points': 0,
                    'sets_won': 0, 'sets_lost': 0,
                }

        def parse_score_total(score: str | None) -> int:
            """Parse score like '6-4, 7-5' as total won games/points for one side."""
            if not score:
                return 0
            total = 0
            for part in [x.strip() for x in score.split(',')]:
                try:
                    left, _ = part.split('-', 1)
                    total += int(left)
                except (ValueError, TypeError):
                    continue
            return total

        def points_split(
            *,
            team1_units: int,
            team2_units: int,
            winner_team: int | None,
        ) -> tuple[int, int]:
            # Classic league scoring
            if tournament_format in {
                TournamentFormat.round_robin,
                TournamentFormat.doubles_matches,
                TournamentFormat.single_elimination,
                TournamentFormat.social_games,
            }:
                if winner_team == 1:
                    return 3, 0
                if winner_team == 2:
                    return 0, 3
                return 0, 0

            # Americano: normalize to configured points per match
            if tournament_format == TournamentFormat.americano:
                points_per_match = 24
                try:
                    points_per_match = int(format_settings.get('points_per_match', 24))
                except (TypeError, ValueError):
                    points_per_match = 24
                total = team1_units + team2_units
                if total <= 0:
                    if winner_team == 1:
                        return points_per_match, 0
                    if winner_team == 2:
                        return 0, points_per_match
                    return 0, 0
                p1 = round((team1_units / total) * points_per_match)
                p2 = points_per_match - p1
                return p1, p2

            # Mexicano / King of Court: raw points won in match
            return max(0, team1_units), max(0, team2_units)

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

            t1_units = parse_score_total(match.score_team1)
            t2_units = parse_score_total(match.score_team2)
            p1_points, p2_points = points_split(
                team1_units=t1_units,
                team2_units=t2_units,
                winner_team=match.winner_team,
            )

            winner_team = match.winner_team
            for p in t1:
                if p and p.id in stats:
                    if winner_team == 1:
                        stats[p.id]['wins'] += 1
                    else:
                        stats[p.id]['losses'] += 1
                    stats[p.id]['points'] += p1_points
                    stats[p.id]['sets_won'] += t1_units
                    stats[p.id]['sets_lost'] += t2_units
            for p in t2:
                if p and p.id in stats:
                    if winner_team == 2:
                        stats[p.id]['wins'] += 1
                    else:
                        stats[p.id]['losses'] += 1
                    stats[p.id]['points'] += p2_points
                    stats[p.id]['sets_won'] += t2_units
                    stats[p.id]['sets_lost'] += t1_units

        if tournament_format in {
            TournamentFormat.americano,
            TournamentFormat.mexicano,
            TournamentFormat.king_of_court,
        }:
            sort_key = lambda x: (-x['points'], -x['wins'], -(x['sets_won'] - x['sets_lost']))  # noqa: E731
        else:
            sort_key = lambda x: (-x['points'], -(x['sets_won'] - x['sets_lost']), -x['wins'])  # noqa: E731

        sorted_entries = sorted(
            stats.values(),
            key=sort_key,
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
                    photo_url=user.photo_url,
                    level=user.level,
                    rating=user.rating,
                ),
                partner=UserSnippet(
                    id=partner.id,
                    first_name=partner.first_name,
                    last_name=partner.last_name,
                    username=partner.username,
                    photo_url=partner.photo_url,
                    level=partner.level,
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

    def _normalize_format_settings(self, tournament_format: TournamentFormat, raw: dict) -> dict:
        settings = raw or {}

        def _int(key: str, default: int) -> int:
            try:
                return int(settings.get(key, default))
            except (TypeError, ValueError):
                return default

        participation_price_aed = _int('participation_price_aed', 0)

        if tournament_format == TournamentFormat.americano:
            return {
                'participation_price_aed': participation_price_aed,
                'points_per_match': _int('points_per_match', 24),
                'rounds': _int('rounds', 6),
                'match_duration_minutes': _int('match_duration_minutes', 20),
            }
        if tournament_format == TournamentFormat.mexicano:
            return {
                'participation_price_aed': participation_price_aed,
                'rounds': _int('rounds', 6),
                'round_duration_minutes': _int('round_duration_minutes', 15),
                'rest_between_rounds_minutes': _int('rest_between_rounds_minutes', 3),
            }
        if tournament_format == TournamentFormat.king_of_court:
            return {
                'participation_price_aed': participation_price_aed,
                'rounds': _int('rounds', 8),
                'round_duration_minutes': _int('round_duration_minutes', 10),
                'points_to_win_round': _int('points_to_win_round', 11),
            }
        if tournament_format == TournamentFormat.doubles_matches:
            return {
                'participation_price_aed': participation_price_aed,
                'match_duration_minutes': _int('match_duration_minutes', 90),
                'sets_to_win': _int('sets_to_win', 2),
            }
        if tournament_format in (TournamentFormat.round_robin, TournamentFormat.social_games):
            return {
                'participation_price_aed': participation_price_aed,
                'match_duration_minutes': _int('match_duration_minutes', 90),
                'sets_to_win': _int('sets_to_win', 2),
            }
        return {
            'participation_price_aed': participation_price_aed,
            'match_duration_minutes': _int('match_duration_minutes', 90),
        }
