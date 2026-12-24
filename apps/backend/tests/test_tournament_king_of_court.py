"""King of Court end-to-end tests.

Rules-doc behaviour:
  * Solo registration; partners reshuffled each round.
  * Courts are ranked Court 1 (throne) → Court N (basement).
  * R1: top 4 by rating → Court 1, etc.
  * After every round: winners up, losers down; Court 1 winners stay,
    bottom losers stay. Inside the new court, pairs are W+L (winner
    paired with loser, opposing another W+L pair).
  * Leaderboard points per match: court value = (N - court_no + 1);
    winner full, loser half.
"""

from __future__ import annotations

import pytest

from app.models.tournament import (
    MatchStatus,
    Tournament,
    TournamentFormat,
    TournamentStatus,
)
from app.repositories.tournament import TournamentRepository


async def _make_koc(
    session_factory, organizer_id, *,
    max_participants, courts_count, rounds=3, target_games=11,
):
    async with session_factory() as s:
        t = Tournament(
            title="e2e-koc",
            format=TournamentFormat.king_of_court,
            status=TournamentStatus.registration,
            date="2026-12-01",
            start_time="10:00",
            organizer_id=organizer_id,
            venue_name="Court X",
            courts_count=courts_count,
            min_level="D-",
            max_level="C+",
            format_settings={
                "rounds": rounds,
                "target_games": target_games,
                "round_duration_minutes": 10,
                "seeding": "rating",
            },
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


async def _matches(session_factory, tid, *, round_no=None):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        t = await repo.get(tid)
        ms = list(t.matches)
        if round_no is not None:
            ms = [m for m in ms if m.round == round_no]
        return sorted(ms, key=lambda m: (m.round, m.match_number))


async def _submit(session_factory, match_id, submitter_id, *, g1, g2):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        m = await repo.get_match(match_id)
        await repo.submit_score(
            m, submitter_id=submitter_id,
            score_team1=f"{g1}-{g2}", score_team2=f"{g2}-{g1}",
            winner_team=1 if g1 > g2 else 2, force_complete=True,
        )


async def _leaderboard(session_factory, tid):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        t = await repo.get(tid)
        return repo.compute_leaderboard(t)


async def _tour(session_factory, tid):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        return await repo.get(tid)


# ── Tests ────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_koc_round1_only_at_start(session_factory, make_user):
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}", rating=10.0 - i) for i in range(8)]

    tid = await _make_koc(
        session_factory, organizer.id,
        max_participants=8, courts_count=2, rounds=3,
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    ms = await _matches(session_factory, tid)
    assert {m.round for m in ms} == {1}
    assert len(ms) == 2  # 8 players, 2 courts → 2 matches in R1


@pytest.mark.asyncio
async def test_koc_r1_top4_on_court1(session_factory, make_user):
    """R1: top 4 by rating play court 1; next 4 court 2."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}", rating=10.0 - i) for i in range(8)]

    tid = await _make_koc(
        session_factory, organizer.id,
        max_participants=8, courts_count=2, rounds=2,
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    r1 = await _matches(session_factory, tid, round_no=1)
    court1 = next(m for m in r1 if m.court_number == 1)
    court2 = next(m for m in r1 if m.court_number == 2)

    court1_players = {
        court1.team1_player1_id, court1.team1_player2_id,
        court1.team2_player1_id, court1.team2_player2_id,
    }
    court2_players = {
        court2.team1_player1_id, court2.team1_player2_id,
        court2.team2_player1_id, court2.team2_player2_id,
    }
    assert court1_players == {players[0].id, players[1].id, players[2].id, players[3].id}
    assert court2_players == {players[4].id, players[5].id, players[6].id, players[7].id}


@pytest.mark.asyncio
async def test_koc_ladder_advance_winners_up_losers_down(session_factory, make_user):
    """After R1: court 1 losers go to court 2; court 2 winners go to court 1.

    Setup: 8 players, 2 courts.
      R1: court 1 team1 wins (stays), team2 loses (down → court 2).
          court 2 team1 wins (up → court 1), team2 loses (stays).
      R2 court 1 = (R1 court1 winners) + (R1 court2 winners).
      R2 court 2 = (R1 court1 losers) + (R1 court2 losers).
    """
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}", rating=10.0 - i) for i in range(8)]

    tid = await _make_koc(
        session_factory, organizer.id,
        max_participants=8, courts_count=2, rounds=2,
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    r1 = await _matches(session_factory, tid, round_no=1)
    court1_r1 = next(m for m in r1 if m.court_number == 1)
    court2_r1 = next(m for m in r1 if m.court_number == 2)

    c1_winners = {court1_r1.team1_player1_id, court1_r1.team1_player2_id}
    c1_losers = {court1_r1.team2_player1_id, court1_r1.team2_player2_id}
    c2_winners = {court2_r1.team1_player1_id, court2_r1.team1_player2_id}
    c2_losers = {court2_r1.team2_player1_id, court2_r1.team2_player2_id}

    await _submit(session_factory, court1_r1.id, organizer.id, g1=11, g2=5)
    await _submit(session_factory, court2_r1.id, organizer.id, g1=11, g2=5)

    r2 = await _matches(session_factory, tid, round_no=2)
    assert len(r2) == 2, "R2 must be auto-generated"
    court1_r2 = next(m for m in r2 if m.court_number == 1)
    court2_r2 = next(m for m in r2 if m.court_number == 2)

    court1_r2_players = {
        court1_r2.team1_player1_id, court1_r2.team1_player2_id,
        court1_r2.team2_player1_id, court1_r2.team2_player2_id,
    }
    court2_r2_players = {
        court2_r2.team1_player1_id, court2_r2.team1_player2_id,
        court2_r2.team2_player1_id, court2_r2.team2_player2_id,
    }

    # Court 1 R2 = R1 court1 winners (stay) + R1 court2 winners (moved up)
    assert court1_r2_players == c1_winners | c2_winners
    # Court 2 R2 = R1 court1 losers (moved down) + R1 court2 losers (stay)
    assert court2_r2_players == c1_losers | c2_losers


@pytest.mark.asyncio
async def test_koc_mid_court_pairing_is_winner_vs_loser(session_factory, make_user):
    """For courts with mixed winners+losers from prior round, new pairs put a
    winner with a loser on each side."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}", rating=12.0 - i) for i in range(12)]

    tid = await _make_koc(
        session_factory, organizer.id,
        max_participants=12, courts_count=3, rounds=2,
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    r1 = await _matches(session_factory, tid, round_no=1)
    # Score every match: team1 wins.
    c1 = next(m for m in r1 if m.court_number == 1)
    c2 = next(m for m in r1 if m.court_number == 2)
    c3 = next(m for m in r1 if m.court_number == 3)
    c1_winners = {c1.team1_player1_id, c1.team1_player2_id}
    c1_losers = {c1.team2_player1_id, c1.team2_player2_id}
    c2_winners = {c2.team1_player1_id, c2.team1_player2_id}
    c3_winners = {c3.team1_player1_id, c3.team1_player2_id}

    for m in (c1, c2, c3):
        await _submit(session_factory, m.id, organizer.id, g1=11, g2=5)

    # R2 court 2 = c1 losers (down) + c3 winners (up) → mixed.
    r2 = await _matches(session_factory, tid, round_no=2)
    c2_r2 = next(m for m in r2 if m.court_number == 2)

    team1 = {c2_r2.team1_player1_id, c2_r2.team1_player2_id}
    team2 = {c2_r2.team2_player1_id, c2_r2.team2_player2_id}

    expected_pool = c1_losers | c3_winners
    assert team1 | team2 == expected_pool
    # Each team should have exactly one winner and one loser from R1.
    assert len(team1 & c3_winners) == 1 and len(team1 & c1_losers) == 1
    assert len(team2 & c3_winners) == 1 and len(team2 & c1_losers) == 1

    # Court 1 R2 should be c1_winners + c2_winners → all winners → fallback pairing
    c1_r2 = next(m for m in r2 if m.court_number == 1)
    c1_r2_players = {
        c1_r2.team1_player1_id, c1_r2.team1_player2_id,
        c1_r2.team2_player1_id, c1_r2.team2_player2_id,
    }
    assert c1_r2_players == c1_winners | c2_winners


@pytest.mark.asyncio
async def test_koc_leaderboard_uses_court_value(session_factory, make_user):
    """Court 1 winner gets N (2) points; court 2 winner gets 1; losers half."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}", rating=10.0 - i) for i in range(8)]

    tid = await _make_koc(
        session_factory, organizer.id,
        max_participants=8, courts_count=2, rounds=1,
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    r1 = await _matches(session_factory, tid, round_no=1)
    c1 = next(m for m in r1 if m.court_number == 1)
    c2 = next(m for m in r1 if m.court_number == 2)

    await _submit(session_factory, c1.id, organizer.id, g1=11, g2=5)
    await _submit(session_factory, c2.id, organizer.id, g1=11, g2=5)

    # Court 1 (top): value=2; winners +2, losers +1
    # Court 2 (bottom): value=1; winners +1, losers +0.5
    lb = await _leaderboard(session_factory, tid)
    points = {e.user.id: e.points for e in lb}

    for uid in (c1.team1_player1_id, c1.team1_player2_id):
        assert points[uid] == 2, f"court1 winner {uid} should have 2 pts, got {points[uid]}"
    for uid in (c1.team2_player1_id, c1.team2_player2_id):
        assert points[uid] == 1, f"court1 loser {uid} should have 1 pt, got {points[uid]}"
    for uid in (c2.team1_player1_id, c2.team1_player2_id):
        assert points[uid] == 1, f"court2 winner {uid} should have 1 pt, got {points[uid]}"
    for uid in (c2.team2_player1_id, c2.team2_player2_id):
        assert points[uid] == 0.5, f"court2 loser {uid} should have 0.5 pt, got {points[uid]}"


@pytest.mark.asyncio
async def test_koc_runs_to_completion(session_factory, make_user):
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}", rating=10.0 - i) for i in range(8)]

    tid = await _make_koc(
        session_factory, organizer.id,
        max_participants=8, courts_count=2, rounds=3,
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    for _safety in range(10):
        ms = await _matches(session_factory, tid)
        scheduled = [m for m in ms if m.status == MatchStatus.scheduled]
        if not scheduled:
            break
        for m in scheduled:
            await _submit(session_factory, m.id, organizer.id, g1=11, g2=5)

    t = await _tour(session_factory, tid)
    assert t.status == TournamentStatus.completed
    assert {m.round for m in t.matches} == {1, 2, 3}


@pytest.mark.asyncio
async def test_koc_spare_court_does_not_shrink_the_game(session_factory, make_user):
    """12 players on 4 booked courts keep playing on 3 courts every round."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}", rating=20.0 - i) for i in range(12)]
    tid = await _make_koc(
        session_factory, organizer.id,
        max_participants=16, courts_count=4, rounds=5,
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    for round_no in range(1, 6):
        ms = await _matches(session_factory, tid, round_no=round_no)
        assert [m.court_number for m in ms] == [1, 2, 3], f"round {round_no}"
        on_court = {
            pid for m in ms
            for pid in (m.team1_player1_id, m.team1_player2_id, m.team2_player1_id, m.team2_player2_id)
        }
        assert on_court == {p.id for p in players}
        for m in ms:
            await _submit(session_factory, m.id, organizer.id, g1=6, g2=4)
