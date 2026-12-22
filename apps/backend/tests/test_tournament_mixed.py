"""Mixed pairs (format_settings.mixed_pairs): per-gender places and wait
lists, woman + man teams in every format Bloom offers."""

from __future__ import annotations

import pytest

from app.models.tournament import (
    ParticipantStatus,
    Tournament,
    TournamentFormat,
    TournamentStatus,
)
from app.repositories.tournament import TournamentRepository


async def _make(session_factory, organizer_id, fmt, *, courts=2, mixed=True, **settings):
    async with session_factory() as s:
        t = Tournament(
            title="mixed",
            format=fmt,
            status=TournamentStatus.registration,
            date="2026-12-01",
            start_time="10:00",
            organizer_id=organizer_id,
            venue_name="Court X",
            courts_count=courts,
            min_level="D-",
            max_level="C+",
            format_settings={"mixed_pairs": mixed, **settings},
            max_participants=courts * 4,
        )
        s.add(t)
        await s.commit()
        await s.refresh(t)
        return t.id


async def _join(session_factory, tid, uid):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        return (await repo.join(await repo.get(tid), uid)).status


async def _players(make_user, women, men):
    w = [await make_user(first_name=f"W{i}", gender="female") for i in range(women)]
    m = [await make_user(first_name=f"M{i}", gender="male") for i in range(men)]
    return w, m


async def _start(session_factory, tid):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        await repo.start(await repo.get(tid))
    async with session_factory() as s:
        return await TournamentRepository(s).get(tid)


def _assert_mixed_teams(t, genders):
    assert t.matches, "no matches generated"
    for m in t.matches:
        for a, b in ((m.team1_player1_id, m.team1_player2_id), (m.team2_player1_id, m.team2_player2_id)):
            assert {genders[a], genders[b]} == {"female", "male"}, (a, b)


async def test_join_requires_gender(session_factory, make_user):
    org = await make_user()
    nobody = await make_user()
    tid = await _make(session_factory, org.id, TournamentFormat.americano)
    with pytest.raises(ValueError, match="пол"):
        await _join(session_factory, tid, nobody.id)


async def test_per_gender_places_and_waitlist(session_factory, make_user):
    org = await make_user()
    w, m = await _players(make_user, 5, 4)
    tid = await _make(session_factory, org.id, TournamentFormat.americano)  # 8 places → 4 + 4
    statuses = [await _join(session_factory, tid, u.id) for u in w]
    assert statuses == ["confirmed"] * 4 + ["waitlisted"]
    # Men still have all their places even though women overflowed.
    for u in m:
        assert await _join(session_factory, tid, u.id) == "confirmed"

    # A man leaving must not invite the waiting woman.
    async with session_factory() as s:
        repo = TournamentRepository(s)
        promoted = await repo.leave(await repo.get(tid), m[0].id)
        assert promoted is None
    # A woman leaving invites the waiting woman.
    async with session_factory() as s:
        repo = TournamentRepository(s)
        promoted = await repo.leave(await repo.get(tid), w[0].id)
        assert promoted is not None and promoted.user_id == w[4].id
        assert promoted.status == ParticipantStatus.invited.value


async def test_fill_from_waitlist_when_mixed_switched_off(session_factory, make_user):
    org = await make_user()
    w, _ = await _players(make_user, 6, 0)
    tid = await _make(session_factory, org.id, TournamentFormat.americano)
    for u in w:
        await _join(session_factory, tid, u.id)
    async with session_factory() as s:
        repo = TournamentRepository(s)
        t = await repo.get(tid)
        t = await repo.update(
            t, title=t.title, description=None, format=t.format, booking_date=t.date,
            start_time=t.start_time, venue_name=t.venue_name, courts_count=t.courts_count,
            min_level=t.min_level, max_level=t.max_level,
            format_settings={"mixed_pairs": False},
        )
        promoted = await repo.fill_from_waitlist(t)
        assert len(promoted) == 2
        t = await repo.get(tid)
        assert sum(p.status == "confirmed" for p in t.participants) == 6


async def test_start_needs_equal_women_and_men(session_factory, make_user):
    org = await make_user()
    w, m = await _players(make_user, 4, 2)
    tid = await _make(session_factory, org.id, TournamentFormat.americano)
    for u in w + m:
        await _join(session_factory, tid, u.id)
    with pytest.raises(ValueError, match="поровну"):
        await _start(session_factory, tid)


@pytest.mark.parametrize(
    "fmt",
    [
        TournamentFormat.americano,
        TournamentFormat.mexicano,
        TournamentFormat.king_of_court,
        TournamentFormat.round_robin,
    ],
)
async def test_every_team_is_woman_plus_man(session_factory, make_user, fmt):
    org = await make_user()
    w, m = await _players(make_user, 4, 4)
    tid = await _make(session_factory, org.id, fmt, rounds=3)
    for u in w + m:
        await _join(session_factory, tid, u.id)
    t = await _start(session_factory, tid)
    genders = {u.id: "female" for u in w} | {u.id: "male" for u in m}
    _assert_mixed_teams(t, genders)


async def test_mixed_americano_rotates_partners(session_factory, make_user):
    org = await make_user()
    w, m = await _players(make_user, 4, 4)
    tid = await _make(session_factory, org.id, TournamentFormat.americano, rounds=4)
    for u in w + m:
        await _join(session_factory, tid, u.id)
    t = await _start(session_factory, tid)
    pairs = {
        frozenset(p)
        for x in t.matches
        for p in ((x.team1_player1_id, x.team1_player2_id), (x.team2_player1_id, x.team2_player2_id))
    }
    # 4 rounds × 4 teams; with greedy rotation every woman gets 4 different men.
    assert len(pairs) == 16


async def test_non_mixed_tournament_ignores_gender(session_factory, make_user):
    org = await make_user()
    w, _ = await _players(make_user, 5, 0)
    nobody = await make_user()
    tid = await _make(session_factory, org.id, TournamentFormat.americano, mixed=False)
    statuses = [await _join(session_factory, tid, u.id) for u in [*w, nobody]]
    assert statuses == ["confirmed"] * 6


@pytest.mark.parametrize("fmt", [TournamentFormat.mexicano, TournamentFormat.king_of_court])
async def test_ladder_next_round_stays_mixed(session_factory, make_user, fmt):
    org = await make_user()
    w, m = await _players(make_user, 4, 4)
    tid = await _make(session_factory, org.id, fmt, rounds=3)
    for u in w + m:
        await _join(session_factory, tid, u.id)
    t = await _start(session_factory, tid)
    for match in [x for x in t.matches if x.round == 1]:
        async with session_factory() as s:
            repo = TournamentRepository(s)
            mm = await repo.get_match(match.id)
            await repo.submit_score(mm, org.id, "21-15", "15-21", 1, force_complete=True)
    async with session_factory() as s:
        t = await TournamentRepository(s).get(tid)
    assert any(x.round == 2 for x in t.matches)
    genders = {u.id: "female" for u in w} | {u.id: "male" for u in m}
    _assert_mixed_teams(t, genders)
