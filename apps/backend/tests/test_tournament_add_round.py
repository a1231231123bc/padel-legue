"""«Добавить раунд» in the formats that draw the pairs themselves."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta

import pytest

from app.models.tournament import MatchStatus, Tournament, TournamentFormat, TournamentStatus
from app.models.user import User
from app.repositories.tournament import TournamentRepository
from app.routers import tournaments as routes
from app.schemas.tournament import AddRoundRequest, LevelGroupInput
from tests.test_tournament_fixed_pairs import _call, _game, _get, _score

F = TournamentFormat
DRAWN = [F.mexicano, F.king_of_court, F.americano]


async def _started(session_factory, users, fmt, *, rounds=3, courts=2, ago=timedelta(0), **settings):
    tid = await _game(session_factory, users, fmt=fmt, courts=courts, start=datetime.now() - ago)
    async with session_factory() as s:
        t = await s.get(Tournament, tid)
        t.format_settings = {"rounds": rounds, "target_games": 21, **settings}
        await s.commit()
    await _call(session_factory, tid, "start")
    return tid


async def _play(session_factory, tid, *, rounds=None, group_no=None):
    """Score everything there is to play, in the given rounds or until the end."""
    while True:
        t = await _get(session_factory, tid)
        todo = [
            m for m in sorted(t.matches, key=lambda m: (m.round, m.match_number))
            if m.status == MatchStatus.scheduled
            and (rounds is None or m.round in rounds)
            and (group_no is None or m.group_no == group_no)
        ]
        if not todo:
            return t
        await _score(session_factory, todo[0].id, 21, 5 + todo[0].match_number)


def _players(matches):
    return [
        p for m in matches
        for p in (m.team1_player1_id, m.team1_player2_id, m.team2_player1_id, m.team2_player2_id)
    ]


@pytest.mark.parametrize("fmt", DRAWN)
async def test_a_finished_game_gets_one_more_round(session_factory, make_user, fmt):
    users = [await make_user(first_name=f"P{i}") for i in range(8)]
    tid = await _started(session_factory, users, fmt)
    before = await _play(session_factory, tid)
    assert (before.status, max(m.round for m in before.matches)) == (TournamentStatus.completed, 3)
    old = {m.id: (_players([m]), m.score_team1) for m in before.matches}

    t = await _call(session_factory, tid, "add_round", total=4)
    assert (t.status, t.completed_at) == (TournamentStatus.active, None)
    new = [m for m in t.matches if m.round == 4]
    assert sorted(_players(new)) == sorted(u.id for u in users)
    assert sorted(m.court_number for m in new) == [1, 2]
    assert {m.id: (_players([m]), m.score_team1) for m in t.matches if m.round < 4} == old

    with pytest.raises(ValueError):  # a double tap
        await _call(session_factory, tid, "add_round", total=4)

    t = await _play(session_factory, tid)
    assert (t.status, len(t.matches)) == (TournamentStatus.completed, 8)
    board = TournamentRepository(None).compute_leaderboard(t)
    assert sum(e.wins + e.losses for e in board) == 8 * 4


@pytest.mark.parametrize("fmt", [F.mexicano, F.king_of_court])
async def test_a_round_added_while_the_last_one_is_played_appears_after_it(session_factory, make_user, fmt):
    users = [await make_user() for _ in range(8)]
    tid = await _started(session_factory, users, fmt)
    await _play(session_factory, tid, rounds={1, 2})
    t = await _call(session_factory, tid, "add_round", total=4)
    assert max(m.round for m in t.matches) == 3
    with pytest.raises(ValueError):
        await _call(session_factory, tid, "add_round", total=4)
    await _play(session_factory, tid, rounds={3})
    t = await _get(session_factory, tid)
    assert (t.status, max(m.round for m in t.matches)) == (TournamentStatus.active, 4)
    t = await _play(session_factory, tid)
    assert (t.status, max(m.round for m in t.matches)) == (TournamentStatus.completed, 4)


async def test_the_americano_round_is_fair(session_factory, make_user):
    # 10 players, 2 courts: two sit out each round, and it must be their turn.
    users = [await make_user() for _ in range(10)]
    tid = await _started(session_factory, users, F.americano, rounds=4)
    before = Counter(_players((await _play(session_factory, tid)).matches))
    t = await _call(session_factory, tid, "add_round", total=5)
    on_court = set(_players([m for m in t.matches if m.round == 5]))
    assert len(on_court) == 8
    resting = {u.id for u in users} - on_court
    assert min(before[p] for p in resting) >= max(before[p] for p in on_court)
    pairs = Counter(
        frozenset(p) for m in t.matches for p in
        ((m.team1_player1_id, m.team1_player2_id), (m.team2_player1_id, m.team2_player2_id))
    )
    assert max(pairs.values()) <= 2


@pytest.mark.parametrize("fmt", DRAWN)
async def test_mixed_pairs_stay_mixed(session_factory, make_user, fmt):
    users = [await make_user() for _ in range(8)]
    async with session_factory() as s:
        for i, u in enumerate(users):
            (await s.get(User, u.id)).gender = "female" if i % 2 else "male"
        await s.commit()
    women = {u.id for i, u in enumerate(users) if i % 2}
    tid = await _started(session_factory, users, fmt, mixed_pairs=True)
    await _play(session_factory, tid)
    t = await _call(session_factory, tid, "add_round", total=4)
    new = [m for m in t.matches if m.round == 4]
    assert len(new) == 2
    for m in new:
        for team in ((m.team1_player1_id, m.team1_player2_id), (m.team2_player1_id, m.team2_player2_id)):
            assert len(women & set(team)) == 1


@pytest.mark.parametrize("fmt", DRAWN)
async def test_a_round_for_one_level_group(session_factory, make_user, fmt):
    users = [await make_user() for _ in range(16)]
    tid = await _game(session_factory, users, fmt=fmt, courts=4, start=datetime.now())
    parts = {1: users[:8], 2: users[8:]}
    await _call(session_factory, tid, "set_setup", pairs=[], groups=[
        LevelGroupInput(name=n, format=fmt, court_numbers=c, rounds=3, user_ids=[u.id for u in parts[no]])
        for no, n, c in ((1, "D", [1, 2]), (2, "C", [3, 4]))
    ])
    await _call(session_factory, tid, "start")
    await _play(session_factory, tid, group_no=2)  # the other group is still on court

    t = await _call(session_factory, tid, "add_round", total=4, group_no=2)
    new = [m for m in t.matches if m.round == 4]
    assert {m.group_no for m in new} == {2}
    assert sorted(m.court_number for m in new) == [3, 4]
    assert sorted(_players(new)) == sorted(u.id for u in parts[2])
    t = await _play(session_factory, tid)
    assert t.status == TournamentStatus.completed
    assert Counter(m.group_no for m in t.matches) == {1: 6, 2: 8}

    with pytest.raises(ValueError):
        await _call(session_factory, tid, "add_round", total=4)  # which group?


@pytest.mark.parametrize("fmt", DRAWN)
@pytest.mark.parametrize("scored", [0, 1])
async def test_after_a_round_that_was_not_played_to_the_end(session_factory, make_user, fmt, scored):
    users = [await make_user() for _ in range(8)]
    tid = await _started(session_factory, users, fmt, rounds=5)
    t = await _play(session_factory, tid, rounds={1, 2})
    for m in [m for m in t.matches if m.round == 3][:scored]:
        await _score(session_factory, m.id, 21, 9)
    t = await _call(session_factory, tid, "finish_without_unplayed")
    last = max(m.round for m in t.matches)
    assert (t.status, last) == (TournamentStatus.completed, 2 + scored)

    t = await _call(session_factory, tid, "add_round", total=last + 1)
    new = [m for m in t.matches if m.round == last + 1]
    assert sorted(_players(new)) == sorted(u.id for u in users)


@pytest.mark.parametrize(("fmt", "ago", "total"), [
    (F.round_robin, timedelta(0), 4),
    (F.single_elimination, timedelta(0), 2),
    (F.mexicano, timedelta(days=2), 4),
    (F.mexicano, timedelta(0), 9),
])
async def test_a_round_is_not_added(session_factory, make_user, fmt, ago, total):
    users = [await make_user() for _ in range(8)]
    tid = await _started(session_factory, users, fmt, ago=ago)
    before = await _get(session_factory, tid)
    with pytest.raises(ValueError):
        await _call(session_factory, tid, "add_round", total=total)
    after = await _get(session_factory, tid)
    assert (len(after.matches), after.format_settings) == (len(before.matches), before.format_settings)


async def test_only_the_organizer_or_an_admin_adds_a_round(session_factory, make_user):
    users = [await make_user() for _ in range(8)]
    tid = await _started(session_factory, users, F.mexicano)
    await _play(session_factory, tid)
    async with session_factory() as s:
        player = await s.get(User, users[3].id)
        with pytest.raises(routes.HTTPException) as err:
            await routes.add_round(tid, AddRoundRequest(total=4), db=s, current_user=player)
        assert err.value.status_code == 403
    async with session_factory() as s:
        admin = await s.get(User, users[3].id)
        admin.role = "admin"
        got = await routes.add_round(tid, AddRoundRequest(total=4), db=s, current_user=admin)
        assert (got["status"], max(m.round for m in got["matches"])) == ("active", 4)
