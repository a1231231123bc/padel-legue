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
from app.routers import tournaments as routes
from app.schemas.tournament import LevelGroupInput, SubmitScoreRequest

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


def _round(t, no, group=None):
    return sorted((m for m in t.matches if m.round == no and m.group_no == group), key=lambda m: m.court_number)


def _lineup(matches):
    return [_pairs(m) for m in matches]


LADDERS = [(F.mexicano, 8, 2), (F.king_of_court, 8, 2), (F.escalera, 16, 4)]


@pytest.mark.parametrize("fmt, players, courts", LADDERS)
async def test_ladder_result_of_a_past_round_is_corrected(session_factory, make_user, fmt, players, courts):
    users = [await make_user() for _ in range(players)]
    tid = await _game(session_factory, users, fmt=fmt, courts=courts)
    t = await _call(session_factory, tid, "start")
    for no in (1, 2):
        for m in _round(await _get(session_factory, tid), no):
            await _score(session_factory, m.id, 11, 5)
    t = await _get(session_factory, tid)
    drawn = [_lineup(_round(t, no)) for no in (1, 2, 3)]
    wrong = _round(t, 1)[0]
    before = {e.user.id: e.points for e in TournamentRepository(None).compute_leaderboard(t)}

    await _score(session_factory, wrong.id, 3, 11, fix=True)

    t = await _get(session_factory, tid)
    assert [_lineup(_round(t, no)) for no in (1, 2, 3)] == drawn  # nobody is moved
    assert max(m.round for m in t.matches) == 3
    after = {e.user.id: e.points for e in TournamentRepository(None).compute_leaderboard(t)}
    assert after[wrong.team2_player1_id] > before[wrong.team2_player1_id]
    assert after[wrong.team1_player1_id] < before[wrong.team1_player1_id]
    games = await _players(session_factory)
    assert all(games[u.id][1] == 2 for u in users)
    assert sum(g[2] for g in games.values()) == players  # still one win per match and winner


@pytest.mark.parametrize("fmt, players, courts", LADDERS)
async def test_a_corrected_result_can_redraw_the_untouched_round(session_factory, make_user, fmt, players, courts):
    async def play(first):
        """Play round 1; ``first`` is the score of its first match."""
        tid = await _game(session_factory, users, fmt=fmt, courts=courts)
        ms = _round(await _call(session_factory, tid, "start"), 1)
        await _score(session_factory, ms[0].id, *first)
        for m in ms[1:]:
            await _score(session_factory, m.id, 11, 5)
        return tid, ms[0].id

    async def by_court(tid):
        return [
            {m.team1_player1_id, m.team1_player2_id, m.team2_player1_id, m.team2_player2_id}
            for m in _round(await _get(session_factory, tid), 2)
        ]

    users = [await make_user() for _ in range(players)]
    tid, first_id = await play((11, 2))
    old = await by_court(tid)
    await _redraw(session_factory, first_id, 2, 11)
    new = await by_court(tid)
    t = await _get(session_factory, tid)
    assert new != old and len(new) == courts
    assert {m.status for m in _round(t, 2)} == {MatchStatus.scheduled}
    if fmt != F.mexicano:  # the real winners of court 1 stay on court 1
        first = _round(t, 1)[0]
        assert {first.team2_player1_id, first.team2_player2_id} <= new[0]

    # A score in round 2 fixes its pairs.
    await _score(session_factory, _round(t, 2)[0].id, 11, 5)
    with pytest.raises(ValueError, match="уже внесён счёт"):
        await _redraw(session_factory, first_id, 11, 2)
    [kept] = [m for m in (await _get(session_factory, tid)).matches if m.id == first_id]
    assert kept.winner_team == 2
    assert await by_court(tid) == new


async def _redraw(session_factory, match_id, one, two):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        await repo.submit_score(
            await repo.get_match(match_id), submitter_id=1,
            score_team1=f"{one}-{two}", score_team2=f"{two}-{one}", winner_team=1 if one > two else 2,
            force_complete=True, allow_correction=True, redraw_next=True,
        )


async def test_redraw_stays_inside_the_level_group(session_factory, make_user):
    users = [await make_user() for _ in range(16)]
    tid = await _game(session_factory, users)
    await _call(session_factory, tid, "set_setup", pairs=[], groups=[
        LevelGroupInput(name="A", format=F.king_of_court, court_numbers=[3, 4], rounds=4,
                        user_ids=[u.id for u in users[:8]]),
        LevelGroupInput(name="B", format=F.mexicano, court_numbers=[1, 2], rounds=4,
                        user_ids=[u.id for u in users[8:]]),
    ])
    t = await _call(session_factory, tid, "start")
    for m in t.matches:
        await _score(session_factory, m.id, 11, 5)
    t = await _get(session_factory, tid)
    other = {m.id for m in t.matches if m.group_no == 2}
    first = _round(t, 1, 1)[0]
    await _redraw(session_factory, first.id, 5, 11)
    t = await _get(session_factory, tid)
    assert {m.id for m in t.matches if m.group_no == 2} == other
    assert [m.court_number for m in _round(t, 2, 1)] == [3, 4]
    top = _round(t, 2, 1)[0]
    assert {first.team2_player1_id, first.team2_player2_id} <= {
        top.team1_player1_id, top.team1_player2_id, top.team2_player1_id, top.team2_player2_id}


async def test_a_finished_ladder_is_corrected_without_new_rounds(session_factory, make_user):
    users = [await make_user() for _ in range(8)]
    tid = await _game(session_factory, users, fmt=F.mexicano, courts=2)
    for m in _round(await _call(session_factory, tid, "start"), 1):
        await _score(session_factory, m.id, 21, 10)
    await _call(session_factory, tid, "finish_after_current_round")
    for m in _round(await _get(session_factory, tid), 2):
        await _score(session_factory, m.id, 21, 10)
    t = await _get(session_factory, tid)
    assert t.status == TournamentStatus.completed
    await _score(session_factory, _round(t, 2)[0].id, 10, 21, fix=True)
    with pytest.raises(ValueError, match="заново"):
        await _redraw(session_factory, _round(t, 1)[0].id, 10, 21)
    t = await _get(session_factory, tid)
    assert (t.status, max(m.round for m in t.matches)) == (TournamentStatus.completed, 2)


async def test_bracket_results_stay_final(session_factory, make_user):
    users = [await make_user() for _ in range(8)]
    t = await _call(session_factory, await _game(session_factory, users, fmt=F.single_elimination, courts=2), "start")
    first = t.matches[0]
    await _score(session_factory, first.id, 6, 4)
    with pytest.raises(ValueError, match="нельзя исправить"):
        await _score(session_factory, first.id, 4, 6, fix=True)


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


@pytest.mark.parametrize("fmt, reminded", [(F.single_elimination, True), (F.round_robin, False)])
async def test_reminder_uses_club_time_and_only_for_brackets(
    session_factory, make_user, monkeypatch, fmt, reminded
):
    monkeypatch.setattr(scheduler, "AsyncSessionFactory", session_factory)
    users = [await make_user() for _ in range(8)]
    start = datetime.now(tournament_tz()) + timedelta(minutes=15)
    tid = await _game(session_factory, users, fmt=fmt, courts=2, start=start)
    await _call(session_factory, tid, "start")
    async with session_factory() as s:
        for m in (await TournamentRepository(s).get(tid)).matches:
            m.scheduled_time = start.strftime("%H:%M:%S")
        await s.commit()
    await scheduler._send_match_reminders()
    await scheduler._send_match_reminders()
    sent = [r.payload["chat_id"] for r in await _bot_messages(session_factory)]
    assert sorted(sent) == (sorted(u.telegram_id for u in users) if reminded else [])


async def _bot_messages(session_factory):
    async with session_factory() as s:
        return list(await s.scalars(select(Outbox).order_by(Outbox.id)))


@pytest.mark.parametrize("last", ["score", "walkover", "finish early"])
async def test_the_bot_writes_only_at_the_start_and_at_the_end(session_factory, make_user, last):
    users = [await make_user() for _ in range(8)]
    tid = await _game(session_factory, users, courts=2)

    async def api(endpoint, *args, **kwargs):
        async with session_factory() as s:
            me = await s.get(User, users[0].id)
            await endpoint(tid, *args, background_tasks=None, db=s, current_user=me, **kwargs)
            await s.commit()

    def score(one, two):
        return SubmitScoreRequest(score_team1=str(one), score_team2=str(two), winner_team=1 if one > two else 2)

    await api(routes.start_tournament, body=None)
    matches = sorted((await _get(session_factory, tid)).matches, key=lambda m: (m.round, m.match_number))
    if last == "finish early":
        await api(routes.submit_score, matches[0].id, score(6, 4))
        await api(routes.finish_after_current_round)
        matches = matches[:2]
    else:
        for m in matches[:-1]:
            await api(routes.submit_score, m.id, score(6, 4))
    assert len(await _bot_messages(session_factory)) == 8  # the start, one each

    if last == "walkover":
        await api(routes.declare_walkover, matches[-1].id, routes._WalkoverRequest(winner_team=1))
    else:
        await api(routes.submit_score, matches[-1].id, score(6, 4))
    assert (await _get(session_factory, tid)).status == TournamentStatus.completed
    if last != "walkover":  # correcting a result after the end stays quiet too
        await api(routes.submit_score, matches[-1].id, score(4, 6))

    sent = await _bot_messages(session_factory)
    assert Counter(r.payload["chat_id"] for r in sent) == {u.telegram_id: 2 for u in users}
    assert all("Турнир завершен" in r.payload["text"] for r in sent[8:])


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
    ("12", "12", None, ("12-12", "12-12")),  # a draw
])
def test_score_as_people_type_it(one, two, winner, stored):
    assert normalize_score(one, two, winner) == stored


@pytest.mark.parametrize(("one", "two", "winner"), [
    ("6-4", "4-6", 2), ("6", "4", 2), ("6-4", "6-4", 1), ("6-4", "4", 1), ("шесть", "4", 1), ("6, 7", "4", 1),
    ("6", "4", None),
])
def test_score_that_makes_no_sense_is_refused(one, two, winner):
    with pytest.raises(ValueError):
        normalize_score(one, two, winner)


def _teams(m):
    return {
        frozenset((m.team1_player1_id, m.team1_player2_id)),
        frozenset((m.team2_player1_id, m.team2_player2_id)),
    }


async def test_a_finished_game_goes_on_with_one_more_round(session_factory, make_user):
    users = [await make_user() for _ in range(8)]
    tid = await _game(session_factory, users, courts=2, start=datetime.now())
    t = await _call(session_factory, tid, "start")
    for m in t.matches:
        await _score(session_factory, m.id, 6, 1)
    t = await _get(session_factory, tid)
    assert (t.status, max(m.round for m in t.matches)) == (TournamentStatus.completed, 3)

    t = await _call(session_factory, tid, "repeat_round", round_no=2, last_round=3)
    assert (t.status, t.completed_at) == (TournamentStatus.active, None)
    second, fourth = ([m for m in t.matches if m.round == r] for r in (2, 4))
    assert len(t.matches) == 8
    assert sorted((m.court_number, sorted(map(sorted, _teams(m)))) for m in fourth) == sorted(
        (m.court_number, sorted(map(sorted, _teams(m)))) for m in second
    )

    # A double tap comes with the old last round and must not add a fifth one.
    with pytest.raises(ValueError):
        await _call(session_factory, tid, "repeat_round", round_no=2, last_round=3)

    for m in fourth:
        await _score(session_factory, m.id, 6, 1)
    t = await _get(session_factory, tid)
    assert (t.status, len(t.matches)) == (TournamentStatus.completed, 8)
    board = TournamentRepository(None).compute_leaderboard(t)
    assert sum(e.wins + e.losses for e in board) == 8 * 4


async def test_a_round_is_added_to_one_level_group(session_factory, make_user):
    users = [await make_user() for _ in range(16)]
    tid = await _game(session_factory, users, courts=4, start=datetime.now())
    groups = [
        LevelGroupInput(name=n, format=F.round_robin, court_numbers=c, user_ids=[u.id for u in part])
        for n, c, part in (("A", [1, 2], users[:8]), ("B", [3, 4], users[8:]))
    ]
    await _call(session_factory, tid, "set_setup", groups=groups, pairs=[])
    await _call(session_factory, tid, "start")
    t = await _call(session_factory, tid, "repeat_round", round_no=1, last_round=3, group_no=2)
    assert Counter((m.group_no, m.round) for m in t.matches if m.round == 4) == {(2, 4): 2}


@pytest.mark.parametrize(("fmt", "ago", "round_no"), [
    (F.mexicano, timedelta(0), 1),
    (F.round_robin, timedelta(days=2), 1),
    (F.round_robin, timedelta(0), 9),
])
async def test_a_round_is_not_added(session_factory, make_user, fmt, ago, round_no):
    users = [await make_user() for _ in range(8)]
    tid = await _game(session_factory, users, fmt=fmt, courts=2, start=datetime.now() - ago)
    t = await _call(session_factory, tid, "start")
    last = max(m.round for m in t.matches)
    with pytest.raises(ValueError):
        await _call(session_factory, tid, "repeat_round", round_no=round_no, last_round=last)
    assert len((await _get(session_factory, tid)).matches) == len(t.matches)


@pytest.mark.parametrize("scored", [0, 1])
async def test_a_game_ends_when_its_last_round_was_not_played(session_factory, make_user, scored):
    users = [await make_user() for _ in range(8)]
    tid = await _game(session_factory, users, courts=2, start=datetime.now())
    t = await _call(session_factory, tid, "start")
    for m in t.matches:
        await _score(session_factory, m.id, 6, 1)
    t = await _call(session_factory, tid, "repeat_round", round_no=2, last_round=3)
    added = sorted((m for m in t.matches if m.round == 4), key=lambda m: m.match_number)
    for m in added[:scored]:
        await _score(session_factory, m.id, 6, 1)
    players = await _players(session_factory)

    async with session_factory() as s:
        me = await s.get(User, users[0].id)
        me.role = "admin"
        before = len(list(await s.scalars(select(Outbox))))
        await routes.finish_now(tid, db=s, current_user=me)
        await s.commit()
    t = await _get(session_factory, tid)
    assert (t.status, len(t.matches)) == (TournamentStatus.completed, 6 + scored)
    assert t.completed_at is not None
    assert all(m.status == MatchStatus.completed for m in t.matches)
    assert await _players(session_factory) == players  # ratings stay as they were
    assert len(await _bot_messages(session_factory)) == before + 8


async def test_a_game_without_scores_is_not_finished(session_factory, make_user):
    users = [await make_user() for _ in range(8)]
    tid = await _game(session_factory, users, courts=2, start=datetime.now())
    await _call(session_factory, tid, "start")
    with pytest.raises(ValueError):
        await _call(session_factory, tid, "finish_without_unplayed")
    assert len((await _get(session_factory, tid)).matches) == 6
