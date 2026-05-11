"""Escalera (team ladder) end-to-end tests.

Per the rules doc:
  * Exactly 16 players → 8 pairs → 4 courts. Partners are fixed all
    tournament.
  * R1: pairs sorted by average rating; pairs 1-2 → Court 1, 3-4 →
    Court 2, etc.
  * After every round: winner pair moves up (Court 1 stays); loser
    moves down (basement stays). Pair composition never changes.
  * Scoring: final-court value (1=4, 2=3, 3=2, 4=1) plus +1 per match
    won. Both partners receive identical points.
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


async def _make_escalera(
    session_factory, organizer_id, *, rounds=4, target_games=6,
):
    async with session_factory() as s:
        t = Tournament(
            title="e2e-escalera",
            format=TournamentFormat.escalera,
            status=TournamentStatus.registration,
            date="2026-12-01",
            start_time="10:00",
            organizer_id=organizer_id,
            venue_name="Court X",
            courts_count=4,
            min_level="D-",
            max_level="C+",
            format_settings={
                "rounds": rounds,
                "target_games": target_games,
                "round_duration_minutes": 15,
            },
            max_participants=16,
        )
        s.add(t)
        await s.commit()
        await s.refresh(t)
        return t.id


async def _join_pair(session_factory, tid, user_a_id, user_b_id):
    """Register a fixed pair (both with partner_id pointing at the other)."""
    from app.models.tournament import TournamentParticipant
    async with session_factory() as s:
        s.add(TournamentParticipant(
            tournament_id=tid, user_id=user_a_id, partner_id=user_b_id,
            status="confirmed",
        ))
        s.add(TournamentParticipant(
            tournament_id=tid, user_id=user_b_id, partner_id=user_a_id,
            status="confirmed",
        ))
        await s.commit()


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


def _team(m, side: int) -> set[int]:
    if side == 1:
        return {m.team1_player1_id, m.team1_player2_id}
    return {m.team2_player1_id, m.team2_player2_id}


# ── Tests ────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_escalera_requires_16_players_and_4_courts(session_factory, make_user):
    """Starting Escalera with fewer than 8 pairs raises ValueError."""
    organizer = await make_user(first_name="Org")
    # Only 12 players → 6 pairs
    players = [await make_user(first_name=f"P{i}", rating=10.0 - i * 0.1) for i in range(12)]

    tid = await _make_escalera(session_factory, organizer.id)
    for i in range(0, 12, 2):
        await _join_pair(session_factory, tid, players[i].id, players[i + 1].id)

    with pytest.raises(ValueError, match="Escalera requires exactly 8 pairs"):
        await _start(session_factory, tid)


@pytest.mark.asyncio
async def test_escalera_r1_distribution_by_pair_rating(session_factory, make_user):
    """Top 2 pairs by avg rating → Court 1, next 2 → Court 2, etc."""
    organizer = await make_user(first_name="Org")
    # Players ordered so player 0 strongest, player 15 weakest. Pair them
    # adjacent: pair (0,1) is the strongest team (avg 9.5), pair (2,3) next, etc.
    players = [await make_user(first_name=f"P{i}", rating=10.0 - i * 0.5) for i in range(16)]

    tid = await _make_escalera(session_factory, organizer.id)
    for i in range(0, 16, 2):
        await _join_pair(session_factory, tid, players[i].id, players[i + 1].id)
    await _start(session_factory, tid)

    r1 = await _matches(session_factory, tid, round_no=1)
    assert len(r1) == 4

    c1, c2, c3, c4 = (next(m for m in r1 if m.court_number == c) for c in (1, 2, 3, 4))

    # Court 1: pairs (P0,P1) vs (P2,P3) — top two pairs
    assert _team(c1, 1) | _team(c1, 2) == {players[0].id, players[1].id, players[2].id, players[3].id}
    # Court 2: (P4,P5) vs (P6,P7)
    assert _team(c2, 1) | _team(c2, 2) == {players[4].id, players[5].id, players[6].id, players[7].id}
    # Court 4: (P12,P13) vs (P14,P15) — weakest
    assert _team(c4, 1) | _team(c4, 2) == {players[12].id, players[13].id, players[14].id, players[15].id}


@pytest.mark.asyncio
async def test_escalera_pairs_stay_together_across_rounds(session_factory, make_user):
    """Partner_id is fixed for the whole tournament."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}", rating=10.0 - i * 0.5) for i in range(16)]

    tid = await _make_escalera(session_factory, organizer.id, rounds=4)
    for i in range(0, 16, 2):
        await _join_pair(session_factory, tid, players[i].id, players[i + 1].id)
    await _start(session_factory, tid)

    # Drain all matches: team1 always wins (deterministic).
    for _safety in range(20):
        ms = await _matches(session_factory, tid)
        scheduled = [m for m in ms if m.status == MatchStatus.scheduled]
        if not scheduled:
            break
        for m in scheduled:
            await _submit(session_factory, m.id, organizer.id, g1=6, g2=3)

    # Verify: for every match in every round, the two players in a side
    # are always the same fixed pair (partner_id-linked).
    t = await _tour(session_factory, tid)
    partner_of: dict[int, int] = {}
    for p in t.participants:
        if p.partner_id is not None:
            partner_of[p.user_id] = p.partner_id

    for m in t.matches:
        team1 = (m.team1_player1_id, m.team1_player2_id)
        team2 = (m.team2_player1_id, m.team2_player2_id)
        assert partner_of[team1[0]] == team1[1], f"team1 not partners: {team1}"
        assert partner_of[team2[0]] == team2[1], f"team2 not partners: {team2}"


@pytest.mark.asyncio
async def test_escalera_ladder_advance_for_teams(session_factory, make_user):
    """Winner pair moves up one court; loser pair moves down."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}", rating=10.0 - i * 0.5) for i in range(16)]

    tid = await _make_escalera(session_factory, organizer.id, rounds=4)
    for i in range(0, 16, 2):
        await _join_pair(session_factory, tid, players[i].id, players[i + 1].id)
    await _start(session_factory, tid)

    r1 = await _matches(session_factory, tid, round_no=1)
    c1, c2 = r1[0], r1[1]
    c1_winner_pair = _team(c1, 1)  # team1 wins below
    c1_loser_pair = _team(c1, 2)
    c2_winner_pair = _team(c2, 1)

    for m in r1:
        await _submit(session_factory, m.id, organizer.id, g1=6, g2=3)

    r2 = await _matches(session_factory, tid, round_no=2)
    assert len(r2) == 4

    court1_r2 = next(m for m in r2 if m.court_number == 1)
    court2_r2 = next(m for m in r2 if m.court_number == 2)

    # Court 1 R2: c1 winners (stay) + c2 winners (moved up)
    assert _team(court1_r2, 1) | _team(court1_r2, 2) == c1_winner_pair | c2_winner_pair
    # Court 2 R2: c1 losers (moved down) + c3 winners (moved up)
    c3 = next(m for m in r1 if m.court_number == 3)
    c3_winner_pair = _team(c3, 1)
    assert _team(court2_r2, 1) | _team(court2_r2, 2) == c1_loser_pair | c3_winner_pair


@pytest.mark.asyncio
async def test_escalera_leaderboard_court_value_plus_wins(session_factory, make_user):
    """Final score = (final-round court value) + (matches won across all rounds)."""
    organizer = await make_user(first_name="Org")
    # Deterministic: P0 strongest, P15 weakest.
    players = [await make_user(first_name=f"P{i}", rating=10.0 - i * 0.5) for i in range(16)]

    tid = await _make_escalera(session_factory, organizer.id, rounds=2)
    for i in range(0, 16, 2):
        await _join_pair(session_factory, tid, players[i].id, players[i + 1].id)
    await _start(session_factory, tid)

    # Score every match with team1 winning, then proceed to R2.
    r1 = await _matches(session_factory, tid, round_no=1)
    r1_winners: list[set[int]] = []
    for m in r1:
        r1_winners.append(_team(m, 1))
        await _submit(session_factory, m.id, organizer.id, g1=6, g2=3)

    r2 = await _matches(session_factory, tid, round_no=2)
    r2_winners: list[set[int]] = []
    for m in r2:
        r2_winners.append(_team(m, 1))
        await _submit(session_factory, m.id, organizer.id, g1=6, g2=3)

    lb = await _leaderboard(session_factory, tid)
    points = {e.user.id: e.points for e in lb}

    # Each player's points = (final-court value, 1=4..4=1) + total wins.
    # Use the actual final-round court the player ended up on.
    final_round_matches = r2
    final_court_for: dict[int, int] = {}
    for m in final_round_matches:
        for uid in (m.team1_player1_id, m.team1_player2_id,
                    m.team2_player1_id, m.team2_player2_id):
            if uid is not None:
                final_court_for[uid] = m.court_number

    # Wins per player = count of rounds where they were on the winning side.
    wins_per_player: dict[int, int] = {}
    for w in r1_winners + r2_winners:
        for uid in w:
            wins_per_player[uid] = wins_per_player.get(uid, 0) + 1

    for uid, court_no in final_court_for.items():
        expected_value = 4 - court_no + 1  # 4 courts: court 1 → 4 pts, court 4 → 1 pt
        expected_total = expected_value + wins_per_player.get(uid, 0)
        assert points[uid] == expected_total, (
            f"player {uid}: expected {expected_total} (court_value {expected_value} + wins {wins_per_player.get(uid, 0)}), "
            f"got {points[uid]}"
        )

    # Both partners must have the exact same points.
    t = await _tour(session_factory, tid)
    for p in t.participants:
        if p.partner_id is not None:
            assert points[p.user_id] == points[p.partner_id], (
                f"partners {p.user_id} and {p.partner_id} must have equal points"
            )


@pytest.mark.asyncio
async def test_escalera_runs_to_completion(session_factory, make_user):
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}", rating=10.0 - i * 0.5) for i in range(16)]

    tid = await _make_escalera(session_factory, organizer.id, rounds=4)
    for i in range(0, 16, 2):
        await _join_pair(session_factory, tid, players[i].id, players[i + 1].id)
    await _start(session_factory, tid)

    for _safety in range(20):
        ms = await _matches(session_factory, tid)
        scheduled = [m for m in ms if m.status == MatchStatus.scheduled]
        if not scheduled:
            break
        for m in scheduled:
            await _submit(session_factory, m.id, organizer.id, g1=6, g2=3)

    t = await _tour(session_factory, tid)
    assert t.status == TournamentStatus.completed
    assert {m.round for m in t.matches} == {1, 2, 3, 4}
    # Each round: 4 matches (4 courts)
    for r in (1, 2, 3, 4):
        assert len([m for m in t.matches if m.round == r]) == 4
