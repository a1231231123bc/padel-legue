"""Organizer ends a tournament after the round being played now."""

from __future__ import annotations

import pytest

from app.models.tournament import (
    MatchStatus,
    Tournament,
    TournamentFormat,
    TournamentStatus,
)
from app.repositories.tournament import TournamentRepository


async def _make(session_factory, organizer_id, fmt, *, rounds, players=8, courts=2):
    async with session_factory() as s:
        t = Tournament(
            title="finish-early",
            format=fmt,
            status=TournamentStatus.registration,
            date="2026-12-01",
            start_time="10:00",
            organizer_id=organizer_id,
            venue_name="Court X",
            courts_count=courts,
            min_level="D-",
            max_level="C+",
            format_settings={"rounds": rounds, "target_games": 21},
            max_participants=players,
        )
        s.add(t)
        await s.commit()
        await s.refresh(t)
        return t.id


async def _setup(session_factory, make_user, fmt, *, rounds):
    organizer = await make_user(first_name="Org")
    players = [await make_user(first_name=f"P{i}", rating=5.0 + i * 0.1) for i in range(8)]
    tid = await _make(session_factory, organizer.id, fmt, rounds=rounds)
    async with session_factory() as s:
        repo = TournamentRepository(s)
        for p in players:
            await repo.join(await repo.get(tid), p.id)
        await repo.start(await repo.get(tid))
    return organizer, tid


async def _tour(session_factory, tid):
    async with session_factory() as s:
        return await TournamentRepository(s).get(tid)


async def _play_round(session_factory, tid, organizer_id, round_no):
    t = await _tour(session_factory, tid)
    for m in [m for m in t.matches if m.round == round_no]:
        async with session_factory() as s:
            repo = TournamentRepository(s)
            await repo.submit_score(
                await repo.get_match(m.id), submitter_id=organizer_id,
                score_team1="21-10", score_team2="10-21", winner_team=1, force_complete=True,
            )


async def _finish(session_factory, tid):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        return await repo.finish_after_current_round(await repo.get(tid))


@pytest.mark.asyncio
async def test_americano_finish_mid_round_drops_later_rounds(session_factory, make_user):
    organizer, tid = await _setup(session_factory, make_user, TournamentFormat.americano, rounds=5)
    await _play_round(session_factory, tid, organizer.id, 1)

    # Round 2 is in progress: one match done, one not.
    t = await _tour(session_factory, tid)
    r2 = sorted([m for m in t.matches if m.round == 2], key=lambda m: m.match_number)
    async with session_factory() as s:
        repo = TournamentRepository(s)
        await repo.submit_score(
            await repo.get_match(r2[0].id), submitter_id=organizer.id,
            score_team1="21-5", score_team2="5-21", winner_team=1, force_complete=True,
        )

    t, last_round = await _finish(session_factory, tid)
    assert last_round == 2
    assert t.status == TournamentStatus.active
    t = await _tour(session_factory, tid)
    assert max(m.round for m in t.matches) == 2
    assert t.format_settings["rounds"] == 2

    # Finishing the last match of round 2 completes the tournament.
    async with session_factory() as s:
        repo = TournamentRepository(s)
        await repo.submit_score(
            await repo.get_match(r2[1].id), submitter_id=organizer.id,
            score_team1="21-5", score_team2="5-21", winner_team=1, force_complete=True,
        )
    t = await _tour(session_factory, tid)
    assert t.status == TournamentStatus.completed


@pytest.mark.asyncio
async def test_mexicano_finish_between_rounds_completes_now(session_factory, make_user):
    organizer, tid = await _setup(session_factory, make_user, TournamentFormat.mexicano, rounds=6)
    await _play_round(session_factory, tid, organizer.id, 1)
    # Round 2 was generated and nothing is played yet, so round 2 is current.
    t, last_round = await _finish(session_factory, tid)
    assert last_round == 2
    assert t.status == TournamentStatus.active

    await _play_round(session_factory, tid, organizer.id, 2)
    t = await _tour(session_factory, tid)
    assert t.status == TournamentStatus.completed
    assert {m.round for m in t.matches} == {1, 2}
    assert all(m.status == MatchStatus.completed for m in t.matches)


@pytest.mark.asyncio
async def test_untouched_next_round_counts_as_current(session_factory, make_user):
    organizer, tid = await _setup(session_factory, make_user, TournamentFormat.americano, rounds=4)
    await _play_round(session_factory, tid, organizer.id, 1)
    await _play_round(session_factory, tid, organizer.id, 2)
    await _play_round(session_factory, tid, organizer.id, 3)
    # Round 4 is not started yet, but it is the current round, so it is kept.
    t, last_round = await _finish(session_factory, tid)
    assert last_round == 4
    assert t.status == TournamentStatus.active


@pytest.mark.asyncio
async def test_finish_rejected_when_not_active(session_factory, make_user):
    organizer = await make_user(first_name="Org")
    tid = await _make(session_factory, organizer.id, TournamentFormat.americano, rounds=3)
    with pytest.raises(ValueError):
        await _finish(session_factory, tid)
