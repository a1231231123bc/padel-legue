"""A match that ends in a draw: possible in Americano and Mexicano, refused elsewhere."""

import pytest
from sqlalchemy import select

from app.models.rating import RatingChange
from app.models.tournament import MatchStatus, Tournament, TournamentFormat, TournamentStatus
from app.models.user import User
from app.repositories.tournament import TournamentRepository
from app.services.rating import match_rating_update

from .test_attendance_and_notices import client  # noqa: F401 — fixture

DRAW = {"score_team1": "12", "score_team2": "12", "winner_team": None}
WIN = {"score_team1": "14", "score_team2": "10", "winner_team": 1}


async def _started(db, session_factory, make_user, fmt):
    organizer = await make_user(role="organizer", organizer_approved=True)
    players = [await make_user(rating=r) for r in (4.0, 3.5, 3.0, 2.0)]
    t = Tournament(
        title="t", format=fmt, status=TournamentStatus.registration,
        date="2027-03-10", start_time="19:00:00", organizer_id=organizer.id, venue_name="x",
        courts_count=1, min_level="D-", max_level="C+", max_participants=4,
        format_settings={"rounds": 3},
    )
    db.add(t)
    await db.commit()
    async with session_factory() as s:
        repo = TournamentRepository(s)
        for p in players:
            await repo.join(await repo.get(t.id), p.id)
    async with session_factory() as s:
        repo = TournamentRepository(s)
        await repo.start(await repo.get(t.id))
    async with session_factory() as s:
        match = min((await TournamentRepository(s).get(t.id)).matches, key=lambda m: m.id)
    return organizer, t.id, match


async def _state(session_factory, tid):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        table = repo.compute_leaderboard(await repo.get(tid))
        ids = [e.user.id for e in table]
        users = list(await s.scalars(select(User).where(User.id.in_(ids)).order_by(User.id)))
        changes = list(await s.scalars(select(RatingChange)))
    return table, users, changes


@pytest.mark.parametrize("fmt", [TournamentFormat.americano, TournamentFormat.mexicano])
async def test_draw(client, db, session_factory, make_user, fmt):  # noqa: F811
    organizer, tid, match = await _started(db, session_factory, make_user, fmt)
    client.user = organizer
    url = f"/tournaments/{tid}/matches/{match.id}/score"

    r = await client.post(url, json=DRAW)
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["winner_team"]) == (MatchStatus.completed.value, None)
    assert (r.json()["score_team1"], r.json()["score_team2"]) == ("12-12", "12-12")

    table, users, changes = await _state(session_factory, tid)
    assert [(e.points, e.wins, e.losses) for e in table] == [(12, 0, 0)] * 4
    assert [(u.games_count, u.wins_count) for u in users] == [(1, 0)] * 4
    assert len(changes) == 4 and not any(c.won for c in changes)

    # Corrected to a win and back: nothing of the old result is left.
    assert (await client.post(url, json=WIN)).status_code == 200
    table, users, _ = await _state(session_factory, tid)
    assert [(e.points, e.wins, e.losses) for e in table] == [(14, 1, 0)] * 2 + [(10, 0, 1)] * 2
    assert sorted(u.wins_count for u in users) == [0, 0, 1, 1]
    assert (await client.post(url, json=DRAW)).status_code == 200
    table, users, changes = await _state(session_factory, tid)
    assert [(e.wins, e.losses) for e in table] == [(0, 0)] * 4
    assert [(u.games_count, u.wins_count) for u in users] == [(1, 0)] * 4
    assert len(changes) == 4


async def test_draw_needs_an_equal_score(client, db, session_factory, make_user):  # noqa: F811
    organizer, tid, match = await _started(db, session_factory, make_user, TournamentFormat.americano)
    client.user = organizer
    r = await client.post(f"/tournaments/{tid}/matches/{match.id}/score", json={**WIN, "winner_team": None})
    assert r.status_code == 400


@pytest.mark.parametrize("fmt", [TournamentFormat.king_of_court, TournamentFormat.round_robin])
async def test_other_formats_still_need_a_winner(client, db, session_factory, make_user, fmt):  # noqa: F811
    organizer, tid, match = await _started(db, session_factory, make_user, fmt)
    client.user = organizer
    url = f"/tournaments/{tid}/matches/{match.id}/score"
    assert (await client.post(url, json=DRAW)).status_code == 400
    assert (await client.post(url, json={**DRAW, "winner_team": 2})).status_code == 200


async def test_mexicano_goes_on_after_a_draw(client, db, session_factory, make_user):  # noqa: F811
    organizer, tid, first = await _started(db, session_factory, make_user, TournamentFormat.mexicano)
    client.user = organizer

    async def matches():
        async with session_factory() as s:
            return sorted((await TournamentRepository(s).get(tid)).matches, key=lambda m: m.round)

    async def score(match, body):
        r = await client.post(f"/tournaments/{tid}/matches/{match.id}/score", json=body)
        assert r.status_code == 200, r.text

    await score(first, DRAW)
    drawn = await matches()
    assert [m.round for m in drawn] == [1, 2]
    second = drawn[1]
    players = {second.team1_player1_id, second.team1_player2_id, second.team2_player1_id, second.team2_player2_id}
    assert len(players) == 4

    # A win corrected to a draw can redraw the round that was made from it.
    await score(first, WIN)
    await score(first, {**DRAW, "redraw_next": True})
    drawn = await matches()
    assert [m.round for m in drawn] == [1, 2]
    assert drawn[1].id != second.id

    await score(drawn[1], DRAW)
    await score((await matches())[2], DRAW)
    async with session_factory() as s:
        repo = TournamentRepository(s)
        t = await repo.get(tid)
        assert t.status == TournamentStatus.completed
        assert [(e.points, e.wins, e.losses) for e in repo.compute_leaderboard(t)] == [(36, 0, 0)] * 4


def test_draw_moves_ratings_towards_each_other():
    ratings = {1: 4.0, 2: 4.0, 3: 3.0, 4: 3.0}
    new = match_rating_update(
        ratings=ratings, games={}, team1=[1, 2], team2=[3, 4],
        winner_team=None, score_team1="12-12", score_team2="12-12",
    )
    assert new[1] < 4.0 and new[3] > 3.0
    even = match_rating_update(
        ratings=dict.fromkeys(ratings, 3.0), games={}, team1=[1, 2], team2=[3, 4],
        winner_team=None, score_team1="12-12", score_team2="12-12",
    )
    assert set(even.values()) == {3.0}
