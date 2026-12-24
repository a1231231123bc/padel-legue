"""Level groups: players of different levels sign up together but never meet;
each group has its own courts, format and table. Fixed pairs chosen by hand."""

from __future__ import annotations

from collections import Counter

import pytest

from app.domains.tournaments.level_groups import fixed_pair_rounds
from app.models.tournament import (
    MatchStatus,
    ParticipantStatus,
    Tournament,
    TournamentFormat,
    TournamentParticipant,
    TournamentStatus,
)
from app.repositories.tournament import TournamentRepository
from app.schemas.tournament import LevelGroupInput

F = TournamentFormat


async def _tournament(session_factory, users, *, fmt=F.americano, courts=3, **settings):
    async with session_factory() as s:
        t = Tournament(
            title="day game",
            format=fmt,
            status=TournamentStatus.registration,
            date="2026-12-01",
            start_time="10:00",
            organizer_id=users[0].id,
            venue_name="Court X",
            courts_count=courts,
            min_level="D-",
            max_level="C+",
            format_settings=settings,
            max_participants=courts * 4,
        )
        s.add(t)
        await s.flush()
        for u in users:
            s.add(TournamentParticipant(
                tournament_id=t.id, user_id=u.id, status=ParticipantStatus.confirmed.value
            ))
        await s.commit()
        return t.id


async def _call(session_factory, tid, method, *args, **kwargs):
    """Run a repository method in its own session, as a request does."""
    async with session_factory() as s:
        repo = TournamentRepository(s)
        await getattr(repo, method)(await repo.get(tid), *args, **kwargs)
    return await _get(session_factory, tid)


async def _get(session_factory, tid):
    async with session_factory() as s:
        return await TournamentRepository(s).get(tid)


async def _play(session_factory, match_id, winner=1, score=(21, 10)):
    a, b = score if winner == 1 else score[::-1]
    async with session_factory() as s:
        repo = TournamentRepository(s)
        match = await repo.get_match(match_id)
        await repo.submit_score(
            match,
            submitter_id=match.team1_player1_id,
            score_team1=f"{a}-{b}",
            score_team2=f"{b}-{a}",
            winner_team=winner,
            force_complete=True,
        )


def _group(fmt, courts, users, name="", rounds=None):
    return LevelGroupInput(
        name=name, format=fmt, court_numbers=courts, rounds=rounds, user_ids=[u.id for u in users]
    )


def _players(m):
    return {m.team1_player1_id, m.team1_player2_id, m.team2_player1_id, m.team2_player2_id}


def _teams(matches):
    out = set()
    for m in matches:
        out.add(frozenset((m.team1_player1_id, m.team1_player2_id)))
        out.add(frozenset((m.team2_player1_id, m.team2_player2_id)))
    return out


async def _d_and_c(make_user, d=8, c=4):
    return (
        [await make_user(first_name=f"D{i}", level="D", rating=2.0) for i in range(d)],
        [await make_user(first_name=f"C{i}", level="C", rating=3.0) for i in range(c)],
    )


@pytest.mark.parametrize("d_format", [F.americano, F.mexicano, F.king_of_court])
async def test_groups_never_meet_until_the_end(session_factory, make_user, d_format):
    d, c = await _d_and_c(make_user)
    tid = await _tournament(session_factory, d + c)
    pairs = [(c[0].id, c[2].id), (c[1].id, c[3].id)]
    await _call(session_factory, tid, "set_setup", pairs=pairs, groups=[
        _group(d_format, [2, 3], d, rounds=3),
        _group(F.round_robin, [1], c, name="Фиксы"),
    ])
    t = await _call(session_factory, tid, "start")

    sides = {1: {u.id for u in d}, 2: {u.id for u in c}}
    courts = {1: {2, 3}, 2: {1}}
    for _ in range(30):
        todo = [m for m in t.matches if m.status != MatchStatus.completed]
        if not todo:
            break
        assert t.status == TournamentStatus.active
        await _play(session_factory, todo[0].id, winner=1 + todo[0].id % 2)
        t = await _get(session_factory, tid)

    assert t.status == TournamentStatus.completed
    for m in t.matches:
        assert _players(m) <= sides[m.group_no]
        assert m.court_number in courts[m.group_no]
    by_group = Counter(m.group_no for m in t.matches)
    assert by_group == {1: 6, 2: 3}  # 3 rounds x 2 courts; two pairs play 3 times
    assert _teams(m for m in t.matches if m.group_no == 2) == {frozenset(p) for p in pairs}

    async with session_factory() as s:
        repo = TournamentRepository(s)
        board = repo.compute_leaderboard(await repo.get(tid))
    for no, ids in sides.items():
        rows = [e for e in board if e.group_no == no]
        assert {e.user.id for e in rows} == ids
        assert [e.rank for e in rows] == list(range(1, len(ids) + 1))
        assert sum(e.points for e in rows) > 0


async def test_king_of_court_group_with_a_spare_court(session_factory, make_user):
    """8 players on 3 courts: the group starts and all 8 play every round."""
    d, c = await _d_and_c(make_user)
    tid = await _tournament(session_factory, d + c, courts=4)
    await _call(session_factory, tid, "set_setup", pairs=[], groups=[
        _group(F.king_of_court, [2, 3, 4], d, rounds=4), _group(F.americano, [1], c, rounds=1),
    ])
    t = await _call(session_factory, tid, "start")
    for round_no in range(1, 5):
        ms = [m for m in t.matches if m.group_no == 1 and m.round == round_no]
        assert {m.court_number for m in ms} == {2, 3}
        assert set().union(*map(_players, ms)) == {u.id for u in d}
        for m in ms:
            await _play(session_factory, m.id)
        t = await _get(session_factory, tid)
    assert not [m for m in t.matches if m.group_no == 1 and m.status != MatchStatus.completed]


async def test_one_group_finishing_does_not_end_the_tournament(session_factory, make_user):
    d, c = await _d_and_c(make_user, 4, 4)
    tid = await _tournament(session_factory, d + c, courts=2)
    await _call(session_factory, tid, "set_setup", pairs=[], groups=[
        _group(F.mexicano, [1], d, rounds=2), _group(F.americano, [2], c, rounds=1),
    ])
    t = await _call(session_factory, tid, "start")
    await _play(session_factory, next(m.id for m in t.matches if m.group_no == 2))
    t = await _get(session_factory, tid)
    assert t.status == TournamentStatus.active
    assert len([m for m in t.matches if m.group_no == 1]) == 1


async def test_walkover_uses_the_group_format(session_factory, make_user):
    d, c = await _d_and_c(make_user, 4, 4)
    # The tournament itself is a pair format, where walkovers have no score.
    tid = await _tournament(session_factory, d + c, fmt=F.round_robin, courts=2)
    await _call(session_factory, tid, "set_setup", pairs=[], groups=[
        _group(F.king_of_court, [1], d), _group(F.round_robin, [2], c),
    ])
    t = await _call(session_factory, tid, "start")
    for no, expected in ((1, "11-0"), (2, None)):
        match_id = next(m.id for m in t.matches if m.group_no == no)
        async with session_factory() as s:
            repo = TournamentRepository(s)
            m = await repo.walkover(await repo.get_match(match_id), winner_team=1, submitter_id=d[0].id)
            assert m.score_team1 == expected


@pytest.mark.parametrize(("fmt", "size", "message"), [
    (F.americano, 3, "минимум 4"),
    (F.round_robin, 5, "чётное"),
    (F.king_of_court, 5, "ровно 4"),
])
async def test_start_rejects_a_group_that_cannot_play(session_factory, make_user, fmt, size, message):
    d, c = await _d_and_c(make_user, size, 4)
    tid = await _tournament(session_factory, d + c)
    await _call(session_factory, tid, "set_setup", pairs=[], groups=[
        _group(fmt, [1], d), _group(F.americano, [2], c),
    ])
    with pytest.raises(ValueError, match=message):
        await _call(session_factory, tid, "start")
    t = await _get(session_factory, tid)
    assert t.status == TournamentStatus.registration and not t.matches


async def test_start_needs_everyone_in_a_group(session_factory, make_user):
    d, c = await _d_and_c(make_user, 5, 4)
    tid = await _tournament(session_factory, d + c)
    await _call(session_factory, tid, "set_setup", pairs=[], groups=[
        _group(F.americano, [1], d[:4]), _group(F.americano, [2], c),
    ])
    with pytest.raises(ValueError, match="Не распределены по группам: D4"):
        await _call(session_factory, tid, "start")


async def test_setup_validation(session_factory, make_user):
    d, c = await _d_and_c(make_user, 4, 4)
    tid = await _tournament(session_factory, d + c, courts=2)

    async def fails(message, groups, pairs=()):
        with pytest.raises(ValueError, match=message):
            await _call(session_factory, tid, "set_setup", groups=groups, pairs=list(pairs))

    g1, g2 = _group(F.americano, [1], d), _group(F.americano, [2], c)
    await fails("от 2 до 4", [g1])
    await fails("двум группам", [g1, _group(F.americano, [1], c)])
    await fails("групп", [_group(F.americano, [1, 3], d), g2])
    await fails("хотя бы один корт", [_group(F.americano, [], d), g2])
    await fails("нельзя выбрать", [_group(F.escalera, [1], d), g2])
    await fails("в двух группах", [g1, _group(F.americano, [2], c + d[:1])])
    await fails("из одной группы", [g1, g2], [(d[0].id, c[0].id)])
    await fails("в двух парах", [g1, g2], [(d[0].id, d[1].id), (d[0].id, d[2].id)])


async def test_hand_picked_pairs_without_groups(session_factory, make_user):
    users = [await make_user() for _ in range(8)]
    tid = await _tournament(session_factory, users, fmt=F.round_robin, courts=2)
    fixed = (users[0].id, users[5].id)
    await _call(session_factory, tid, "set_setup", groups=[], pairs=[fixed])
    t = await _call(session_factory, tid, "start")
    teams = _teams(t.matches)
    assert frozenset(fixed) in teams
    assert len(teams) == 4 and set().union(*teams) == {u.id for u in users}


async def test_partner_is_freed_when_a_player_leaves(session_factory, make_user):
    users = [await make_user() for _ in range(5)]
    tid = await _tournament(session_factory, users, fmt=F.round_robin, courts=2)
    await _call(session_factory, tid, "set_setup", groups=[], pairs=[(users[0].id, users[1].id)])
    t = await _call(session_factory, tid, "leave", users[1].id)
    assert all(p.partner_id is None for p in t.participants)
    t = await _call(session_factory, tid, "start")
    assert set().union(*_teams(t.matches)) == {u.id for u in users} - {users[1].id}


async def test_editing_the_tournament_keeps_groups_and_they_can_be_removed(session_factory, make_user):
    d, c = await _d_and_c(make_user, 4, 4)
    tid = await _tournament(session_factory, d + c, courts=2)
    await _call(session_factory, tid, "set_setup", pairs=[], groups=[
        _group(F.americano, [1], d, name="Утро"), _group(F.mexicano, [2], c),
    ])
    t = await _call(
        session_factory, tid, "update", title="new", description=None, format=F.mexicano,
        booking_date="2026-12-02", start_time="11:00", venue_name="Y", courts_count=2,
        min_level="D-", max_level="C+", format_settings={},
    )
    assert [g["name"] for g in t.format_settings["level_groups"]] == ["Утро", "Группа 2"]

    t = await _call(session_factory, tid, "set_setup", groups=[], pairs=[])
    assert "level_groups" not in t.format_settings
    assert all(p.group_no is None for p in t.participants)
    t = await _call(session_factory, tid, "start")
    assert all(m.group_no is None for m in t.matches)


async def test_mixed_pairs_are_counted_inside_each_group(session_factory, make_user):
    women = [await make_user(first_name=f"W{i}", gender="female") for i in range(4)]
    men = [await make_user(first_name=f"M{i}", gender="male") for i in range(4)]
    tid = await _tournament(session_factory, women + men, courts=2, mixed_pairs=True)
    uneven = [
        _group(F.americano, [1], women[:3] + men[:1]), _group(F.americano, [2], women[3:] + men[1:]),
    ]
    await _call(session_factory, tid, "set_setup", groups=uneven, pairs=[])
    with pytest.raises(ValueError, match="Группа 1: Микс-пары"):
        await _call(session_factory, tid, "start")

    even = [
        _group(F.mexicano, [1], women[:2] + men[:2]), _group(F.round_robin, [2], women[2:] + men[2:]),
    ]
    await _call(session_factory, tid, "set_setup", groups=even, pairs=[(women[2].id, men[3].id)])
    t = await _call(session_factory, tid, "start")
    w = {u.id for u in women}
    assert all(len(team & w) == 1 for team in _teams(t.matches))


@pytest.mark.parametrize("pairs", range(2, 9))
@pytest.mark.parametrize("courts", [1, 2, 3, 4])
def test_fixed_pair_rounds(pairs, courts):
    rounds = fixed_pair_rounds(pairs, courts)
    met = Counter(frozenset(m) for r in rounds for m in r)
    assert len(met) == pairs * (pairs - 1) // 2 and set(met.values()) == {1}
    for r in rounds:
        assert len(r) <= max(courts, 1)
        assert len({p for m in r for p in m}) == 2 * len(r)
