"""Mexicano-specific end-to-end tests.

Per the rules doc:
  * Solo registration; same per-game scoring as Americano.
  * R1 seeded by participant seed / player rating.
  * After every round, players are re-sorted by accumulated points
    (rating breaks ties). Groups of 4 form courts; inside each group
    teams are (1st + 4th) vs (2nd + 3rd).
  * Court 1 hosts the top 4.
  * Tournament ends after ``rounds`` rounds.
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


async def _make_mexicano(
    session_factory, organizer_id, *,
    max_participants, courts_count, rounds=3, target_games=21,
):
    async with session_factory() as s:
        t = Tournament(
            title="e2e-mexicano",
            format=TournamentFormat.mexicano,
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
                "round_duration_minutes": 15,
                "rest_between_rounds_minutes": 3,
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
        ms = t.matches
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
async def test_mexicano_round1_only_at_start(session_factory, make_user):
    """At start time only R1 exists — later rounds appear after the previous round is done."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}", rating=5.0 + i * 0.1) for i in range(8)]

    tid = await _make_mexicano(
        session_factory, organizer.id,
        max_participants=8, courts_count=2, rounds=3,
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    ms = await _matches(session_factory, tid)
    assert len(ms) == 2, "Mexicano at start should only have R1 (2 matches), not all rounds"
    assert {m.round for m in ms} == {1}


@pytest.mark.asyncio
async def test_mexicano_r1_seeded_by_rating(session_factory, make_user):
    """R1: highest-rated players go to court 1, then court 2, etc.

    Within a court, team 1 = (best + worst-in-court), team 2 = (2nd + 3rd).
    """
    organizer = await make_user(first_name="Org")
    # Make 8 players with strictly descending ratings: P0 strongest, P7 weakest
    players = [await make_user(first_name=f"P{i}", rating=10.0 - i) for i in range(8)]

    tid = await _make_mexicano(
        session_factory, organizer.id,
        max_participants=8, courts_count=2, rounds=2,
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    r1 = await _matches(session_factory, tid, round_no=1)
    assert len(r1) == 2
    court1, court2 = sorted(r1, key=lambda m: m.court_number)

    # Court 1 = top 4 players: P0, P1, P2, P3. Pairs: P0+P3 vs P1+P2.
    assert court1.court_number == 1
    assert {court1.team1_player1_id, court1.team1_player2_id} == {players[0].id, players[3].id}
    assert {court1.team2_player1_id, court1.team2_player2_id} == {players[1].id, players[2].id}

    # Court 2 = next 4: P4, P5, P6, P7
    assert court2.court_number == 2
    assert {court2.team1_player1_id, court2.team1_player2_id} == {players[4].id, players[7].id}
    assert {court2.team2_player1_id, court2.team2_player2_id} == {players[5].id, players[6].id}


@pytest.mark.asyncio
async def test_mexicano_r2_reshuffles_top4_to_court1(session_factory, make_user):
    """After R1, leaderboard is recomputed; new top-4 plays on court 1."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}", rating=10.0 - i) for i in range(8)]

    tid = await _make_mexicano(
        session_factory, organizer.id,
        max_participants=8, courts_count=2, rounds=2,
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    r1 = await _matches(session_factory, tid, round_no=1)
    court1_r1 = next(m for m in r1 if m.court_number == 1)
    court2_r1 = next(m for m in r1 if m.court_number == 2)

    # Court 1 (top-4): make team1 a HUGE win 21-2 → those 2 stay top.
    await _submit(session_factory, court1_r1.id, organizer.id, g1=21, g2=2)
    # Court 2 (bottom-4): team1 wins 21-0 — even max, they're still behind top-4 R1 winners.
    await _submit(session_factory, court2_r1.id, organizer.id, g1=21, g2=0)

    r2 = await _matches(session_factory, tid, round_no=2)
    assert len(r2) == 2, "R2 should be auto-generated after R1 closes"

    # Top 2 after R1: court1_r1 team1 (each got 21 points) — they were players[0]+players[3].
    # Court 2 winners: players[4]+players[7] (got 21 each).
    # Standings after R1:
    #   players[0]: 21
    #   players[3]: 21
    #   players[4]: 21
    #   players[7]: 21
    #   players[1]: 2
    #   players[2]: 2
    #   players[5]: 0
    #   players[6]: 0
    # Tie-break: rating desc. So top 4 = players[0], players[3], players[4], players[7]
    # sorted by points desc, rating desc.
    expected_top4 = {players[0].id, players[3].id, players[4].id, players[7].id}

    court1_r2 = next(m for m in r2 if m.court_number == 1)
    actual_top4 = {
        court1_r2.team1_player1_id, court1_r2.team1_player2_id,
        court1_r2.team2_player1_id, court1_r2.team2_player2_id,
    }
    assert actual_top4 == expected_top4, (
        f"Court 1 R2 should host R1 winners (top 4 by points). "
        f"Expected {expected_top4}, got {actual_top4}"
    )

    # Within the top-4 court, pairs are (1st+4th) vs (2nd+3rd) by current standings.
    # All four are tied on 21 points, so rating decides: P0 (10.0) > P3 (7.0) > P4 (6.0) > P7 (3.0)
    # Order: P0, P3, P4, P7  → team1 = P0+P7, team2 = P3+P4
    assert {court1_r2.team1_player1_id, court1_r2.team1_player2_id} == {players[0].id, players[7].id}
    assert {court1_r2.team2_player1_id, court1_r2.team2_player2_id} == {players[3].id, players[4].id}


@pytest.mark.asyncio
async def test_mexicano_runs_to_completion(session_factory, make_user):
    """8 players × 3 rounds — submitting all matches finishes the tournament."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}", rating=10.0 - i) for i in range(8)]

    tid = await _make_mexicano(
        session_factory, organizer.id,
        max_participants=8, courts_count=2, rounds=3,
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    # Iteratively drain scheduled matches; each round-close triggers the next round.
    for _safety in range(10):  # bounded safety loop
        ms = await _matches(session_factory, tid)
        scheduled = [m for m in ms if m.status == MatchStatus.scheduled]
        if not scheduled:
            break
        for m in scheduled:
            await _submit(session_factory, m.id, organizer.id, g1=21, g2=10)

    t = await _tour(session_factory, tid)
    assert t.status == TournamentStatus.completed
    rounds = {m.round for m in t.matches}
    assert rounds == {1, 2, 3}, f"Expected 3 rounds, got {rounds}"
    # Each round has 2 matches (2 courts)
    for r in (1, 2, 3):
        rm = [m for m in t.matches if m.round == r]
        assert len(rm) == 2


@pytest.mark.asyncio
async def test_mexicano_odd_player_count_creates_byes(session_factory, make_user):
    """9 players × 2 courts: 2 matches per round; 1 lowest-ranked player sits out."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}", rating=10.0 - i) for i in range(9)]

    tid = await _make_mexicano(
        session_factory, organizer.id,
        max_participants=9, courts_count=2, rounds=2,
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    r1 = await _matches(session_factory, tid, round_no=1)
    assert len(r1) == 2, "9 players × 2 courts → 2 matches (1 player byes)"

    r1_players = set()
    for m in r1:
        r1_players.update({
            m.team1_player1_id, m.team1_player2_id,
            m.team2_player1_id, m.team2_player2_id,
        })
    # The lowest rated player (P8, rating 2.0) sits out in R1.
    assert players[8].id not in r1_players, "Lowest-rated player should bye in R1"
