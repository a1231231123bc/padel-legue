"""Pure tests for the global rating maths (no database needed)."""

import pytest

from app.services.rating import (
    K_PROVISIONAL,
    K_STABLE,
    PROVISIONAL_GAMES,
    RATING_MAX,
    expected_score,
    margin_multiplier,
    match_rating_update,
    rating_for_level,
)


def _play(ratings, winner=1, s1="6-4, 6-4", s2="4-6, 4-6", games=None):
    return match_rating_update(
        ratings=ratings,
        games=games or {},
        team1=[1, 2],
        team2=[3, 4],
        winner_team=winner,
        score_team1=s1,
        score_team2=s2,
    )


def test_level_mapping():
    assert rating_for_level("D-") == 2.0
    assert rating_for_level("c+") == 3.25
    assert rating_for_level(None) == 3.0


def test_expected_is_symmetric():
    assert expected_score(3.0, 3.0) == pytest.approx(0.5)
    assert expected_score(3.5, 3.0) + expected_score(3.0, 3.5) == pytest.approx(1.0)
    assert expected_score(3.5, 3.0) > 0.5


def test_zero_sum_between_equal_k():
    out = _play({1: 3.0, 2: 3.0, 3: 3.0, 4: 3.0})
    gain = out[1] - 3.0
    assert gain > 0
    assert out[3] - 3.0 == pytest.approx(-gain)
    assert out[1] == out[2]


def test_upset_moves_more_than_expected_win():
    favourite_wins = _play({1: 4.0, 2: 4.0, 3: 3.0, 4: 3.0}, winner=1)
    underdog_wins = _play({1: 4.0, 2: 4.0, 3: 3.0, 4: 3.0}, winner=2, s1="4-6, 4-6", s2="6-4, 6-4")
    assert (underdog_wins[3] - 3.0) > (favourite_wins[1] - 4.0) > 0


def test_margin_rewards_convincing_win():
    assert margin_multiplier("7-6, 7-6", "6-7, 6-7") < margin_multiplier("6-0, 6-1", "0-6, 1-6")
    assert margin_multiplier(None, None) == 1.0
    assert margin_multiplier("abc", None) == 1.0
    assert margin_multiplier("21-0", None) == pytest.approx(1.5)


def test_provisional_players_move_faster():
    fresh = _play({1: 3.0, 2: 3.0, 3: 3.0, 4: 3.0})
    seasoned = _play(
        {1: 3.0, 2: 3.0, 3: 3.0, 4: 3.0},
        games={i: PROVISIONAL_GAMES for i in range(1, 5)},
    )
    assert (fresh[1] - 3.0) / (seasoned[1] - 3.0) == pytest.approx(K_PROVISIONAL / K_STABLE)


def test_clamped_to_scale():
    out = _play({1: RATING_MAX, 2: RATING_MAX, 3: 1.0, 4: 1.0}, s1="6-0", s2="0-6")
    assert out[1] <= RATING_MAX
    out = _play({1: 1.0, 2: 1.0, 3: 7.0, 4: 7.0}, winner=2, s1="0-6", s2="6-0")
    assert out[1] >= 1.0
