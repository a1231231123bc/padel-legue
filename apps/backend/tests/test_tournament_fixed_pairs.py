"""A fixed-pairs evening (round robin) from the draw to the final table."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

import app.scheduler as scheduler
from app.domains.tournaments.score import normalize_score
from app.domains.tournaments.timeutil import tournament_tz
from app.models.outbox import Outbox
from app.models.tournament import (
    MatchStatus,
    ParticipantStatus,
    Tournament,
    TournamentFormat,
    TournamentParticipant,
    TournamentStatus,
)
from app.models.user import User
from app.repositories.tournament import TournamentRepository
from app.repositories.user import UserRepository
from app.schemas.tournament import LevelGroupInput

F = TournamentFormat


async def _game(session_factory, users, *, fmt=F.round_robin, courts=4, start=None):
    start = start or datetime(2026, 12, 23, 18, 45)
    async with session_factory() as s:
        t = Tournament(
            title="Fixed pairs", format=fmt, status=TournamentStatus.registration,
            date=start.strftime("%Y-%m-%d"), start_time=start.strftime("%H:%M:%S"),
            organizer_id=users[0].id, venue_name="Padel Park", courts_count=courts,
            format_settings={}, max_participants=courts * 4,
        )
        s.add(t)
        await s.flush()
        s.add_all(
            TournamentParticipant(tournament_id=t.id, user_id=u.id, status=ParticipantStatus.confirmed.value)
            for u in users
        )
        await s.commit()
        return t.id


async def _get(session_factory, tid):
    async with session_factory() as s:
        return await TournamentRepository(s).get(tid)


async def _call(session_factory, tid, method, *args, **kwargs):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        await getattr(repo, method)(await repo.get(tid), *args, **kwargs)
    return await _get(session_factory, tid)


async def _score(session_factory, match_id, one, two, *, fix=False):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        await repo.submit_score(
            await repo.get_match(match_id), submitter_id=1,
            score_team1=f"{one}-{two}", score_team2=f"{two}-{one}",
            winner_team=1 if one > two else 2, force_complete=True, allow_correction=fix,
        )


async def _players(session_factory):
    async with session_factory() as s:
        return {
            u.id: (round(u.rating, 3), u.games_count, u.wins_count)
            for u in await s.scalars(select(User))
        }


def _pairs(m):
    return (
        frozenset((m.team1_player1_id, m.team1_player2_id)),
        frozenset((m.team2_player1_id, m.team2_player2_id)),
    )


@pytest.mark.parametrize(("players", "rounds"), [(4, 1), (6, 3), (8, 3), (10, 5), (12, 5), (14, 7), (16, 7)])
async def test_rounds_fill_the_courts_and_every_pair_meets_once(session_factory, make_user, players, rounds):
    users = [await make_user(first_name=f"P{i}") for i in range(players)]
    t = await _call(session_factory, await _game(session_factory, users), "start")

    n = players // 2
    assert len({m.round for m in t.matches}) == rounds
    assert set(Counter(frozenset(_pairs(m)) for m in t.matches).values()) == {1}
    assert len(t.matches) == n * (n - 1) // 2
    for r in range(1, rounds + 1):
        now = [m for m in t.matches if m.round == r]
        assert [m.court_number for m in sorted(now, key=lambda m: m.match_number)] == list(range(1, len(now) + 1))
        on_court = [p for m in now for p in _pairs(m)]
        assert len(on_court) == len(set(on_court))


async def test_odd_number_of_players_cannot_start(session_factory, make_user):
    users = [await make_user() for _ in range(15)]
    with pytest.raises(ValueError, match="чётное число игроков, сейчас 15"):
        await _call(session_factory, await _game(session_factory, users), "start")


async def test_hand_picked_pairs_play_together_and_the_evening_can_end_early(session_factory, make_user):
    users = [await make_user() for _ in range(16)]
    tid = await _game(session_factory, users)
    picked = [(users[0].id, users[9].id), (users[1].id, users[4].id)]
    await _call(session_factory, tid, "set_setup", groups=[], pairs=picked)
    t = await _call(session_factory, tid, "start")
    for pair in map(frozenset, picked):
        assert sum(pair in _pairs(m) for m in t.matches) == 7

    for r in (1, 2):
        for m in [m for m in t.matches if m.round == r]:
            await _score(session_factory, m.id, 6, 4)
    t = await _call(session_factory, tid, "finish_after_current_round")
    assert (t.status, len(t.matches)) == (TournamentStatus.active, 12)
    for m in [m for m in t.matches if m.round == 3]:
        await _score(session_factory, m.id, 6, 4)
    t = await _get(session_factory, tid)
    assert t.status == TournamentStatus.completed
    assert sum(e.points for e in TournamentRepository(None).compute_leaderboard(t)) == 12 * 2 * 3


async def test_a_wrong_result_is_corrected_with_the_ratings(session_factory, make_user):
    users = [await make_user() for _ in range(4)]
    before = await _players(session_factory)
    tid = await _game(session_factory, users, courts=1)
    [m] = (await _call(session_factory, tid, "start")).matches

    await _score(session_factory, m.id, 4, 6)
    with pytest.raises(ValueError):
        await _score(session_factory, m.id, 6, 4)  # players can't rewrite a result
    await _score(session_factory, m.id, 6, 4, fix=True)

    after = await _players(session_factory)
    for uid in (m.team1_player1_id, m.team1_player2_id):
        assert after[uid][0] > before[uid][0]
        assert after[uid][1:] == (1, 1)
    for uid in (m.team2_player1_id, m.team2_player2_id):
        assert after[uid][0] < before[uid][0]
        assert after[uid][1:] == (1, 0)


async def test_ladder_results_stay_final(session_factory, make_user):
    users = [await make_user() for _ in range(8)]
    t = await _call(session_factory, await _game(session_factory, users, fmt=F.mexicano, courts=2), "start")
    await _score(session_factory, t.matches[0].id, 21, 10)
    with pytest.raises(ValueError, match="нельзя исправить"):
        await _score(session_factory, t.matches[0].id, 10, 21, fix=True)


async def test_walkover_gives_the_winners_their_points(session_factory, make_user):
    users = [await make_user() for _ in range(4)]
    tid = await _game(session_factory, users, courts=1)
    [m] = (await _call(session_factory, tid, "start")).matches
    async with session_factory() as s:
        repo = TournamentRepository(s)
        await repo.walkover(await repo.get_match(m.id), winner_team=2, submitter_id=users[0].id)
    table = TournamentRepository(None).compute_leaderboard(await _get(session_factory, tid))
    assert {e.user.id: e.points for e in table} == {
        m.team1_player1_id: 0, m.team1_player2_id: 0, m.team2_player1_id: 3, m.team2_player2_id: 3,
    }


async def test_groups_end_early_each_on_its_own_round(session_factory, make_user):
    users = [await make_user() for _ in range(16)]
    tid = await _game(session_factory, users)
    await _call(session_factory, tid, "set_setup", pairs=[], groups=[
        LevelGroupInput(name="D", format=F.round_robin, court_numbers=[1, 2], user_ids=[u.id for u in users[:8]]),
        LevelGroupInput(name="C", format=F.mexicano, court_numbers=[3, 4], rounds=6, user_ids=[u.id for u in users[8:]]),
    ])
    t = await _call(session_factory, tid, "start")
    for r in (1, 2):  # the second group is two rounds ahead
        t = await _get(session_factory, tid)
        for m in [m for m in t.matches if m.group_no == 2 and m.round == r]:
            await _score(session_factory, m.id, 21, 10)

    t = await _call(session_factory, tid, "finish_after_current_round")
    assert {(m.group_no, m.round) for m in t.matches} == {(1, 1), (2, 1), (2, 2), (2, 3)}
    for m in [m for m in t.matches if m.status != MatchStatus.completed]:
        await _score(session_factory, m.id, 21, 10)
    t = await _get(session_factory, tid)
    assert t.status == TournamentStatus.completed
    assert max(m.round for m in t.matches) == 3


async def test_reminder_uses_club_time_and_skips_later_rounds(session_factory, make_user, monkeypatch):
    monkeypatch.setattr(scheduler, "AsyncSessionFactory", session_factory)
    users = [await make_user() for _ in range(8)]
    start = datetime.now(tournament_tz()) + timedelta(minutes=15)
    tid = await _game(session_factory, users, courts=2, start=start)
    t = await _call(session_factory, tid, "start")
    async with session_factory() as s:  # a later round planned for the same minute
        for m in (await TournamentRepository(s).get(tid)).matches:
            m.scheduled_time = start.strftime("%H:%M:%S")
        await s.commit()
    await scheduler._send_match_reminders()
    await scheduler._send_match_reminders()
    async with session_factory() as s:
        sent = [r.payload["chat_id"] for r in await s.scalars(select(Outbox))]
    assert sorted(sent) == sorted(u.telegram_id for u in users)
    assert len({m.round for m in t.matches}) == 3


async def test_adding_a_known_player_keeps_their_rating(session_factory, make_user):
    known = await make_user(username="Player_One", level="C", rating=3.9)
    await make_user(telegram_id=-7, username="player_one")  # added by hand before signing in
    async with session_factory() as s:
        found, created = await UserRepository(s).get_or_create_manual_participant(
            username="@player_one", name=None, level="D+"
        )
    assert (found.id, found.level, found.rating, created) == (known.id, "C", 3.9, False)


@pytest.mark.parametrize(("one", "two", "winner", "stored"), [
    ("6", "4", 1, ("6-4", "4-6")),
    ("6-4", "4-6", 1, ("6-4", "4-6")),
    ("4:6, 7:5, 3:6", "6:4, 5:7, 6:3", 2, ("4-6, 7-5, 3-6", "6-4, 5-7, 6-3")),
    ("6, 7", "4, 5", 1, ("6-4, 7-5", "4-6, 5-7")),
    ("5", "5", 2, ("5-5", "5-5")),  # time ran out, the organizer decides
])
def test_score_as_people_type_it(one, two, winner, stored):
    assert normalize_score(one, two, winner) == stored


@pytest.mark.parametrize(("one", "two", "winner"), [
    ("6-4", "4-6", 2), ("6", "4", 2), ("6-4", "6-4", 1), ("6-4", "4", 1), ("шесть", "4", 1), ("6, 7", "4", 1),
])
def test_score_that_makes_no_sense_is_refused(one, two, winner):
    with pytest.raises(ValueError):
        normalize_score(one, two, winner)
