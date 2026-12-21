import random
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.payments.services.refunds import (
    refund_participant_to_wallet,
    refund_tournament_to_wallets,
    refund_unseated_payments,
)
from app.domains.tournaments.formats import get_format
from app.domains.tournaments.score import normalize_score
from app.domains.tournaments.timeutil import is_overdue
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
from app.schemas.tournament import LeaderboardEntry, UserSnippet

# Formats that score players by raw games-won per match. Walkovers in
# these formats record a synthetic 0:target_games score so the
# leaderboard reflects the punishment.
_SOLO_PER_GAME_FORMATS = {
    TournamentFormat.americano,
    TournamentFormat.mexicano,
    TournamentFormat.king_of_court,
}


# A different winner changes who plays whom in the next round.
_DRAW_DEPENDS_ON_WINNER = {
    TournamentFormat.single_elimination,
    TournamentFormat.king_of_court,
    TournamentFormat.escalera,
    TournamentFormat.social_games,
}
# The next round is seeded by points, so any score change matters.
_DRAW_DEPENDS_ON_POINTS = {TournamentFormat.mexicano}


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
        league_id: int | None = None,
        season_id: int | None = None,
        division_id: int | None = None,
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
            league_id=league_id,
            season_id=season_id,
            division_id=division_id,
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

    async def get(self, tournament_id: int, *, fresh: bool = True) -> Tournament | None:
        """Load a tournament with participants and matches.

        The session keeps objects after a commit (``expire_on_commit=False``),
        so by default rows and collections already in it are re-read —
        otherwise a response built right after a roster change or a new
        round would show the state from before it.
        """
        stmt = (
            select(Tournament)
            .options(*self._load_opts())
            .where(Tournament.id == tournament_id)
        )
        if fresh:
            stmt = stmt.execution_options(populate_existing=True)
        result = await self._db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_code(self, code: str) -> Tournament | None:
        result = await self._db.execute(
            select(Tournament)
            .options(*self._load_opts())
            .where(Tournament.entry_code == code)
            .execution_options(populate_existing=True)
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

    async def list_open(self, league_id: int | None = None) -> list[Tournament]:
        stmt = (
            select(Tournament)
            .options(
                selectinload(Tournament.organizer),
                selectinload(Tournament.participants).selectinload(TournamentParticipant.user),
                selectinload(Tournament.participants).selectinload(TournamentParticipant.partner),
                # ``_to_response`` reads ``t.matches`` to populate the
                # frontend's "Матчи" tab — eager-load to avoid lazy IO.
                selectinload(Tournament.matches),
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
        if league_id is not None:
            stmt = stmt.where(Tournament.league_id == league_id)
        result = await self._db.execute(stmt)
        return list(result.scalars().all())

    async def list_all(self, league_id: int | None = None) -> list[Tournament]:
        stmt = (
            select(Tournament)
            .options(
                selectinload(Tournament.organizer),
                selectinload(Tournament.participants).selectinload(TournamentParticipant.user),
                selectinload(Tournament.participants).selectinload(TournamentParticipant.partner),
                # ``_to_response`` reads ``t.matches`` for the matches tab.
                selectinload(Tournament.matches),
            )
            .order_by(Tournament.date.desc())
        )
        if league_id is not None:
            stmt = stmt.where(Tournament.league_id == league_id)
        result = await self._db.execute(stmt)
        return list(result.scalars().all())

    async def set_status(self, tournament: Tournament, status: TournamentStatus) -> Tournament:
        tournament.status = status
        await self._db.commit()
        await self._db.refresh(tournament)
        return tournament

    async def cancel(self, tournament: Tournament) -> tuple[Tournament, int]:
        """Cancel a tournament and refund every paid entry to the wallets,
        atomically. Returns the tournament and the number of refunds."""
        locked = await self._lock_tournament(tournament.id)
        if locked is None:
            raise ValueError('Tournament not found')
        if locked.status in (TournamentStatus.completed, TournamentStatus.cancelled):
            raise ValueError('Tournament cannot be cancelled')
        locked.status = TournamentStatus.cancelled
        refunded = await refund_tournament_to_wallets(self._db, locked.id)
        await self._db.commit()
        return await self.get(locked.id), refunded  # type: ignore[return-value]

    async def complete(self, tournament: Tournament) -> Tournament:
        """Finish a tournament: status, completion time and champions."""
        self._mark_completed(tournament)
        await self._db.commit()
        return await self.get(tournament.id, fresh=True)  # type: ignore[return-value]

    def _mark_completed(self, tournament: Tournament, champion_ids: list[int] | None = None) -> None:
        tournament.status = TournamentStatus.completed
        if tournament.completed_at is None:
            tournament.completed_at = datetime.now(UTC)
        if champion_ids:
            tournament.champion_user_ids = list(champion_ids)
        elif not tournament.champion_user_ids:
            tournament.champion_user_ids = self._champions_from_leaderboard(tournament)

    def _champions_from_leaderboard(self, tournament: Tournament) -> list[int] | None:
        """Winner(s) of a table-based format: the leader and, for fixed
        pairs, their partner. Knock-out brackets get their champion from the
        final instead, so an unfinished bracket has none."""
        if tournament.format == TournamentFormat.single_elimination:
            return None
        leaderboard = self.compute_leaderboard(tournament)
        if not leaderboard:
            return None
        top = leaderboard[0]
        ids = [top.user.id]
        if get_format(tournament.format).needs_partners and top.partner is not None:
            ids.append(top.partner.id)
        return ids

    async def maybe_auto_complete_if_overdue(self, tournament: Tournament) -> bool:
        """Close an active tournament that started long ago. True if updated."""
        if tournament.status != TournamentStatus.active:
            return False
        if not is_overdue(tournament.date, tournament.start_time):
            return False
        self._mark_completed(tournament)
        await self._db.commit()
        await self._db.refresh(tournament)
        return True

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
            select(Tournament)
            .where(Tournament.id == tournament_id)
            .with_for_update()
            # The row is usually already in the session; re-read it so the
            # status checks below see what the previous lock holder wrote.
            .execution_options(populate_existing=True)
        )
        return result.scalar_one_or_none()

    async def _lock_match(self, match_id: int) -> TournamentMatch | None:
        result = await self._db.execute(
            select(TournamentMatch)
            .where(TournamentMatch.id == match_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return result.scalar_one_or_none()

    async def _refund_if_not_started(
        self, tournament: Tournament, user_id: int, description: str
    ) -> None:
        """Give the entry fee back to the wallet when a seat is released
        before the tournament starts. Same transaction as the roster change."""
        if tournament.status in (TournamentStatus.draft, TournamentStatus.registration):
            await refund_participant_to_wallet(
                self._db,
                tournament_id=tournament.id,
                user_id=user_id,
                description=description,
            )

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
        if locked.status not in {TournamentStatus.draft, TournamentStatus.registration}:
            raise ValueError('Leaving is allowed only before tournament start')

        participant = await self._find_participant_fresh(tournament.id, user_id)
        if not participant:
            raise ValueError('You are not registered in this tournament')
        was_confirmed = participant.status in (ParticipantStatus.confirmed.value, ParticipantStatus.invited.value)
        await self._db.delete(participant)
        await self._db.flush()
        await self._refund_if_not_started(
            locked, user_id, f'Возврат за выход из турнира «{locked.title}»'
        )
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
        await self._refund_if_not_started(
            locked, user_id, f'Возврат: организатор снял вас с турнира «{locked.title}»'
        )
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
        locked = await self._lock_tournament(tournament.id)
        if locked is None:
            raise ValueError('Tournament not found')
        participant = await self._find_participant_fresh(tournament.id, old_user_id)
        if not participant:
            raise ValueError('Participant not found')
        if await self._find_participant_fresh(tournament.id, new_user.id) is not None:
            raise ValueError('Replacement user is already in tournament')

        # The partner (fixed-pair formats) must not keep pointing at the
        # player who is gone.
        if participant.partner_id is not None:
            partner_row = await self._find_participant_fresh(tournament.id, participant.partner_id)
            if partner_row is not None and partner_row.partner_id == old_user_id:
                partner_row.partner_id = None
        participant.user_id = new_user.id
        participant.partner_id = None
        participant.seed = None
        participant.pay_dm_message_id = None
        await self._db.flush()
        await self._refund_if_not_started(
            locked, old_user_id, f'Возврат: вас заменили в турнире «{locked.title}»'
        )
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
        await refund_participant_to_wallet(
            self._db,
            tournament_id=tournament.id,
            user_id=user_id,
            description='Возврат: вы отказались от места в турнире',
        )
        promoted = await self._promote_next_waitlisted(tournament)
        await self._db.commit()
        return promoted

    # ── Start tournament ─────────────────────────────────────────────────────

    async def start(self, tournament: Tournament) -> Tournament:
        # Two organisers (or a double tap) must not both generate the draw:
        # take the row lock, then re-check the status on fresh data.
        locked = await self._lock_tournament(tournament.id)
        if locked is None or locked.status != TournamentStatus.registration:
            raise ValueError('Tournament must be in registration status to start')
        tournament = await self.get(tournament.id, fresh=True)  # type: ignore[assignment]

        participants = [p for p in tournament.participants if p.status == ParticipantStatus.confirmed.value]
        if len(participants) < 4:
            raise ValueError('Need at least 4 participants to start')

        strategy = get_format(tournament.format)
        # Pair-based formats need an even player count; solo formats
        # (Americano, Mexicano, King of Court) can run with odd counts —
        # the leftover sits out the round and gets the average score.
        if strategy.needs_partners and len(participants) % 2 != 0:
            raise ValueError('Need even number of participants')

        teams: list[tuple[int, int]] = []
        if strategy.needs_partners:
            # If every confirmed participant already has a partner_id
            # (e.g. Escalera registered as pairs), honour those pairs.
            # Otherwise (Single Elimination's "register solo, get paired
            # randomly at start" flow) assign random pairs.
            all_partnered = all(p.partner_id is not None for p in participants)
            if not all_partnered:
                shuffled = participants.copy()
                random.shuffle(shuffled)
                for i in range(0, len(shuffled) - 1, 2):
                    shuffled[i].partner_id = shuffled[i + 1].user_id
                    shuffled[i + 1].partner_id = shuffled[i].user_id

                await self._db.flush()

            # Build teams: list of (player1_id, player2_id)
            seen: set[int] = set()
            for p in participants:
                if p.user_id not in seen and p.partner_id is not None:
                    teams.append((p.user_id, p.partner_id))
                    seen.add(p.user_id)
                    seen.add(p.partner_id)

        court_numbers = _court_numbers_for_start(tournament)
        await strategy.generate_matches(
            self._db,
            tournament=tournament,
            teams=teams,
            participants=participants,
            court_numbers=court_numbers,
        )

        # Whoever paid but holds no confirmed seat (waiting list, an invite
        # that was never accepted) gets the money back now.
        await refund_unseated_payments(
            self._db,
            tournament_id=tournament.id,
            seated_user_ids={p.user_id for p in participants},
        )

        tournament.status = TournamentStatus.active
        await self._db.commit()
        return await self.get(tournament.id, fresh=True)  # type: ignore[return-value]

    # ── Score submission ──────────────────────────────────────────────────────

    async def _lock_for_result(self, match: TournamentMatch) -> tuple[Tournament, TournamentMatch]:
        """Serialise everything that records a result in one tournament.

        Locks the tournament row first (the next round is generated from the
        whole round, so two matches finishing at once must not both do it),
        then the match row, and returns fresh copies of both.
        """
        if await self._lock_tournament(match.tournament_id) is None:
            raise ValueError('Tournament not found')
        locked_match = await self._lock_match(match.id)
        if locked_match is None:
            raise ValueError('Match not found')
        tournament = await self.get(match.tournament_id, fresh=True)
        if tournament is None:
            raise ValueError('Tournament not found')
        return tournament, locked_match

    @staticmethod
    def _require_full_match(match: TournamentMatch) -> None:
        if not all((
            match.team1_player1_id, match.team1_player2_id,
            match.team2_player1_id, match.team2_player2_id,
        )):
            raise ValueError('В матче пока нет обеих команд')

    async def walkover(
        self, match: TournamentMatch, *, winner_team: int, submitter_id: int
    ) -> TournamentMatch:
        """Award the match to ``winner_team`` because the other side didn't show up.

        Sets ``is_walkover=True`` and immediately completes — no waiting for
        the second submission. Caller must enforce that submitter is allowed
        to call this (organizer or admin).

        For Americano the no-show team takes a 0:target_games loss per the
        rules doc — the score is written so leaderboard's per-game points
        reflect the loss. For other formats walkovers carry no score
        (sets_won / sets_lost unaffected).
        """
        if winner_team not in (1, 2):
            raise ValueError("winner_team must be 1 or 2")
        tournament, match = await self._lock_for_result(match)
        if tournament.status != TournamentStatus.active:
            raise ValueError('Результаты можно вносить только в идущем турнире')
        if match.status == MatchStatus.completed:
            raise ValueError("Match already completed")
        self._require_full_match(match)

        # Americano walkovers must encode a 0:target_games score so the
        # game-based leaderboard reflects the punishment.
        score1: str | None = None
        score2: str | None = None
        if tournament.format in _SOLO_PER_GAME_FORMATS:
            target = int((tournament.format_settings or {}).get("target_games", 21))
            if winner_team == 1:
                score1, score2 = f"{target}-0", f"0-{target}"
            else:
                score1, score2 = f"0-{target}", f"{target}-0"

        match.score_team1 = score1
        match.score_team2 = score2
        match.winner_team = winner_team
        match.submitted_by_id = submitter_id
        match.status = MatchStatus.completed
        match.is_walkover = True

        # Walkovers don't update player W/L stats but DO advance the bracket.
        await self._after_match_completed(match)
        await self._db.commit()
        await self._db.refresh(match)
        return match

    async def submit_score(
        self,
        match: TournamentMatch,
        submitter_id: int,
        score_team1: str,
        score_team2: str,
        winner_team: int,
        force_complete: bool = False,
    ) -> TournamentMatch:
        tournament, match = await self._lock_for_result(match)
        if tournament.status != TournamentStatus.active:
            raise ValueError('Результаты можно вносить только в идущем турнире')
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
        self._require_full_match(match)
        score_team1, score_team2 = normalize_score(
            score_team1, score_team2, winner_team,
            per_game=tournament.format in _SOLO_PER_GAME_FORMATS,
        )

        if force_complete:
            match.score_team1 = score_team1
            match.score_team2 = score_team2
            match.winner_team = winner_team
            match.submitted_by_id = submitter_id
            match.status = MatchStatus.completed
            match.is_walkover = False
            await self._update_leaderboard_stats(match)
            await self._after_match_completed(match)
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
                await self._after_match_completed(match)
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

    # ── Correcting / erasing a recorded result ───────────────────────────────

    async def _drop_later_rounds(self, tournament: Tournament, after_round: int) -> None:
        """Remove rounds generated from a result that is being changed.

        Allowed only while nobody has played in them; otherwise the caller
        gets a ``ValueError`` and nothing changes.
        """
        later = [m for m in tournament.matches if m.round > after_round]
        if not later:
            return
        if any(
            m.status != MatchStatus.scheduled and not self._is_bye(m)
            for m in later
        ):
            raise ValueError(
                'Следующий раунд уже сыгран по этому результату — изменить победителя нельзя'
            )
        for m in later:
            await self._db.delete(m)
        await self._db.flush()

    @staticmethod
    def _is_bye(match: TournamentMatch) -> bool:
        return not all((
            match.team1_player1_id, match.team1_player2_id,
            match.team2_player1_id, match.team2_player2_id,
        ))

    async def _undo_result_effects(self, match: TournamentMatch) -> None:
        """Take back what a completed match gave the players: the global
        rating change and the games / wins counters."""
        from app.services.rating import revert_match_rating

        if match.status != MatchStatus.completed or match.is_walkover:
            return
        await revert_match_rating(self._db, match.id)
        t1 = [i for i in (match.team1_player1_id, match.team1_player2_id) if i]
        t2 = [i for i in (match.team2_player1_id, match.team2_player2_id) if i]
        winners = t1 if match.winner_team == 1 else t2
        users = (
            await self._db.execute(select(User).where(User.id.in_(t1 + t2)).with_for_update())
        ).scalars().all()
        for user in users:
            user.games_count = max(0, user.games_count - 1)
            if user.id in winners:
                user.wins_count = max(0, user.wins_count - 1)

    async def correct_score(
        self,
        match: TournamentMatch,
        *,
        submitter_id: int,
        score_team1: str,
        score_team2: str,
        winner_team: int,
    ) -> TournamentMatch:
        """Replace the result of an already completed match (typo fix).

        Rating and counters of the old result are reverted and the new one
        applied. If the winner changes in a format where the next round was
        built from this result, that round is rebuilt — unless somebody has
        already played in it.
        """
        tournament, match = await self._lock_for_result(match)
        if tournament.status not in (TournamentStatus.active, TournamentStatus.completed):
            raise ValueError('Результат можно исправить только в идущем или завершённом турнире')
        if match.status != MatchStatus.completed:
            raise ValueError('У матча ещё нет результата')
        self._require_full_match(match)
        score_team1, score_team2 = normalize_score(
            score_team1, score_team2, winner_team,
            per_game=tournament.format in _SOLO_PER_GAME_FORMATS,
        )

        rebuilds_draw = tournament.format in _DRAW_DEPENDS_ON_WINNER or (
            tournament.format in _DRAW_DEPENDS_ON_POINTS
        )
        result_changed = (
            match.winner_team != winner_team
            or (tournament.format in _DRAW_DEPENDS_ON_POINTS and match.score_team1 != score_team1)
        )
        if rebuilds_draw and result_changed:
            await self._drop_later_rounds(tournament, match.round)

        await self._undo_result_effects(match)
        match.score_team1 = score_team1
        match.score_team2 = score_team2
        match.winner_team = winner_team
        match.submitted_by_id = submitter_id
        match.is_walkover = False
        await self._db.flush()
        await self._update_leaderboard_stats(match)

        tournament = await self.get(tournament.id, fresh=True)  # type: ignore[assignment]
        was_completed = tournament.status == TournamentStatus.completed
        if was_completed:
            # Let the format decide again whether this result ends the tournament.
            tournament.status = TournamentStatus.active
            tournament.champion_user_ids = None
        await self._after_match_completed(match)
        if was_completed and tournament.status != TournamentStatus.completed and not any(
            m.status != MatchStatus.completed for m in tournament.matches if not self._is_bye(m)
        ):
            self._mark_completed(tournament)
        await self._db.commit()
        await self._db.refresh(match)
        return match

    async def reset_match(self, match: TournamentMatch) -> TournamentMatch:
        """Erase a recorded result so the match can be played / entered again."""
        tournament, match = await self._lock_for_result(match)
        if match.status == MatchStatus.scheduled:
            return match
        self._require_full_match(match)
        if tournament.format in _DRAW_DEPENDS_ON_WINNER or tournament.format in _DRAW_DEPENDS_ON_POINTS:
            await self._drop_later_rounds(tournament, match.round)

        await self._undo_result_effects(match)
        match.status = MatchStatus.scheduled
        match.score_team1 = None
        match.score_team2 = None
        match.winner_team = None
        match.submitted_by_id = None
        match.is_walkover = False
        if tournament.status == TournamentStatus.completed:
            tournament.status = TournamentStatus.active
            tournament.champion_user_ids = None
            tournament.completed_at = None
        await self._db.commit()
        await self._db.refresh(match)
        return match

    async def _after_match_completed(self, match: TournamentMatch) -> None:
        """Advance the bracket / mark the tournament finished.

        Asks the format strategy ``on_match_completed`` first — for
        bracket formats this generates the next round and (on the final)
        returns the champion's user-ids. For league formats the strategy
        is a no-op and we fall back to "all playable matches done →
        completed", with the leaderboard leader as the champion.
        """
        await self._db.flush()
        tournament = await self.get(match.tournament_id, fresh=True)
        if tournament is None:
            return

        strategy = get_format(tournament.format)
        champion_ids = await strategy.on_match_completed(
            self._db, tournament=tournament, completed_match=match
        )

        if champion_ids:
            tournament.champion_user_ids = None
            self._mark_completed(tournament, list(champion_ids))
            return

        # League fallback: completed iff every fully-staffed match is done.
        remaining_result = await self._db.execute(
            select(func.count(TournamentMatch.id)).where(
                TournamentMatch.tournament_id == match.tournament_id,
                TournamentMatch.team1_player1_id.is_not(None),
                TournamentMatch.team1_player2_id.is_not(None),
                TournamentMatch.team2_player1_id.is_not(None),
                TournamentMatch.team2_player2_id.is_not(None),
                TournamentMatch.status != MatchStatus.completed,
            )
        )
        if remaining_result.scalar_one() == 0 and tournament.status == TournamentStatus.active:
            tournament.champion_user_ids = None
            self._mark_completed(tournament)

    async def _update_leaderboard_stats(self, match: TournamentMatch) -> None:
        """Update global rating, games_count and wins_count after a match completes."""
        from app.models.user import User
        from app.services.rating import apply_match_rating

        # Rating first: its K-factor depends on games played *before* this match.
        await apply_match_rating(self._db, match)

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

            # Americano / Mexicano / King of Court: raw games won in the
            # match — "your team scored 21 games → you get 21 points".
            return max(0, team1_units), max(0, team2_units)

        # King of Court: the ladder is as tall as the courts actually played
        # on (6 players on 2 booked courts fill only one).
        koc_courts = max(
            (m.court_number or 1 for m in tournament.matches), default=max(1, tournament.courts_count)
        )

        # Head-to-head: pid → other_pid → wins-against-other for tie-break
        h2h: dict[int, dict[int, int]] = {}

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

            # Walkovers count for win/loss but contribute zero set-difference
            # for most formats. For per-game formats (Americano / Mexicano /
            # King of Court) the rules say the no-show team takes a 0:target
            # loss, so we honour the synthetic score ``walkover()`` wrote.
            if match.is_walkover and tournament_format not in _SOLO_PER_GAME_FORMATS:
                t1_units, t2_units, p1_points, p2_points = 0, 0, 0, 0
            else:
                t1_units = parse_score_total(match.score_team1)
                t2_units = parse_score_total(match.score_team2)
                if tournament_format == TournamentFormat.king_of_court:
                    # KoC scoring: court value = (courts_count - court_no + 1),
                    # winner gets full, loser gets half.
                    courts = koc_courts
                    court_no = match.court_number or courts
                    court_value = max(1, courts - court_no + 1)
                    if match.winner_team == 1:
                        p1_points, p2_points = court_value, court_value / 2
                    elif match.winner_team == 2:
                        p1_points, p2_points = court_value / 2, court_value
                    else:
                        p1_points, p2_points = court_value / 2, court_value / 2
                elif tournament_format == TournamentFormat.escalera:
                    # Escalera per-match points are accumulated below in a
                    # second pass — final court value + total wins. Skip
                    # adding per-match points here.
                    p1_points, p2_points = 0, 0
                else:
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

            # Track head-to-head wins (winners side vs losers side)
            for winner in (t1 if winner_team == 1 else t2):
                for loser in (t2 if winner_team == 1 else t1):
                    if winner and loser:
                        h2h.setdefault(winner.id, {}).setdefault(loser.id, 0)
                        h2h[winner.id][loser.id] += 1

        # Escalera scoring: each player gets (final-round court value)
        # + (total matches their team won). Pairs are fixed so partners
        # earn identical points.
        if tournament_format == TournamentFormat.escalera:
            courts = max(1, tournament.courts_count)
            # Find each player's court in the final completed round.
            completed_matches = [
                m for m in tournament.matches if m.status == MatchStatus.completed
            ]
            if completed_matches:
                final_round = max(m.round for m in completed_matches)
                final_court_for: dict[int, int] = {}
                for m in completed_matches:
                    if m.round != final_round:
                        continue
                    for p in (
                        m.team1_player1, m.team1_player2,
                        m.team2_player1, m.team2_player2,
                    ):
                        if p:
                            final_court_for[p.id] = m.court_number or courts
                for uid, court_no in final_court_for.items():
                    if uid not in stats:
                        continue
                    court_value = max(1, courts - court_no + 1)
                    stats[uid]['points'] += court_value
                # +1 per match won (wins already counted during the cycle)
                for entry in stats.values():
                    entry['points'] += entry['wins']

        # Bye-averaging: when N is not a multiple of 4, some players sit
        # out each round; for game-counted formats (Americano / Mexicano)
        # credit them the round's average score so they're not punished
        # for the rotation. KoC is court-value-based, not game-counted —
        # there's no meaningful "average court value" to credit, so byes
        # in KoC simply earn zero for the round.
        if tournament_format in {TournamentFormat.americano, TournamentFormat.mexicano}:
            confirmed_uids: dict[int, object] = {
                p.user_id: p.user for p in tournament.participants
                if p.status == ParticipantStatus.confirmed.value and p.user is not None
            }

            per_round: dict[int, dict] = {}
            for match in tournament.matches:
                if match.status != MatchStatus.completed:
                    continue
                bucket = per_round.setdefault(match.round, {"players": set(), "points_total": 0, "averaged": 0})
                # Whether playing or walkover'd, anyone slated for the
                # match is considered to have participated in the round
                # — they're NOT a bye.
                for p in (
                    match.team1_player1, match.team1_player2,
                    match.team2_player1, match.team2_player2,
                ):
                    if p:
                        bucket["players"].add(p.id)
                # Walkovers don't contribute to the round's averaging
                # base — only real matches do.
                if not match.is_walkover:
                    t1_units = parse_score_total(match.score_team1)
                    t2_units = parse_score_total(match.score_team2)
                    for p, units in (
                        (match.team1_player1, t1_units),
                        (match.team1_player2, t1_units),
                        (match.team2_player1, t2_units),
                        (match.team2_player2, t2_units),
                    ):
                        if p:
                            bucket["points_total"] += units
                            bucket["averaged"] += 1

            for r_data in per_round.values():
                played: set[int] = r_data["players"]
                if not played or r_data["averaged"] == 0:
                    continue
                avg = r_data["points_total"] / r_data["averaged"]
                bye_uids = [uid for uid in confirmed_uids if uid not in played]
                for uid in bye_uids:
                    ensure(uid, confirmed_uids[uid])
                    stats[uid]['points'] += round(avg)

        from functools import cmp_to_key

        def _primary(a: dict) -> tuple:
            if tournament_format in {
                TournamentFormat.americano,
                TournamentFormat.mexicano,
                TournamentFormat.king_of_court,
                TournamentFormat.escalera,
            }:
                return (-a['points'], -a['wins'], -(a['sets_won'] - a['sets_lost']))
            return (-a['points'], -(a['sets_won'] - a['sets_lost']), -a['wins'])

        def _cmp(a: dict, b: dict) -> int:
            pa, pb = _primary(a), _primary(b)
            if pa != pb:
                return -1 if pa < pb else 1
            # H2H tie-break between exactly these two players
            a_id = a['user'].id
            b_id = b['user'].id
            a_beat_b = h2h.get(a_id, {}).get(b_id, 0)
            b_beat_a = h2h.get(b_id, {}).get(a_id, 0)
            if a_beat_b != b_beat_a:
                return -1 if a_beat_b > b_beat_a else 1
            return 0

        sorted_entries = sorted(stats.values(), key=cmp_to_key(_cmp))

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
        """Delegate to the format strategy registry."""
        return get_format(tournament_format).normalize_settings(raw or {})
