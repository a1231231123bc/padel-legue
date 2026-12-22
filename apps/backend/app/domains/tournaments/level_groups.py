"""Level groups: one tournament split into groups that never meet.

The organizer splits confirmed players into groups before the start (for
example D and C players). Each group has its own courts, format, rounds and
leaderboard; the sign-up stays common.

Storage:
  * ``format_settings.level_groups`` — list of
    ``{"no", "name", "format", "court_numbers", "rounds"}``;
  * ``tournament_participants.group_no`` / ``tournament_matches.group_no``.

Format strategies know nothing about groups. Each one gets a
:class:`GroupView`, which looks like a tournament that holds only the
group's players, courts and matches. Inside a view courts are numbered
1..N (ladder formats use the number as a rank); real court numbers are put
back when the generated matches are saved.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tournaments.formats import get_format
from app.domains.tournaments.formats._scheduler import fmt_clock, parse_start_minutes
from app.i18n import tr
from app.models.tournament import (
    MatchStatus,
    Tournament,
    TournamentFormat,
    TournamentMatch,
    TournamentParticipant,
)

SETTINGS_KEY = "level_groups"
MIN_GROUPS = 2
MAX_GROUPS = 4
NAME_MAX = 30

#: Formats a group can play → allowed ``rounds``. For fixed pairs
#: (round robin) ``rounds`` is how many times each pair meets each other pair.
GROUP_FORMATS: dict[TournamentFormat, tuple[int, int]] = {
    TournamentFormat.americano: (1, 20),
    TournamentFormat.mexicano: (2, 30),
    TournamentFormat.king_of_court: (3, 40),
    TournamentFormat.round_robin: (1, 10),
}

_PAIR_MATCH_MINUTES = 20
#: Tournament settings that apply to every group.
_SHARED_SETTINGS = ("participation_price_aed", "mixed_pairs", "score_entry")


def groups_of(tournament) -> list[dict]:
    return list((tournament.format_settings or {}).get(SETTINGS_KEY) or [])


def group_by_no(tournament, group_no: int | None) -> dict | None:
    if group_no is None:
        return None
    return next((g for g in groups_of(tournament) if g["no"] == group_no), None)


def build_group(no: int, *, name: str, fmt: TournamentFormat, court_numbers: list[int], rounds: int | None) -> dict:
    """Validate one group's configuration and return its stored form."""
    name = name.strip()[:NAME_MAX] or tr("Группа {no}", no=no)
    if fmt not in GROUP_FORMATS:
        raise ValueError(tr("{name}: этот формат нельзя выбрать для группы", name=name))
    if not court_numbers:
        raise ValueError(tr("{name}: выберите хотя бы один корт", name=name))
    if rounds is not None:
        low, high = GROUP_FORMATS[fmt]
        if not low <= rounds <= high:
            raise ValueError(tr("{name}: количество раундов должно быть от {low} до {high}", name=name, low=low, high=high))
    return {
        "no": no,
        "name": name,
        "format": fmt.value,
        "court_numbers": sorted(court_numbers),
        "rounds": rounds,
    }


def check_courts(groups: list[dict], courts_count: int) -> None:
    courts = [c for g in groups for c in g["court_numbers"]]
    if len(courts) != len(set(courts)):
        raise ValueError(tr("Один корт нельзя отдать двум группам"))
    if len(courts) > courts_count:
        raise ValueError(tr("В турнире {courts} корт(а/ов), а группам отдано {given}", courts=courts_count, given=len(courts)))


def check_group_size(group: dict, players: int) -> None:
    """Raise a user-facing error when the group can't play its format."""
    name = group["name"]
    if players < 4:
        raise ValueError(tr("{name}: нужно минимум 4 игрока, сейчас {n}", name=name, n=players))
    fmt = TournamentFormat(group["format"])
    if fmt == TournamentFormat.round_robin and players % 2:
        raise ValueError(tr("{name}: для фикс-пар нужно чётное число игроков, сейчас {n}", name=name, n=players))
    if fmt == TournamentFormat.king_of_court:
        # The ladder has no substitutes: a fifth player would never get on court.
        need = len(group["court_numbers"]) * 4
        if players != need:
            raise ValueError(tr(
                "{name}: для «Короля корта» нужно ровно 4 игрока на корт (нужно {need}, сейчас {n})",
                name=name, need=need, n=players,
            ))


class _MatchView:
    """A match whose court number is its rank inside the group."""

    def __init__(self, match: TournamentMatch, court_number: int | None) -> None:
        self._match = match
        self.court_number = court_number

    def __getattr__(self, name: str) -> Any:
        return getattr(self._match, name)


class GroupView:
    """The part of a tournament that belongs to one group."""

    def __init__(self, tournament: Tournament, group: dict) -> None:
        no = group["no"]
        self.group = group
        self.id = tournament.id
        self.format = TournamentFormat(group["format"])
        self.start_time = tournament.start_time
        self.courts_count = len(group["court_numbers"])
        self.court_numbers = list(range(1, self.courts_count + 1))

        source = tournament.format_settings or {}
        shared = {k: source[k] for k in _SHARED_SETTINGS if k in source}
        raw = dict(shared)
        if group.get("rounds"):
            raw["rounds"] = group["rounds"]
        self.format_settings = {**get_format(self.format).normalize_settings(raw), **shared}

        rank = {court: i for i, court in enumerate(group["court_numbers"], start=1)}
        self.participants = [p for p in tournament.participants if p.group_no == no]
        self.matches = [
            _MatchView(m, rank.get(m.court_number)) for m in tournament.matches if m.group_no == no
        ]


class _Collector:
    """Stands in for the DB session while a strategy adds matches."""

    def __init__(self) -> None:
        self.matches: list[TournamentMatch] = []

    def add(self, match: TournamentMatch) -> None:
        self.matches.append(match)


def _save(db: AsyncSession, group: dict, matches: list[TournamentMatch]) -> None:
    courts = group["court_numbers"]
    for m in matches:
        m.group_no = group["no"]
        if m.court_number is not None:
            m.court_number = courts[m.court_number - 1]
        db.add(m)


async def generate_group_matches(
    db: AsyncSession,
    *,
    tournament: Tournament,
    group: dict,
    teams: list[tuple[int, int]],
    participants: list[TournamentParticipant],
) -> None:
    view = GroupView(tournament, group)
    if view.format == TournamentFormat.round_robin:
        matches = _fixed_pair_matches(view, teams)
    else:
        collector = _Collector()
        await get_format(view.format).generate_matches(
            collector,  # type: ignore[arg-type]
            tournament=view,  # type: ignore[arg-type]
            teams=teams,
            participants=participants,
            court_numbers=view.court_numbers,
        )
        matches = collector.matches
    _save(db, group, matches)


async def on_group_match_completed(
    db: AsyncSession, *, tournament: Tournament, group: dict, completed_match: TournamentMatch
) -> None:
    """Build the group's next round when its current one is over."""
    view = GroupView(tournament, group)
    collector = _Collector()
    await get_format(view.format).on_match_completed(
        collector,  # type: ignore[arg-type]
        tournament=view,  # type: ignore[arg-type]
        completed_match=completed_match,
    )
    _save(db, group, collector.matches)


def match_context(tournament: Tournament, match: TournamentMatch):
    """Format and settings the match is played by: the group's or the tournament's."""
    group = group_by_no(tournament, match.group_no)
    if group is not None:
        view = GroupView(tournament, group)
        return SimpleNamespace(format=view.format, format_settings=view.format_settings)
    return SimpleNamespace(format=tournament.format, format_settings=tournament.format_settings or {})


# ── Fixed pairs ──────────────────────────────────────────────────────────────


def default_laps(pairs: int) -> int:
    """Two pairs would otherwise play a single match."""
    return 3 if pairs == 2 else 1


def fixed_pair_rounds(pairs: int, courts: int) -> list[list[tuple[int, int]]]:
    """Every pair meets every other pair once, no pair on two courts at a time.

    Returns rounds of ``(pair_index, pair_index)``, at most ``courts`` each.
    """
    # Circle method; None is a day off when the number of pairs is odd.
    ring: list[int | None] = list(range(pairs))
    if pairs % 2:
        ring.append(None)
    size = len(ring)
    circle: list[list[tuple[int, int]]] = []
    for _ in range(size - 1):
        circle.append([
            (a, b)
            for a, b in ((ring[i], ring[size - 1 - i]) for i in range(size // 2))
            if a is not None and b is not None
        ])
        ring = [ring[0], ring[-1], *ring[1:-1]]
    if courts >= pairs // 2:
        return circle

    # Fewer courts than matches in a full round: let the pairs that have
    # played least and rested longest go first.
    left = [m for r in circle for m in r]
    played = [0] * pairs
    last = [-1] * pairs
    rounds: list[list[tuple[int, int]]] = []
    while left:
        busy: set[int] = set()
        current: list[tuple[int, int]] = []
        while len(current) < courts:
            free = [m for m in left if not busy & set(m)]
            if not free:
                break
            a, b = pick = min(free, key=lambda m: (played[m[0]] + played[m[1]], last[m[0]] + last[m[1]]))
            left.remove(pick)
            current.append(pick)
            busy |= {a, b}
        for m in current:
            for pair in m:
                played[pair] += 1
                last[pair] = len(rounds)
        rounds.append(current)
    return rounds


def _fixed_pair_matches(view: GroupView, teams: list[tuple[int, int]]) -> list[TournamentMatch]:
    laps = view.group.get("rounds") or default_laps(len(teams))
    start = parse_start_minutes(view.start_time)
    schedule = fixed_pair_rounds(len(teams), view.courts_count) * laps
    return [
        TournamentMatch(
            tournament_id=view.id,
            court_id=None,
            court_number=court,
            round=round_idx + 1,
            match_number=court,
            scheduled_time=fmt_clock(start + round_idx * _PAIR_MATCH_MINUTES),
            team1_player1_id=teams[a][0],
            team1_player2_id=teams[a][1],
            team2_player1_id=teams[b][0],
            team2_player2_id=teams[b][1],
            status=MatchStatus.scheduled,
        )
        for round_idx, round_matches in enumerate(schedule)
        for court, (a, b) in enumerate(round_matches, start=1)
    ]
