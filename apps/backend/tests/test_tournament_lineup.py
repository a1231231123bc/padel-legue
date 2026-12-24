"""The organizer changes by hand who plays whom in the round being played."""

from __future__ import annotations

import pytest

from app.models.tournament import MatchStatus, TournamentFormat, TournamentStatus
from app.repositories.tournament import TournamentRepository
from app.schemas.tournament import LevelGroupInput, LineupMatchInput
from tests.test_tournament_fixed_pairs import _call, _game, _get, _pairs, _players, _round, _score

F = TournamentFormat


def _as_input(matches):
    return [
        LineupMatchInput(
            id=m.id, court_number=m.court_number,
            team1=(m.team1_player1_id, m.team1_player2_id),
            team2=(m.team2_player1_id, m.team2_player2_id),
        )
        for m in matches
    ]


async def _set(session_factory, tid, round_no, lineup, *, group=None, drop=()):
    return await _call(
        session_factory, tid, "set_lineup",
        round_no=round_no, group_no=group, matches=lineup, drop_score_ids=set(drop),
    )


async def _mexicano(session_factory, make_user, players=8, **kwargs):
    users = [await make_user() for _ in range(players)]
    tid = await _game(session_factory, users, fmt=F.mexicano, courts=2, **kwargs)
    return tid, await _call(session_factory, tid, "start"), users


async def test_players_swap_between_courts_and_the_game_goes_on(session_factory, make_user):
    tid, t, _ = await _mexicano(session_factory, make_user)
    before = await _players(session_factory)
    one, two = _round(t, 1)
    await _score(session_factory, two.id, 21, 3)

    lineup = _as_input([one, two])
    a, b = lineup[0].team1[0], lineup[1].team1[0]
    lineup[0].team1 = (b, lineup[0].team1[1])
    lineup[1].team1 = (a, lineup[1].team1[1])

    with pytest.raises(ValueError, match="уже появился счёт"):
        await _set(session_factory, tid, 1, lineup)
    assert _round(await _get(session_factory, tid), 1)[1].status == MatchStatus.completed

    t = await _set(session_factory, tid, 1, lineup, drop=[two.id])
    one, two = _round(t, 1)
    assert (one.team1_player1_id, two.team1_player1_id) == (b, a)
    assert (one.team1_player1.id, two.team1_player1.id) == (b, a)
    assert (two.status, two.score_team1, two.winner_team) == (MatchStatus.scheduled, None, None)
    assert await _players(session_factory) == before  # the erased result left no trace

    for m in (one, two):
        await _score(session_factory, m.id, 21, 3)
    assert len(_round(await _get(session_factory, tid), 2)) == 2
    with pytest.raises(ValueError, match="уже сыгран"):
        await _set(session_factory, tid, 1, _as_input([one, two]))


async def test_a_match_moves_to_another_court_with_its_score(session_factory, make_user):
    tid, t, _ = await _mexicano(session_factory, make_user)
    one, two = _round(t, 1)
    await _score(session_factory, two.id, 21, 3)
    lineup = _as_input([one, two])
    lineup[0].court_number, lineup[1].court_number = 2, 1
    # The same pairs on the other sides of the net are the same match.
    lineup[1].team1, lineup[1].team2 = lineup[1].team2, lineup[1].team1

    t = await _set(session_factory, tid, 1, lineup)
    now = _round(t, 1)
    assert [(m.id, m.court_number, m.match_number) for m in now] == [(two.id, 1, 1), (one.id, 2, 2)]
    assert (now[0].score_team1, now[0].winner_team) == ("21-3", 1)
    assert _pairs(now[0]) == _pairs(two)


async def test_a_player_who_sits_out_can_be_put_in(session_factory, make_user):
    tid, t, users = await _mexicano(session_factory, make_user, players=9)
    matches = _round(t, 1)
    playing = {uid for m in matches for pair in _pairs(m) for uid in pair}
    [bench] = {u.id for u in users} - playing
    lineup = _as_input(matches)
    lineup[0].team2 = (bench, lineup[0].team2[1])
    t = await _set(session_factory, tid, 1, lineup)
    assert _round(t, 1)[0].team2_player1_id == bench

    stranger = await make_user()
    lineup[0].team2 = (stranger.id, lineup[0].team2[1])
    with pytest.raises(ValueError, match="только участники"):
        await _set(session_factory, tid, 1, lineup)


async def test_wrong_lineups_are_refused(session_factory, make_user):
    tid, t, _ = await _mexicano(session_factory, make_user)
    matches = _round(t, 1)

    twice = _as_input(matches)
    twice[0].team1 = twice[1].team1
    with pytest.raises(ValueError, match="в двух местах"):
        await _set(session_factory, tid, 1, twice)

    same_court = _as_input(matches)
    same_court[0].court_number = same_court[1].court_number
    with pytest.raises(ValueError, match="Каждый корт"):
        await _set(session_factory, tid, 1, same_court)

    with pytest.raises(ValueError, match="уже изменились"):
        await _set(session_factory, tid, 1, _as_input(matches[:1]))
    with pytest.raises(ValueError, match="уже изменились"):
        await _set(session_factory, tid, 2, _as_input(matches))


async def test_fixed_pairs_change_opponents_but_stay_together(session_factory, make_user):
    users = [await make_user() for _ in range(8)]
    tid = await _game(session_factory, users, courts=2)
    t = await _call(session_factory, tid, "start")
    matches = _round(t, 1)

    lineup = _as_input(matches)
    lineup[0].team2, lineup[1].team2 = lineup[1].team2, lineup[0].team2
    t = await _set(session_factory, tid, 1, lineup)
    assert _pairs(_round(t, 1)[0])[1] == frozenset(lineup[0].team2)

    lineup[0].team1, lineup[0].team2 = (
        (lineup[0].team1[0], lineup[0].team2[0]), (lineup[0].team1[1], lineup[0].team2[1]),
    )
    with pytest.raises(ValueError, match="пары постоянные"):
        await _set(session_factory, tid, 1, lineup)


async def test_level_groups_do_not_mix(session_factory, make_user):
    users = [await make_user() for _ in range(16)]
    tid = await _game(session_factory, users)
    await _call(session_factory, tid, "set_setup", pairs=[], groups=[
        LevelGroupInput(name="A", format=F.king_of_court, court_numbers=[3, 4], rounds=4,
                        user_ids=[u.id for u in users[:8]]),
        LevelGroupInput(name="B", format=F.mexicano, court_numbers=[1, 2], rounds=4,
                        user_ids=[u.id for u in users[8:]]),
    ])
    t = await _call(session_factory, tid, "start")
    lineup = _as_input(_round(t, 1, 1))
    lineup[0].court_number, lineup[1].court_number = lineup[1].court_number, lineup[0].court_number
    t = await _set(session_factory, tid, 1, lineup, group=1)
    assert [m.id for m in _round(t, 1, 1)] == [lineup[1].id, lineup[0].id]

    lineup[0].team1 = (users[8].id, lineup[0].team1[1])
    with pytest.raises(ValueError, match="только участники"):
        await _set(session_factory, tid, 1, lineup, group=1)


async def test_only_a_running_game_of_a_suitable_format(session_factory, make_user):
    users = [await make_user() for _ in range(8)]
    tid = await _game(session_factory, users, fmt=F.single_elimination, courts=2)
    t = await _call(session_factory, tid, "start")
    with pytest.raises(ValueError, match="нельзя"):
        await _set(session_factory, tid, 1, _as_input([m for m in t.matches if m.round == 1]))

    tid, t, _ = await _mexicano(session_factory, make_user)
    async with session_factory() as s:
        repo = TournamentRepository(s)
        await repo.set_status(await repo.get(tid), TournamentStatus.completed)
    with pytest.raises(ValueError, match="в идущей игре"):
        await _set(session_factory, tid, 1, _as_input(_round(t, 1)))
