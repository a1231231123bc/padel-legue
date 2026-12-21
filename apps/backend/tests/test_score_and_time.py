"""Unit tests: score parsing and the tournament clock."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.config import settings
from app.domains.tournaments.formats.round_robin import round_robin_rounds
from app.domains.tournaments.score import normalize_score
from app.domains.tournaments.timeutil import is_overdue, tournament_start_utc


@pytest.mark.parametrize(
    ("s1", "s2", "winner", "per_game", "expected"),
    [
        ("21", "15", 1, True, ("21-15", "15-21")),
        ("15", "21", 2, True, ("15-21", "21-15")),
        ("21-15", "15-21", 1, True, ("21-15", "15-21")),
        ("21:15", "", 1, True, ("21-15", "15-21")),
        ("6-4, 7-5", "4-6, 5-7", 1, False, ("6-4, 7-5", "4-6, 5-7")),
        ("6-4 7-5", "", 1, False, ("6-4, 7-5", "4-6, 5-7")),
        ("6:4; 3:6; 10:8", "4-6, 6-3, 8-10", 1, False, ("6-4, 3-6, 10-8", "4-6, 6-3, 8-10")),
        # more games overall but fewer sets: sets decide
        ("7-6, 0-6, 7-6", "", 1, False, ("7-6, 0-6, 7-6", "6-7, 6-0, 6-7")),
        # a draw on points is possible in timed Americano — the organiser names the winner
        ("12", "12", 2, True, ("12-12", "12-12")),
    ],
)
def test_normalize_score_accepts(s1, s2, winner, per_game, expected):
    assert normalize_score(s1, s2, winner, per_game=per_game) == expected


@pytest.mark.parametrize(
    ("s1", "s2", "winner", "per_game"),
    [
        ("", "", 1, True),
        ("abc", "def", 1, True),
        ("21", "15", 2, True),           # winner contradicts the points
        ("6-4, 7-5", "4-6, 5-7", 2, False),  # winner contradicts the sets
        ("6-4", "6-4", 1, False),         # second side is not the mirror
        ("0", "0", 1, True),
        ("6-4, 6-4, 6-4, 6-4, 6-4, 6-4", "", 1, False),
        ("21", "15-21", 1, True),         # one number, one pair
    ],
)
def test_normalize_score_rejects(s1, s2, winner, per_game):
    with pytest.raises(ValueError):
        normalize_score(s1, s2, winner, per_game=per_game)


def test_start_time_is_local_to_the_venue(monkeypatch):
    monkeypatch.setattr(settings, "tournament_timezone", "Asia/Dubai")
    # 19:00 in Dubai is 15:00 UTC — reminders used to go out four hours late
    assert tournament_start_utc("2026-12-21", "19:00:00") == datetime(2026, 12, 21, 15, 0, tzinfo=UTC)
    monkeypatch.setattr(settings, "tournament_timezone", "Europe/Moscow")
    assert tournament_start_utc("2026-12-21", "19:00") == datetime(2026, 12, 21, 16, 0, tzinfo=UTC)
    assert tournament_start_utc("сегодня", "19:00") is None


def test_auto_complete_waits_twelve_hours(monkeypatch):
    monkeypatch.setattr(settings, "tournament_timezone", "Asia/Dubai")
    # two hours in — the old limit — people are still playing
    assert not is_overdue("2026-12-21", "19:00", now=datetime(2026, 12, 21, 17, 0, tzinfo=UTC))
    assert not is_overdue("2026-12-21", "19:00", now=datetime(2026, 12, 22, 2, 59, tzinfo=UTC))
    assert is_overdue("2026-12-21", "19:00", now=datetime(2026, 12, 22, 3, 0, tzinfo=UTC))


@pytest.mark.parametrize("n", [2, 3, 4, 5, 6, 7, 8])
def test_round_robin_rounds(n):
    rounds = round_robin_rounds(n)
    met = [frozenset(p) for r in rounds for p in r]
    assert len(met) == len(set(met)) == n * (n - 1) // 2
    for r in rounds:
        flat = [x for p in r for x in p]
        assert len(flat) == len(set(flat))
