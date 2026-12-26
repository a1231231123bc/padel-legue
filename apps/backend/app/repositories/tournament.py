import random
from collections import Counter
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.accounting.models import LateLeave
from app.domains.tournaments import level_groups
from app.domains.tournaments.formats import get_format
from app.domains.tournaments.formats._mixed import (
    GENDERS,
    is_mixed,
    mixed_pairs_random,
)
from app.domains.tournaments.level_groups import (
    MAX_GROUPS,
    MIN_GROUPS,
    GroupView,
    build_group,
    check_courts,
    check_group_size,
    generate_group_matches,
    group_by_no,
    groups_of,
    match_context,
    on_group_match_completed,
)
from app.i18n import tr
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
from app.schemas.tournament import LeaderboardEntry, LevelGroupInput, LineupMatchInput, UserSnippet
from app.services.attendance import confirmation_is_due
from app.services.rating import level_for_rating

# Formats that score players by raw games-won per match. Walkovers in
# these formats record a synthetic 0:target_games score so the
# leaderboard reflects the punishment.
_SOLO_PER_GAME_FORMATS = {
    TournamentFormat.americano,
    TournamentFormat.mexicano,
    TournamentFormat.king_of_court,
}

# Formats that build the next round when the current one ends.
_LADDER_FORMATS = {
    TournamentFormat.mexicano,
    TournamentFormat.king_of_court,
    TournamentFormat.escalera,
}

# Pairs stay the same all evening: only whole pairs can change places.
_FIXED_PAIR_FORMATS = {
    TournamentFormat.round_robin,
    TournamentFormat.escalera,
    TournamentFormat.doubles_matches,
}

# Results a moderator can correct in any round. A bracket is not here: its next
# match already has the players the old result put there.
# Nobody has to win a match here: players collect their games, and the pairs of
# the next rounds never depend on who won (Mexicano sorts players by games).
_DRAW_FORMATS = {TournamentFormat.americano, TournamentFormat.mexicano}
_CORRECTABLE_FORMATS = _LADDER_FORMATS | {
    TournamentFormat.round_robin,
    TournamentFormat.americano,
    TournamentFormat.doubles_matches,
}


def _court_numbers_for_start(tournament) -> list[int]:
    """Return court numbers for match distribution. Default [1,2,...,courts_count]."""
    nums = tournament.court_numbers
    n = max(1, tournament.courts_count)
    if nums and len(nums) == n and all(isinstance(x, int) and 1 <= x <= 99 for x in nums):
        return list(nums)
    return list(range(1, n + 1))


def _roster_label(user: User) -> str:
    """How a player is listed in the group announcement: «Анна · C 3.75»."""
    return f"{user.full_name} · {level_for_rating(user.rating)} {user.rating:.2f}"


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

        if (tournament.date, tournament.start_time) != (booking_date, start_time):
            # Answers were given for the old time: ask again.
            tournament.attendance_reported_at = None
            tournament.reminded_at = None
            for p in tournament.participants:
                p.attendance_requested_at = None
                p.attendance_confirmed_at = None

        tournament.title = title
        tournament.description = description
        tournament.format = format
        tournament.date = booking_date
        tournament.start_time = start_time
        tournament.venue_name = venue_name
        tournament.courts_count = courts_count
        tournament.min_level = min_level
        tournament.max_level = max_level
        if groups := groups_of(tournament):
            # Groups are changed only through ``set_setup``.
            normalized_settings[level_groups.SETTINGS_KEY] = groups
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

    async def get_for_update(self, tournament_id: int) -> Tournament | None:
        """Like ``get``, but nobody can join or change the tournament meanwhile."""
        if await self._lock_tournament(tournament_id) is None:
            return None
        return await self.get(tournament_id)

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
        """Name and rating of confirmed+invited participants, fresh from DB."""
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
        return [_roster_label(p.user) for p in participants if p.user]

    async def get_waitlisted_participant_names(self, tournament_id: int) -> list[str]:
        """Name and rating of waitlisted participants, ordered by waitlisted_at."""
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
        return [_roster_label(p.user) for p in participants if p.user]

    async def list_open(self) -> list[Tournament]:
        result = await self._db.execute(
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
        return list(result.scalars().all())

    async def list_all(self) -> list[Tournament]:
        result = await self._db.execute(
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
        return list(result.scalars().all())

    async def set_status(self, tournament: Tournament, status: TournamentStatus) -> Tournament:
        tournament.status = status
        await self._db.commit()
        await self._db.refresh(tournament)
        return tournament

    async def finish_after_current_round(self, tournament: Tournament) -> tuple[Tournament, int]:
        """End an active tournament once the round being played now is done.

        The current round is the first round that still has unfinished
        matches (or the last round, if every match is done); every level
        group has its own. Matches of
        later rounds are removed and ``format_settings.rounds`` is capped
        at the current round, so round-by-round formats stop building new
        rounds. If the current round is already complete, the tournament
        is completed right away.

        Returns the tournament and the round it ends on.
        Raises ``ValueError`` with a user-facing message when not allowed.
        """
        if tournament.status != TournamentStatus.active:
            raise ValueError('Завершить можно только идущий турнир')
        if tournament.format == TournamentFormat.single_elimination:
            raise ValueError('Турнир на выбывание нельзя завершить досрочно')
        if not tournament.matches:
            raise ValueError('В турнире ещё нет матчей')

        def _playable(m: TournamentMatch) -> bool:
            return None not in (
                m.team1_player1_id, m.team1_player2_id,
                m.team2_player1_id, m.team2_player2_id,
            )

        # Level groups play at their own pace: each one ends on its own round.
        current: dict[int | None, int] = {}
        for no in {m.group_no for m in tournament.matches}:
            rounds = [m.round for m in tournament.matches if m.group_no == no]
            unfinished = [
                m.round for m in tournament.matches
                if m.group_no == no and _playable(m) and m.status != MatchStatus.completed
            ]
            current[no] = min(unfinished, default=max(rounds))

        later = [m for m in tournament.matches if m.round > current[m.group_no]]
        if any(m.status != MatchStatus.scheduled or m.score_team1 for m in later):
            raise ValueError('В следующих раундах уже есть результаты, завершить после этого раунда нельзя')
        for m in later:
            tournament.matches.remove(m)  # delete-orphan cascade removes the row

        current_round = max(current.values())
        settings = dict(tournament.format_settings or {})
        settings['rounds'] = current_round
        if groups := groups_of(tournament):
            # For fixed pairs a group's ``rounds`` counts laps, nothing to cap.
            settings[level_groups.SETTINGS_KEY] = [
                {**g, 'rounds': current[g['no']]}
                if TournamentFormat(g['format']) in _LADDER_FORMATS and g['no'] in current else g
                for g in groups
            ]
        tournament.format_settings = settings

        if not any(_playable(m) and m.status != MatchStatus.completed for m in tournament.matches):
            tournament.status = TournamentStatus.completed
            tournament.completed_at = datetime.now(UTC)

        await self._db.commit()
        refreshed = await self.get(tournament.id)
        return refreshed or tournament, current_round

    async def finish_without_unplayed(self, tournament: Tournament) -> Tournament:
        """End an active game now: matches without a score are dropped.

        For a last round that was started but not played to the end. The table
        and ratings keep every match that has a result.
        Raises ``ValueError`` with a user-facing message when not allowed.
        """
        await self._lock_tournament(tournament.id)
        await self._db.refresh(tournament, ['status', 'format_settings', 'matches'])
        if tournament.status != TournamentStatus.active:
            raise ValueError('Завершить можно только идущий турнир')
        if tournament.format == TournamentFormat.single_elimination:
            raise ValueError('Турнир на выбывание нельзя завершить досрочно')
        played = [m for m in tournament.matches if m.status == MatchStatus.completed]
        if not played:
            raise ValueError('В игре ещё нет ни одного счёта, завершать нечего')
        if any(m.status == MatchStatus.pending_confirmation for m in tournament.matches):
            raise ValueError('Есть неподтверждённый счёт, сначала внесите его')

        for m in [m for m in tournament.matches if m.status != MatchStatus.completed]:
            tournament.matches.remove(m)  # delete-orphan cascade removes the row
        tournament.status = TournamentStatus.completed
        tournament.completed_at = datetime.now(UTC)
        tournament_id = tournament.id
        await self._db.commit()
        self._db.expire_all()
        return await self.get(tournament_id)  # type: ignore[return-value]

    async def add_round(
        self, tournament: Tournament, *, total: int, group_no: int | None = None
    ) -> Tournament:
        """Mexicano, King of Court, Escalera, Americano: play one round more.

        The format draws the round. When the last round still has matches to
        play, the round-by-round formats only get a longer plan and draw the
        new round after the last score. A finished game becomes active again.
        ``total`` is how many rounds the organizer expects to get, so a double
        tap does not add two rounds.
        Raises ``ValueError`` with a user-facing message when not allowed.
        """
        await self._lock_tournament(tournament.id)
        await self._db.refresh(tournament, ['status', 'format_settings', 'matches'])
        if tournament.status not in {TournamentStatus.active, TournamentStatus.completed}:
            raise ValueError('Добавить раунд можно только в начатую игру')
        groups = groups_of(tournament)
        group = group_by_no(tournament, group_no) if groups else None
        if groups and group is None:
            raise ValueError('Такой группы нет')
        view = GroupView(tournament, group) if group else tournament
        if view.format not in _LADDER_FORMATS | {TournamentFormat.americano}:
            raise ValueError('В этом формате добавить раунд нельзя')
        if self._is_overdue(tournament):
            raise ValueError('Игра закончилась слишком давно, раунд уже не добавить')
        if not view.matches:
            raise ValueError('В турнире ещё нет матчей')

        last = max(m.round for m in view.matches)
        draw_now = view.format == TournamentFormat.americano or all(
            m.status == MatchStatus.completed for m in view.matches if m.round == last
        )
        planned = 0 if draw_now else get_format(view.format).max_rounds(view)  # type: ignore[attr-defined]
        if total != max(last, planned) + 1:
            raise ValueError('Раунды уже изменились, откройте игру заново')

        settings = dict(tournament.format_settings or {})
        if group:
            group = {**group, 'rounds': total}
            settings[level_groups.SETTINGS_KEY] = [group if g['no'] == group['no'] else g for g in groups]
        else:
            settings['rounds'] = total
        tournament.format_settings = settings

        if draw_now:
            after = last
            if view.format in {TournamentFormat.king_of_court, TournamentFormat.escalera}:
                # Players move between courts, so the draw needs a round where
                # everyone played. «Завершить игру» may have left a partial one.
                per_round = Counter(m.round for m in view.matches)
                after = max(r for r, n in per_round.items() if n == max(per_round.values()))
            drawn = await level_groups.add_round(
                self._db, tournament=tournament, group=group, after=after, round_no=total,
                court_numbers=_court_numbers_for_start(tournament),
            )
            if not drawn:
                await self._db.rollback()
                raise ValueError('Не получилось составить пары для нового раунда')
            tournament.status = TournamentStatus.active
            tournament.completed_at = None

        tournament_id = tournament.id
        await self._db.commit()
        self._db.expire_all()
        return await self.get(tournament_id)  # type: ignore[return-value]

    async def repeat_round(
        self, tournament: Tournament, *, round_no: int, last_round: int, group_no: int | None = None
    ) -> Tournament:
        """Fixed pairs: play the matches of ``round_no`` once more as a new last round.

        A finished game becomes active again. ``last_round`` is the last round
        the organizer saw, so a double tap does not add two rounds.
        Raises ``ValueError`` with a user-facing message when not allowed.
        """
        await self._lock_tournament(tournament.id)
        await self._db.refresh(tournament, ['status', 'matches'])
        if tournament.status not in {TournamentStatus.active, TournamentStatus.completed}:
            raise ValueError('Добавить раунд можно только в начатую игру')
        if groups_of(tournament):
            group = group_by_no(tournament, group_no)
            fmt = TournamentFormat(group['format']) if group else None
        else:
            group_no, fmt = None, tournament.format
        if fmt != TournamentFormat.round_robin:
            raise ValueError('Добавить раунд можно только в круговой игре')
        if self._is_overdue(tournament):
            raise ValueError('Игра закончилась слишком давно, раунд уже не добавить')

        mine = [m for m in tournament.matches if m.group_no == group_no]
        source = [m for m in mine if m.round == round_no]
        if not source:
            raise ValueError('Такого раунда нет')
        if max(m.round for m in mine) != last_round:
            raise ValueError('Раунды уже изменились, откройте игру заново')

        for m in source:
            self._db.add(TournamentMatch(
                tournament_id=tournament.id,
                court_id=m.court_id,
                court_number=m.court_number,
                group_no=group_no,
                round=last_round + 1,
                match_number=m.match_number,
                scheduled_time=None,
                team1_player1_id=m.team1_player1_id,
                team1_player2_id=m.team1_player2_id,
                team2_player1_id=m.team2_player1_id,
                team2_player2_id=m.team2_player2_id,
                status=MatchStatus.scheduled,
            ))
        tournament.status = TournamentStatus.active
        tournament.completed_at = None
        tournament_id = tournament.id
        await self._db.commit()
        self._db.expire_all()
        return await self.get(tournament_id)  # type: ignore[return-value]

    async def set_lineup(
        self,
        tournament: Tournament,
        *,
        round_no: int,
        group_no: int | None,
        matches: list[LineupMatchInput],
        drop_score_ids: set[int],
    ) -> Tournament:
        """The organizer decides who plays whom, and on which court, in a round
        that is still being played.

        A result stays with its match while the same pairs play it, whatever the
        court. When the players change, the result is erased, but only if the
        organizer agreed to that (``drop_score_ids``).
        Raises ``ValueError`` with a user-facing message when not allowed.
        """
        await self._lock_tournament(tournament.id)
        await self._db.refresh(tournament, ['status', 'format_settings'])
        if tournament.status != TournamentStatus.active:
            raise ValueError('Менять пары можно только в идущей игре')
        if groups_of(tournament):
            group = group_by_no(tournament, group_no)
            fmt = TournamentFormat(group['format']) if group else None
        else:
            group_no, fmt = None, tournament.format
        if fmt not in _CORRECTABLE_FORMATS:
            raise ValueError('В этом формате пары менять нельзя')

        result = await self._db.execute(
            select(TournamentMatch)
            .where(TournamentMatch.tournament_id == tournament.id)
            .order_by(TournamentMatch.match_number)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        mine = [m for m in result.scalars() if m.group_no == group_no]
        current = {m.id: m for m in mine if m.round == round_no}
        wanted = {w.id: w for w in matches}
        if not current or len(wanted) != len(matches) or wanted.keys() != current.keys():
            raise ValueError('Раунды уже изменились, откройте игру заново')
        if all(m.status == MatchStatus.completed for m in current.values()):
            raise ValueError('Раунд уже сыгран, пары в нём не поменять')

        def _teams(m: TournamentMatch) -> list[tuple[int | None, int | None]]:
            return [(m.team1_player1_id, m.team1_player2_id), (m.team2_player1_id, m.team2_player2_id)]

        playing = [uid for w in matches for uid in (*w.team1, *w.team2)]
        if len(set(playing)) != len(playing):
            raise ValueError('Игрок не может играть в двух местах сразу')
        rows = await self._db.execute(
            select(TournamentParticipant.user_id, TournamentParticipant.group_no).where(
                TournamentParticipant.tournament_id == tournament.id,
                TournamentParticipant.status == ParticipantStatus.confirmed.value,
            )
        )
        allowed = {uid for uid, no in rows if group_no is None or no == group_no}
        allowed |= {uid for m in current.values() for team in _teams(m) for uid in team if uid}
        if not set(playing) <= allowed:
            raise ValueError('В раунде могут играть только участники этой игры и группы')
        if fmt in _FIXED_PAIR_FORMATS:
            pairs = {frozenset(team) for m in mine for team in _teams(m)}
            if any(frozenset(team) not in pairs for w in matches for team in (w.team1, w.team2)):
                raise ValueError('В этом формате пары постоянные, менять можно только соперников и корты')
        courts = [m.court_number for m in current.values()]
        if Counter(w.court_number for w in matches) != Counter(courts):
            raise ValueError('Каждый корт должен быть занят одним матчем')

        # The list of matches is shown by number: it follows the courts.
        number_on = {m.court_number: m.match_number for m in current.values()}
        for mid, m in current.items():
            w = wanted[mid]
            if None not in courts and len(number_on) == len(current):
                m.match_number = number_on[w.court_number]
            if {frozenset(t) for t in _teams(m)} != {frozenset(w.team1), frozenset(w.team2)}:
                if m.status != MatchStatus.scheduled:
                    if mid not in drop_score_ids:
                        raise ValueError('В одном из матчей уже появился счёт, откройте игру заново')
                    await self._revert_match_stats([m])
                    m.status = MatchStatus.scheduled
                    m.score_team1 = m.score_team2 = None
                    m.winner_team = m.submitted_by_id = None
                    m.is_walkover = False
                m.team1_player1_id, m.team1_player2_id = w.team1
                m.team2_player1_id, m.team2_player2_id = w.team2
            m.court_number = w.court_number

        tournament_id = tournament.id
        await self._db.commit()
        self._db.expire_all()
        return await self.get(tournament_id)  # type: ignore[return-value]

    @staticmethod
    def _is_overdue(tournament: Tournament) -> bool:
        """2h past the planned start: the scheduler closes such a game by itself."""
        try:
            start = datetime.fromisoformat(f"{tournament.date}T{tournament.start_time}".replace('Z', '+00:00'))
        except (ValueError, TypeError):
            return False
        if start.tzinfo is None:
            start = start.replace(tzinfo=UTC)
        return datetime.now(UTC) >= start + timedelta(hours=2)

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
        await self._db.execute(delete(LateLeave).where(LateLeave.tournament_id == tournament.id))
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

        if is_mixed(locked):
            # Mixed pairs: half the places for women, half for men; each
            # gender has its own wait list.
            gender = await self._user_gender(user_id)
            if gender not in GENDERS:
                raise ValueError(tr('Укажите пол в профиле: в этом турнире микс-пары'))
            per_gender = locked.max_participants // 2
            is_full = await self._confirmed_count_by_gender(tournament.id, gender) >= per_gender
        else:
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
            # Signing up when players are already being asked is the answer.
            if confirmation_is_due(locked):
                participant.attendance_confirmed_at = datetime.now(UTC)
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
        freed_gender = await self._user_gender(user_id) if is_mixed(locked) else None
        await self._unpair(tournament.id, user_id)
        await self._db.delete(participant)
        await self._db.flush()
        promoted = None
        if was_confirmed:
            promoted = await self._promote_next_waitlisted(tournament, gender=freed_gender)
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
        freed_gender = await self._user_gender(user_id) if is_mixed(locked) else None
        await self._unpair(tournament.id, user_id)
        await self._db.delete(participant)
        await self._db.flush()
        promoted = None
        if was_confirmed:
            promoted = await self._promote_next_waitlisted(tournament, gender=freed_gender)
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

        await self._unpair(tournament.id, old_user_id)
        participant.user_id = new_user.id
        participant.partner_id = None
        # Another player may be of another level: the organizer decides again.
        participant.group_no = None
        participant.seed = None
        # The new player has to answer for themselves.
        participant.pays_cash = False
        participant.attendance_requested_at = None
        participant.attendance_confirmed_at = None
        await self._db.commit()

    async def add_participant_manual(self, tournament: Tournament, user_id: int) -> TournamentParticipant:
        if tournament.status not in {TournamentStatus.draft, TournamentStatus.registration}:
            raise ValueError('Adding participants is allowed only before tournament start')

        locked = await self._lock_tournament(tournament.id)
        if locked is None:
            raise ValueError('Tournament not found')
        if await self._confirmed_count_fresh(tournament.id) >= locked.max_participants:
            raise ValueError(tr('В турнире нет свободных мест'))
        if is_mixed(locked):
            gender = await self._user_gender(user_id)
            if gender in GENDERS and (
                await self._confirmed_count_by_gender(tournament.id, gender) >= locked.max_participants // 2
            ):
                raise ValueError(tr('Места для этого пола заняты (микс-пары)'))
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

    async def _promote_next_waitlisted(
        self, tournament: Tournament, gender: str | None = None
    ) -> TournamentParticipant | None:
        """Find first waitlisted participant (by waitlisted_at) and set status to invited.

        ``gender`` (mixed pairs only): the freed place belongs to that
        gender, so only that gender's wait list moves up.
        """
        query = (
            select(TournamentParticipant)
            .options(selectinload(TournamentParticipant.user))
            .where(
                TournamentParticipant.tournament_id == tournament.id,
                TournamentParticipant.status == ParticipantStatus.waitlisted.value,
            )
        )
        if gender is not None:
            query = query.join(User, User.id == TournamentParticipant.user_id).where(User.gender == gender)
        result = await self._db.execute(
            query.order_by(TournamentParticipant.waitlisted_at.asc()).limit(1)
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
        if confirmation_is_due(tournament):
            participant.attendance_confirmed_at = datetime.now(UTC)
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
        freed_gender = await self._user_gender(user_id) if is_mixed(tournament) else None
        await self._unpair(tournament.id, user_id)
        await self._db.delete(participant)
        await self._db.flush()
        promoted = await self._promote_next_waitlisted(tournament, gender=freed_gender)
        await self._db.commit()
        return promoted

    # ── Start tournament ─────────────────────────────────────────────────────

    async def start(self, tournament: Tournament) -> Tournament:
        if tournament.status != TournamentStatus.registration:
            raise ValueError('Tournament must be in registration status to start')

        participants = [p for p in tournament.participants if p.status == ParticipantStatus.confirmed.value]
        if len(participants) < 4:
            raise ValueError(tr('Для старта нужно минимум 4 участника.'))

        groups = groups_of(tournament)
        if groups:
            check_courts(groups, tournament.courts_count)
            known = {g['no'] for g in groups}
            lost = [p for p in participants if p.group_no not in known]
            if lost:
                names = ', '.join(p.user.first_name for p in lost if p.user)
                raise ValueError(tr('Не распределены по группам: {names}', names=names))
            for group in groups:
                members = [p for p in participants if p.group_no == group['no']]
                check_group_size(group, len(members))
                await generate_group_matches(
                    self._db,
                    tournament=tournament,
                    group=group,
                    teams=await self._build_teams(
                        tournament, members, TournamentFormat(group['format']), label=group['name']
                    ),
                    participants=members,
                )
        else:
            teams = await self._build_teams(tournament, participants, tournament.format)
            await get_format(tournament.format).generate_matches(
                self._db,
                tournament=tournament,
                teams=teams,
                participants=participants,
                court_numbers=_court_numbers_for_start(tournament),
            )

        tournament.status = TournamentStatus.active
        await self._db.commit()
        return await self.get(tournament.id)  # type: ignore[return-value]

    async def _build_teams(
        self,
        tournament: Tournament,
        participants: list[TournamentParticipant],
        fmt: TournamentFormat,
        *,
        label: str | None = None,
    ) -> list[tuple[int, int]]:
        """Fixed teams for pair formats: pairs chosen by hand (or registered
        together) stay, everybody else is paired at random.

        Returns ``[]`` for formats that re-pair players every round. Raises
        ``ValueError`` when the players can't be paired; ``label`` is the
        level group's name for the message.
        """
        prefix = f'{label}: ' if label else ''
        mixed = is_mixed(tournament)
        women: list[TournamentParticipant] = []
        men: list[TournamentParticipant] = []
        if mixed:
            women = [p for p in participants if p.user is not None and p.user.gender == 'female']
            men = [p for p in participants if p.user is not None and p.user.gender == 'male']
            if len(women) + len(men) != len(participants):
                raise ValueError(prefix + tr('Микс-пары: не у всех участников указан пол'))
            if len(women) != len(men):
                raise ValueError(prefix + tr(
                    'Микс-пары: нужно поровну девушек и парней (сейчас {w} и {m}). '
                    'Выключите микс-пары или дождитесь участников',
                    w=len(women), m=len(men),
                ))

        if not get_format(fmt).needs_partners:
            for p in participants:
                p.partner_id = None  # left over from another format
            return []
        # Pair-based formats need an even player count; solo formats
        # (Americano, Mexicano, King of Court) can run with odd counts —
        # the leftover sits out the round and gets the average score.
        if len(participants) % 2 != 0:
            raise ValueError(tr('Для фикс-пар нужно чётное число игроков, сейчас {n}', n=len(participants)))

        by_id = {p.user_id: p for p in participants}
        teams: list[tuple[int, int]] = []
        paired: set[int] = set()
        for p in participants:
            partner = by_id.get(p.partner_id)
            if p.user_id in paired or partner is None or partner.partner_id != p.user_id:
                continue
            if mixed and p.user.gender == partner.user.gender:
                raise ValueError(prefix + tr(
                    'Микс-пары: {a} и {b} не могут играть вместе, нужны девушка и парень',
                    a=p.user.first_name, b=partner.user.first_name,
                ))
            teams.append((p.user_id, partner.user_id))
            paired |= {p.user_id, partner.user_id}

        if mixed:
            random_teams = mixed_pairs_random(
                [p.user_id for p in women if p.user_id not in paired],
                [p.user_id for p in men if p.user_id not in paired],
            )
        else:
            rest = [p.user_id for p in participants if p.user_id not in paired]
            random.shuffle(rest)
            random_teams = list(zip(rest[::2], rest[1::2], strict=True))
        for a, b in random_teams:
            by_id[a].partner_id = b
            by_id[b].partner_id = a
        await self._db.flush()
        return teams + random_teams

    # ── Setup before start ───────────────────────────────────────────────────

    async def _unpair(self, tournament_id: int, user_id: int) -> None:
        """Free the partner of a player who is leaving the tournament."""
        await self._db.execute(
            update(TournamentParticipant)
            .where(
                TournamentParticipant.tournament_id == tournament_id,
                TournamentParticipant.partner_id == user_id,
            )
            .values(partner_id=None)
        )

    async def set_setup(
        self,
        tournament: Tournament,
        *,
        groups: list[LevelGroupInput],
        pairs: list[tuple[int, int]],
    ) -> Tournament:
        """Save level groups and hand-picked pairs; replaces the previous setup.

        Players who are no longer in the tournament are ignored: somebody
        may leave while the organizer has the screen open.
        """
        await self._lock_tournament(tournament.id)
        await self._db.refresh(tournament)
        if tournament.status not in {TournamentStatus.draft, TournamentStatus.registration}:
            raise ValueError(tr('Группы и пары можно менять только до старта турнира'))

        stored: list[dict] = []
        group_of: dict[int, int] = {}
        if groups:
            if not MIN_GROUPS <= len(groups) <= MAX_GROUPS:
                raise ValueError(tr('Групп может быть от {a} до {b}', a=MIN_GROUPS, b=MAX_GROUPS))
            for no, g in enumerate(groups, start=1):
                stored.append(build_group(
                    no, name=g.name, fmt=g.format, court_numbers=g.court_numbers, rounds=g.rounds
                ))
                for uid in g.user_ids:
                    if uid in group_of:
                        raise ValueError(tr('Игрок не может быть в двух группах'))
                    group_of[uid] = no
            check_courts(stored, tournament.courts_count)

        partner_of: dict[int, int] = {}
        for a, b in pairs:
            if a == b or a in partner_of or b in partner_of:
                raise ValueError(tr('Игрок не может быть в двух парах'))
            if stored and group_of.get(a) != group_of.get(b):
                raise ValueError(tr('Пара должна быть из одной группы'))
            partner_of[a] = b
            partner_of[b] = a

        result = await self._db.execute(
            select(TournamentParticipant)
            .where(TournamentParticipant.tournament_id == tournament.id)
            .execution_options(populate_existing=True)
        )
        rows = result.scalars().all()
        present = {p.user_id for p in rows if p.status != ParticipantStatus.waitlisted.value}
        for p in rows:
            here = p.user_id in present
            partner = partner_of.get(p.user_id)
            p.group_no = group_of.get(p.user_id) if here else None
            p.partner_id = partner if here and partner in present else None

        settings = dict(tournament.format_settings or {})
        settings.pop(level_groups.SETTINGS_KEY, None)
        if stored:
            settings[level_groups.SETTINGS_KEY] = stored
        tournament.format_settings = settings
        tournament_id = tournament.id
        await self._db.commit()
        self._db.expire_all()  # partners were loaded before the change
        return await self.get(tournament_id)  # type: ignore[return-value]

    # ── Score submission ──────────────────────────────────────────────────────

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
        if match.status == MatchStatus.completed:
            raise ValueError("Match already completed")

        # Americano walkovers must encode a 0:target_games score so the
        # game-based leaderboard reflects the punishment.
        score1: str | None = None
        score2: str | None = None
        if match.tournament_id is not None:
            t = await self.get(match.tournament_id)
            played_by = match_context(t, match) if t else None
            if played_by and played_by.format in _SOLO_PER_GAME_FORMATS:
                target = int(played_by.format_settings.get("target_games", 21))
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
        winner_team: int | None,
        force_complete: bool = False,
        allow_correction: bool = False,
        redraw_next: bool = False,
    ) -> TournamentMatch:
        """Record a result. ``allow_correction`` lets a moderator overwrite a
        wrong one, whatever round it is from. ``winner_team=None`` is a draw.

        Rounds that are already drawn keep their pairs, even in formats that
        draw them from results. ``redraw_next`` draws the newest round again;
        that works until the first result of that round is in.
        """
        player_ids = {
            match.team1_player1_id,
            match.team1_player2_id,
            match.team2_player1_id,
            match.team2_player2_id,
        }
        if not force_complete and submitter_id not in player_ids:
            raise ValueError('You are not a participant of this match')
        if winner_team is None:
            tournament = await self.get(match.tournament_id)
            if tournament is None or match_context(tournament, match).format not in _DRAW_FORMATS:
                raise ValueError(tr('В этом формате ничьей не бывает, выберите победителя'))
        correction = match.status == MatchStatus.completed
        drawn_from = match
        still_active = True
        if correction:
            if not (force_complete and allow_correction):
                raise ValueError('Match already completed')
            tournament = await self.get(match.tournament_id)
            if tournament is None or match_context(tournament, match).format not in _CORRECTABLE_FORMATS:
                raise ValueError(tr('В этом формате результат нельзя исправить: по нему уже составлены следующие матчи'))
            still_active = tournament.status == TournamentStatus.active
            if redraw_next:
                drawn_from = await self._drop_newest_round(tournament, match)
            await self._revert_match_stats([match])
            match.is_walkover = False

        if force_complete:
            match.score_team1 = score_team1
            match.score_team2 = score_team2
            match.winner_team = winner_team
            match.submitted_by_id = submitter_id
            match.status = MatchStatus.completed
            await self._update_leaderboard_stats(match)
            if still_active:  # a finished game must not grow a new round
                await self._after_match_completed(drawn_from)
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

    async def _drop_newest_round(
        self, tournament: Tournament, match: TournamentMatch
    ) -> TournamentMatch:
        """Remove the group's newest round so that it can be drawn again.

        Returns a match of the round before it: the one the draw follows.
        """
        if (
            tournament.status != TournamentStatus.active
            or match_context(tournament, match).format not in _LADDER_FORMATS
        ):
            raise ValueError(tr('Раунд нельзя составить заново'))
        group = [m for m in tournament.matches if m.group_no == match.group_no]
        newest = max(m.round for m in group)
        dropped = [m for m in group if m.round == newest]
        if newest <= match.round:
            raise ValueError(tr('Раунд нельзя составить заново'))
        if any(m.status != MatchStatus.scheduled for m in dropped):
            raise ValueError(tr('В раунде {n} уже внесён счёт, составить его заново нельзя', n=newest))
        for m in dropped:
            tournament.matches.remove(m)
            await self._db.delete(m)
        await self._db.flush()
        return next(m for m in group if m.round == newest - 1)

    async def _after_match_completed(self, match: TournamentMatch) -> None:
        """Advance the bracket / mark the tournament finished.

        Asks the format strategy ``on_match_completed`` first — for
        bracket formats this generates the next round and (on the final)
        returns the champion's user-ids. For league formats the strategy
        is a no-op and we fall back to "all playable matches done →
        completed".
        """
        # Reload the tournament eagerly so we have ``format`` and the
        # full match list available.
        tournament = await self.get(match.tournament_id)
        if tournament is None:
            return

        champion_ids = None
        group = group_by_no(tournament, match.group_no)
        if group is not None:
            await on_group_match_completed(
                self._db, tournament=tournament, group=group, completed_match=match
            )
        else:
            strategy = get_format(tournament.format)
            champion_ids = await strategy.on_match_completed(
                self._db, tournament=tournament, completed_match=match
            )

        if champion_ids:
            tournament.champion_user_ids = list(champion_ids)
            tournament.status = TournamentStatus.completed
            tournament.completed_at = datetime.now(UTC)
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
            tournament.status = TournamentStatus.completed
            tournament.completed_at = datetime.now(UTC)

    async def _update_leaderboard_stats(self, match: TournamentMatch) -> None:
        """Update global rating, games_count and wins_count after a match completes."""
        from app.models.user import User
        from app.services.rating import apply_match_rating

        # Rating first: its K-factor depends on games played *before* this match.
        await apply_match_rating(self._db, match)

        t1 = [i for i in (match.team1_player1_id, match.team1_player2_id) if i]
        t2 = [i for i in (match.team2_player1_id, match.team2_player2_id) if i]
        # A draw is a game played that nobody won.
        winner_ids = {1: t1, 2: t2}.get(match.winner_team, [])

        for uid in t1 + t2:
            result = await self._db.execute(select(User).where(User.id == uid))
            user = result.scalar_one_or_none()
            if user:
                user.games_count += 1
                if uid in winner_ids:
                    user.wins_count += 1

    async def revert_player_stats(self, tournament: Tournament) -> None:
        """Undo ``_update_leaderboard_stats`` for every counted match. Does not commit."""
        await self._revert_match_stats(tournament.matches)

    async def _revert_match_stats(self, matches: list[TournamentMatch]) -> None:
        from app.models.user import User
        from app.services.rating import revert_match_rating

        games: Counter[int] = Counter()
        wins: Counter[int] = Counter()
        for m in matches:
            if m.status != MatchStatus.completed or m.is_walkover:
                continue  # never counted
            await revert_match_rating(self._db, m.id)
            t1 = [i for i in (m.team1_player1_id, m.team1_player2_id) if i]
            t2 = [i for i in (m.team2_player1_id, m.team2_player2_id) if i]
            games.update(t1 + t2)
            wins.update({1: t1, 2: t2}.get(m.winner_team, []))
        if not games:
            return
        for user in await self._db.scalars(select(User).where(User.id.in_(games))):
            user.games_count = max(0, user.games_count - games[user.id])
            user.wins_count = max(0, user.wins_count - wins[user.id])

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
        """Leaderboard; for a split tournament, each group's own table in turn."""
        groups = groups_of(tournament)
        if not groups:
            return self._leaderboard(tournament)
        entries: list[LeaderboardEntry] = []
        for group in groups:
            for entry in self._leaderboard(GroupView(tournament, group)):
                entry.group_no = group['no']
                entries.append(entry)
        return entries

    def _leaderboard(self, tournament: Tournament | GroupView) -> list[LeaderboardEntry]:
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
                t1_units, t2_units = 0, 0
                p1_points, p2_points = points_split(
                    team1_units=0, team2_units=0, winner_team=match.winner_team,
                )
            else:
                t1_units = parse_score_total(match.score_team1)
                t2_units = parse_score_total(match.score_team2)
                if tournament_format == TournamentFormat.king_of_court:
                    # KoC scoring: court value = (courts_count - court_no + 1),
                    # winner gets full, loser gets half.
                    courts = max(1, tournament.courts_count)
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
                    elif winner_team == 2:
                        stats[p.id]['losses'] += 1
                    stats[p.id]['points'] += p1_points
                    stats[p.id]['sets_won'] += t1_units
                    stats[p.id]['sets_lost'] += t2_units
            for p in t2:
                if p and p.id in stats:
                    if winner_team == 2:
                        stats[p.id]['wins'] += 1
                    elif winner_team == 1:
                        stats[p.id]['losses'] += 1
                    stats[p.id]['points'] += p2_points
                    stats[p.id]['sets_won'] += t2_units
                    stats[p.id]['sets_lost'] += t1_units

            # Track head-to-head wins (winners side vs losers side)
            winners, losers = {1: (t1, t2), 2: (t2, t1)}.get(winner_team, ([], []))
            for winner in winners:
                for loser in losers:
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
        """Delegate to the format strategy registry, then keep the settings
        shared by every format (mixed pairs, who enters scores, announcement)."""
        raw = raw or {}
        settings = get_format(tournament_format).normalize_settings(raw)
        if raw.get('mixed_pairs'):
            settings['mixed_pairs'] = True
        if raw.get('score_entry') in ('participants', 'organizer'):
            settings['score_entry'] = raw['score_entry']
        if raw.get('refund_deadline_hours') is not None:
            settings['refund_deadline_hours'] = int(raw['refund_deadline_hours'])
        if raw.get('ziina_account'):
            settings['ziina_account'] = int(raw['ziina_account'])
        for key in ('announcement_text', 'announcement_image', 'payment_link'):
            if raw.get(key):
                settings[key] = raw[key]
        return settings

    # ── Mixed pairs helpers ──────────────────────────────────────────────────

    async def _user_gender(self, user_id: int) -> str | None:
        result = await self._db.execute(select(User.gender).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def _confirmed_count_by_gender(self, tournament_id: int, gender: str) -> int:
        result = await self._db.execute(
            select(func.count(TournamentParticipant.id))
            .join(User, User.id == TournamentParticipant.user_id)
            .where(
                TournamentParticipant.tournament_id == tournament_id,
                TournamentParticipant.status.in_([
                    ParticipantStatus.confirmed.value,
                    ParticipantStatus.invited.value,
                ]),
                User.gender == gender,
            )
        )
        return int(result.scalar_one())

    async def fill_from_waitlist(self, tournament: Tournament) -> list[TournamentParticipant]:
        """Confirm waitlisted players into free slots, oldest first.

        Used when the organizer switches mixed pairs off before the start:
        the per-gender limit disappears and the people already waiting get
        the free places straight away.
        """
        if await self._lock_tournament(tournament.id) is None:
            raise ValueError('Tournament not found')
        free = tournament.max_participants - await self._confirmed_count_fresh(tournament.id)
        promoted: list[TournamentParticipant] = []
        if free > 0:
            result = await self._db.execute(
                select(TournamentParticipant)
                .options(selectinload(TournamentParticipant.user))
                .where(
                    TournamentParticipant.tournament_id == tournament.id,
                    TournamentParticipant.status == ParticipantStatus.waitlisted.value,
                )
                .order_by(TournamentParticipant.waitlisted_at.asc())
                .limit(free)
            )
            for p in result.scalars().all():
                p.status = ParticipantStatus.confirmed.value
                p.waitlisted_at = None
                promoted.append(p)
        await self._db.commit()
        return promoted
