"""Americano-specific end-to-end tests.

The rules doc says:
  * Solo registration; partners rotate every round (not fixed).
  * Personal score = sum of games your team won in each match.
  * Player count not a multiple of 4 → one player sits out each round
    and is credited the round's average score by the leaderboard.
  * No-show → the offender's team loses 0:target_games.
"""

from __future__ import annotations

import pytest

from app.models.tournament import (
    Tournament,
    TournamentFormat,
    TournamentStatus,
)
from app.repositories.tournament import TournamentRepository


async def _make_americano(
    session_factory,
    organizer_id: int,
    *,
    max_participants: int,
    courts_count: int,
    rounds: int = 3,
    target_games: int = 21,
) -> int:
    async with session_factory() as s:
        t = Tournament(
            title="e2e-americano",
            format=TournamentFormat.americano,
            status=TournamentStatus.registration,
            date="2026-12-01",
            start_time="10:00",
            organizer_id=organizer_id,
            venue_name="Court X",
            courts_count=courts_count,
            min_level="D-",
            max_level="C+",
            format_settings={"rounds": rounds, "target_games": target_games},
            max_participants=max_participants,
        )
        s.add(t)
        await s.commit()
        await s.refresh(t)
        return t.id


async def _join(session_factory, tid, user_id):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        t = await repo.get(tid)
        await repo.join(t, user_id)


async def _start(session_factory, tid):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        t = await repo.get(tid)
        await repo.start(t)


async def _matches(session_factory, tid):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        t = await repo.get(tid)
        return sorted(t.matches, key=lambda m: (m.round, m.match_number))


async def _submit(session_factory, match_id, submitter_id, *, g1: int, g2: int):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        m = await repo.get_match(match_id)
        await repo.submit_score(
            m,
            submitter_id=submitter_id,
            score_team1=f"{g1}-{g2}",
            score_team2=f"{g2}-{g1}",
            winner_team=1 if g1 > g2 else 2,
            force_complete=True,
        )


async def _walkover(session_factory, match_id, submitter_id, winner_team):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        m = await repo.get_match(match_id)
        await repo.walkover(m, winner_team=winner_team, submitter_id=submitter_id)


async def _leaderboard(session_factory, tid):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        t = await repo.get(tid)
        return repo.compute_leaderboard(t)


# ── Tests ────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_americano_8_players_2_courts_generates_correct_match_grid(
    session_factory, make_user
):
    """8 players × 2 courts × 3 rounds = 6 matches, all players play every round."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}") for i in range(8)]

    tid = await _make_americano(
        session_factory, organizer.id,
        max_participants=8, courts_count=2, rounds=3,
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    matches = await _matches(session_factory, tid)
    assert len(matches) == 6, f"3 rounds × 2 courts = 6 matches, got {len(matches)}"
    rounds = {m.round for m in matches}
    assert rounds == {1, 2, 3}

    # Every round: 2 matches, 8 unique players (no bye, no double-play)
    for r in (1, 2, 3):
        round_matches = [m for m in matches if m.round == r]
        assert len(round_matches) == 2
        ids = set()
        for m in round_matches:
            ids.update({
                m.team1_player1_id, m.team1_player2_id,
                m.team2_player1_id, m.team2_player2_id,
            })
        assert len(ids) == 8, f"R{r}: every player should play exactly once"


@pytest.mark.asyncio
async def test_americano_partners_rotate_across_rounds(session_factory, make_user):
    """A given player should partner with at least 2 different teammates over 3 rounds."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}") for i in range(8)]

    tid = await _make_americano(
        session_factory, organizer.id,
        max_participants=8, courts_count=2, rounds=3,
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    matches = await _matches(session_factory, tid)
    target_id = players[0].id

    partners: set[int] = set()
    for m in matches:
        team1 = {m.team1_player1_id, m.team1_player2_id}
        team2 = {m.team2_player1_id, m.team2_player2_id}
        if target_id in team1:
            partners |= team1 - {target_id}
        elif target_id in team2:
            partners |= team2 - {target_id}

    assert len(partners) >= 2, (
        f"P0 should partner with ≥2 different players over 3 rounds, got {partners}"
    )


@pytest.mark.asyncio
async def test_americano_leaderboard_is_sum_of_games_won(session_factory, make_user):
    """Match 21:15 → +21 to both winners, +15 to both losers."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}") for i in range(8)]

    tid = await _make_americano(
        session_factory, organizer.id,
        max_participants=8, courts_count=2, rounds=1,
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    matches = await _matches(session_factory, tid)
    # Two R1 matches. First: 21:15. Second: 18:12.
    await _submit(session_factory, matches[0].id, organizer.id, g1=21, g2=15)
    await _submit(session_factory, matches[1].id, organizer.id, g1=18, g2=12)

    lb = await _leaderboard(session_factory, tid)
    points = {e.user.id: e.points for e in lb}

    # Match 0 winners (team1) got 21, losers (team2) got 15
    for uid in (matches[0].team1_player1_id, matches[0].team1_player2_id):
        assert points[uid] == 21
    for uid in (matches[0].team2_player1_id, matches[0].team2_player2_id):
        assert points[uid] == 15

    for uid in (matches[1].team1_player1_id, matches[1].team1_player2_id):
        assert points[uid] == 18
    for uid in (matches[1].team2_player1_id, matches[1].team2_player2_id):
        assert points[uid] == 12


@pytest.mark.asyncio
async def test_americano_odd_player_count_creates_byes_and_averages_them(
    session_factory, make_user
):
    """9 players × 2 courts × 1 round: 2 matches use 8 players, 1 player sits out.

    The bye player should appear on the leaderboard with the round's
    average score (~ mean of all 8 playing players' scores).
    """
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}") for i in range(9)]

    tid = await _make_americano(
        session_factory, organizer.id,
        max_participants=9, courts_count=2, rounds=1,
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    matches = await _matches(session_factory, tid)
    assert len(matches) == 2, "9 players × 2 courts → 2 matches (1 player sits out)"

    # Match 1: 20-10. Match 2: 16-14.
    await _submit(session_factory, matches[0].id, organizer.id, g1=20, g2=10)
    await _submit(session_factory, matches[1].id, organizer.id, g1=16, g2=14)

    played_ids: set[int] = set()
    for m in matches:
        played_ids.update({
            m.team1_player1_id, m.team1_player2_id,
            m.team2_player1_id, m.team2_player2_id,
        })
    bye_ids = {p.id for p in players} - played_ids
    assert len(bye_ids) == 1, f"Exactly one bye expected, got {bye_ids}"
    bye_id = next(iter(bye_ids))

    # Round avg = (20+20+10+10 + 16+16+14+14) / 8 = 120 / 8 = 15
    lb = await _leaderboard(session_factory, tid)
    points = {e.user.id: e.points for e in lb}

    assert bye_id in points, "Bye player must appear on leaderboard"
    assert points[bye_id] == 15, (
        f"Bye player should get round avg 15, got {points[bye_id]}"
    )


@pytest.mark.asyncio
async def test_americano_walkover_writes_0_target_loss(session_factory, make_user):
    """No-show → walkover → loser team scores 0, winners score target_games."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}") for i in range(8)]

    tid = await _make_americano(
        session_factory, organizer.id,
        max_participants=8, courts_count=2, rounds=1, target_games=21,
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    matches = await _matches(session_factory, tid)
    walkover_match = matches[0]
    # Team 2 didn't show — team 1 wins by walkover
    await _walkover(session_factory, walkover_match.id, organizer.id, winner_team=1)

    # Need to score the second match too, so leaderboard has something
    await _submit(session_factory, matches[1].id, organizer.id, g1=12, g2=10)

    lb = await _leaderboard(session_factory, tid)
    points = {e.user.id: e.points for e in lb}

    # Walkover winners: 21 each
    for uid in (walkover_match.team1_player1_id, walkover_match.team1_player2_id):
        assert points[uid] == 21, f"walkover winner {uid} should have 21 points"
    # Walkover losers: 0 each
    for uid in (walkover_match.team2_player1_id, walkover_match.team2_player2_id):
        assert points[uid] == 0, f"walkover loser {uid} should have 0 points"


@pytest.mark.asyncio
async def test_americano_does_not_require_partner_ids(session_factory, make_user):
    """Solo registration — partner_id should remain unset on participants."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}") for i in range(8)]

    tid = await _make_americano(
        session_factory, organizer.id,
        max_participants=8, courts_count=2, rounds=2,
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    async with session_factory() as s:
        repo = TournamentRepository(s)
        t = await repo.get(tid)
        for p in t.participants:
            assert p.partner_id is None, (
                "Americano participants must not have a fixed partner_id"
            )
