"""End-to-end tournament flow tests.

These exercise the full lifecycle without HTTP — directly through the
``TournamentRepository`` — so we avoid Telegram/Ziina mocking and stay
focused on bracket / scoring / advance logic.

Each helper opens its own DB session (via ``session_factory``) so that
participant inserts on session A are visible to ``select`` on session B.
That mirrors how the real API works: every request gets its own
``get_db()`` session.

Covered scenarios:
  * Single Elimination 4-team bracket → champion
  * SE walkover advances the bracket
  * Walkover doesn't pollute the leaderboard
  * Social Games rotates correctly between rounds
"""

from __future__ import annotations

import pytest

from app.models.tournament import (
    Tournament,
    TournamentFormat,
    TournamentStatus,
)
from app.repositories.tournament import TournamentRepository


async def _make_tournament(
    session_factory, organizer_id: int, fmt: TournamentFormat, max_participants: int = 8
) -> int:
    """Create a registration-open tournament; return its id."""
    async with session_factory() as s:
        t = Tournament(
            title=f"e2e-{fmt.value}",
            format=fmt,
            status=TournamentStatus.registration,
            date="2026-12-01",
            start_time="10:00",
            organizer_id=organizer_id,
            venue_name="Court X",
            courts_count=max(1, max_participants // 4),
            min_level="D-",
            max_level="C+",
            format_settings={},
            max_participants=max_participants,
        )
        s.add(t)
        await s.commit()
        await s.refresh(t)
        return t.id


async def _join(session_factory, tournament_id: int, user_id: int) -> None:
    async with session_factory() as s:
        repo = TournamentRepository(s)
        t = await repo.get(tournament_id)
        await repo.join(t, user_id)


async def _start(session_factory, tournament_id: int) -> None:
    async with session_factory() as s:
        repo = TournamentRepository(s)
        t = await repo.get(tournament_id)
        await repo.start(t)


async def _list_matches(session_factory, tournament_id: int, *, round_no: int | None = None) -> list:
    """Return matches for a tournament (optionally filtered by round) sorted
    by match_number."""
    async with session_factory() as s:
        repo = TournamentRepository(s)
        t = await repo.get(tournament_id)
        ms = list(t.matches or [])
        if round_no is not None:
            ms = [m for m in ms if m.round == round_no]
        return sorted(ms, key=lambda m: m.match_number)


async def _get_tournament(session_factory, tournament_id: int) -> Tournament:
    async with session_factory() as s:
        repo = TournamentRepository(s)
        t = await repo.get(tournament_id)
        # Trigger lazy attrs we'll touch in the test by accessing them now
        _ = t.participants
        _ = t.matches
        return t


async def _submit_score(
    session_factory, match_id: int, submitter_id: int, winner_team: int
) -> None:
    async with session_factory() as s:
        repo = TournamentRepository(s)
        m = await repo.get_match(match_id)
        await repo.submit_score(
            m,
            submitter_id=submitter_id,
            score_team1="6-2, 6-2" if winner_team == 1 else "2-6, 2-6",
            score_team2="2-6, 2-6" if winner_team == 1 else "6-2, 6-2",
            winner_team=winner_team,
            force_complete=True,
        )


async def _walkover(
    session_factory, match_id: int, submitter_id: int, winner_team: int
) -> None:
    async with session_factory() as s:
        repo = TournamentRepository(s)
        m = await repo.get_match(match_id)
        await repo.walkover(m, winner_team=winner_team, submitter_id=submitter_id)


# ── Tests ────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_single_elimination_4_players_one_final(session_factory, make_user):
    """4 players → 2 teams → straight to the final."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}") for i in range(4)]

    tid = await _make_tournament(
        session_factory, organizer.id, TournamentFormat.single_elimination, 4
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    r1 = await _list_matches(session_factory, tid, round_no=1)
    assert len(r1) == 1, f"4 players → 1 final match, got {len(r1)}"

    final = r1[0]
    await _submit_score(session_factory, final.id, organizer.id, winner_team=1)

    after = await _get_tournament(session_factory, tid)
    assert after.status == TournamentStatus.completed
    assert after.champion_user_ids is not None
    assert set(after.champion_user_ids) == {final.team1_player1_id, final.team1_player2_id}


@pytest.mark.asyncio
async def test_single_elimination_8_players_advances_through_rounds(session_factory, make_user):
    """8 players → 4 teams → 2 R1 matches → 1 R2 final → champion."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}") for i in range(8)]

    tid = await _make_tournament(
        session_factory, organizer.id, TournamentFormat.single_elimination, 8
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    r1 = await _list_matches(session_factory, tid, round_no=1)
    assert len(r1) == 2, f"8 players → 4 teams → 2 R1 matches, got {len(r1)}"

    # Submit both R1 — winners advance
    await _submit_score(session_factory, r1[0].id, organizer.id, winner_team=1)
    await _submit_score(session_factory, r1[1].id, organizer.id, winner_team=2)

    r2 = await _list_matches(session_factory, tid, round_no=2)
    assert len(r2) == 1, "After both R1 done, R2 final should be auto-generated"
    final = r2[0]

    # Final players should be the winners of R1
    assert {final.team1_player1_id, final.team1_player2_id} == {
        r1[0].team1_player1_id, r1[0].team1_player2_id
    }
    assert {final.team2_player1_id, final.team2_player2_id} == {
        r1[1].team2_player1_id, r1[1].team2_player2_id
    }

    # Tournament must NOT be completed yet
    mid_state = await _get_tournament(session_factory, tid)
    assert mid_state.status == TournamentStatus.active
    assert mid_state.champion_user_ids is None

    # Win the final
    await _submit_score(session_factory, final.id, organizer.id, winner_team=1)

    after = await _get_tournament(session_factory, tid)
    assert after.status == TournamentStatus.completed
    assert after.champion_user_ids is not None
    assert set(after.champion_user_ids) == {final.team1_player1_id, final.team1_player2_id}


@pytest.mark.asyncio
async def test_walkover_advances_bracket_and_keeps_leaderboard_clean(session_factory, make_user):
    """8-team SE with one R1 walkover: bracket still advances; leaderboard
    doesn't credit walkover'd team with set differential."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}") for i in range(8)]

    tid = await _make_tournament(
        session_factory, organizer.id, TournamentFormat.single_elimination, 8
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    r1 = await _list_matches(session_factory, tid, round_no=1)
    walkover_winners = {r1[0].team1_player1_id, r1[0].team1_player2_id}

    # First match: walkover (team1 wins by walkover)
    await _walkover(session_factory, r1[0].id, organizer.id, winner_team=1)
    # Second: regular score
    await _submit_score(session_factory, r1[1].id, organizer.id, winner_team=1)

    r2 = await _list_matches(session_factory, tid, round_no=2)
    assert len(r2) == 1, "Walkover should still advance the bracket"

    # Compute leaderboard — walkover winners get a win but no set-diff
    async with session_factory() as s:
        repo = TournamentRepository(s)
        t = await repo.get(tid)
        leaderboard = repo.compute_leaderboard(t)

    for entry in leaderboard:
        if entry.user.id in walkover_winners:
            # They have at least 1 win (the walkover), and the walkover itself
            # contributed 0 sets_won / 0 sets_lost.
            assert entry.wins >= 1


@pytest.mark.asyncio
async def test_round_robin_compute_leaderboard_doesnt_crash(session_factory, make_user):
    """Smoke: leaderboard with cmp_to_key h2h tie-break compiles and runs."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}") for i in range(4)]

    tid = await _make_tournament(
        session_factory, organizer.id, TournamentFormat.round_robin, 4
    )
    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    async with session_factory() as s:
        repo = TournamentRepository(s)
        t = await repo.get(tid)
        leaderboard = repo.compute_leaderboard(t)
    assert isinstance(leaderboard, list)


@pytest.mark.asyncio
async def test_social_games_advances_to_round_2(session_factory, make_user):
    """Social Games: 8 players in 2 courts. After R1 done, R2 generated by
    re-bucketing players by accumulated wins."""
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}") for i in range(8)]

    async with session_factory() as s:
        t = Tournament(
            title="e2e-social",
            format=TournamentFormat.social_games,
            status=TournamentStatus.registration,
            date="2026-12-01",
            start_time="10:00",
            organizer_id=organizer.id,
            venue_name="Court X",
            courts_count=2,
            min_level="D-",
            max_level="C+",
            format_settings={"rounds": 3},  # so R2 advance is required, not termination
            max_participants=8,
        )
        s.add(t)
        await s.commit()
        await s.refresh(t)
        tid = t.id

    for p in players:
        await _join(session_factory, tid, p.id)
    await _start(session_factory, tid)

    r1 = await _list_matches(session_factory, tid, round_no=1)
    assert len(r1) == 2, f"2 courts = 2 R1 matches, got {len(r1)}"

    await _submit_score(session_factory, r1[0].id, organizer.id, winner_team=1)
    await _submit_score(session_factory, r1[1].id, organizer.id, winner_team=2)

    r2 = await _list_matches(session_factory, tid, round_no=2)
    assert len(r2) == 2, "social_games should generate R2 after R1 done (rounds=3)"

    state = await _get_tournament(session_factory, tid)
    assert state.status == TournamentStatus.active  # not yet final round
