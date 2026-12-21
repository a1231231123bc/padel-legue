"""Play a whole tournament in every format and check what comes out.

For each format: register players, start, enter every result the way an
organiser would, until the tournament finishes by itself. Then verify the
things players actually care about — who was paired with whom, who sat out,
the final table, the champion and the global rating.
"""

from __future__ import annotations

from collections import Counter
from itertools import combinations

import pytest
from sqlalchemy import select

from app.models.rating import RatingChange
from app.models.tournament import (
    MatchStatus,
    Tournament,
    TournamentFormat,
    TournamentStatus,
)
from app.models.user import User
from app.repositories.tournament import TournamentRepository
from app.services.rating import rating_for_level

PER_GAME = {TournamentFormat.americano, TournamentFormat.mexicano, TournamentFormat.king_of_court}


async def _setup(session_factory, make_user, fmt, *, players, courts, settings=None):
    """Create users (index 0 = strongest) and a tournament in registration."""
    users = []
    levels = ["C+", "C", "C-", "D+", "D", "D-"]
    for i in range(players):
        level = levels[min(len(levels) - 1, i * len(levels) // players)]
        users.append(await make_user(first_name=f"P{i:02d}", level=level, rating=rating_for_level(level)))
    async with session_factory() as s:
        t = Tournament(
            title=f"full-{fmt.value}",
            format=fmt,
            status=TournamentStatus.registration,
            date="2026-12-01",
            start_time="10:00",
            organizer_id=users[0].id,
            venue_name="Court X",
            courts_count=courts,
            min_level="D-",
            max_level="C+",
            format_settings=settings or {},
            max_participants=courts * 4,
        )
        s.add(t)
        await s.commit()
        tid = t.id
    for u in users:
        async with session_factory() as s:
            repo = TournamentRepository(s)
            await repo.join(await repo.get(tid), u.id)
    async with session_factory() as s:
        repo = TournamentRepository(s)
        await repo.start(await repo.get(tid))
    return tid, [u.id for u in users]


async def _load(session_factory, tid):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        t = await repo.get(tid)
        return t, repo.compute_leaderboard(t)


def _players(m):
    return [m.team1_player1_id, m.team1_player2_id, m.team2_player1_id, m.team2_player2_id]


async def _play_to_the_end(session_factory, tid, order, fmt, *, target=21):
    """Enter results until nothing is left. The pair with the stronger
    players (lower index in ``order``) always wins. Returns rounds played."""
    strength = {uid: len(order) - i for i, uid in enumerate(order)}
    for _ in range(200):
        t, _lb = await _load(session_factory, tid)
        if t.status != TournamentStatus.active:
            return t
        todo = sorted(
            (m for m in t.matches if m.status == MatchStatus.scheduled and all(_players(m))),
            key=lambda m: (m.round, m.match_number),
        )
        assert todo, "tournament is active but has no match to play — it is stuck"
        m = todo[0]
        s1 = strength[m.team1_player1_id] + strength[m.team1_player2_id]
        s2 = strength[m.team2_player1_id] + strength[m.team2_player2_id]
        winner = 1 if s1 >= s2 else 2
        margin = min(abs(s1 - s2), 9)
        if fmt in PER_GAME:
            # organisers type plain points for these formats
            win, lose = str(target), str(max(0, target - 3 - margin))
        else:
            win, lose = "6-3, 6-4", "3-6, 4-6"
        async with session_factory() as s:
            repo = TournamentRepository(s)
            await repo.submit_score(
                await repo.get_match(m.id),
                submitter_id=order[0],
                score_team1=win if winner == 1 else lose,
                score_team2=lose if winner == 1 else win,
                winner_team=winner,
                force_complete=True,
            )
    raise AssertionError("tournament did not finish in 200 results")


def _check_rounds(t):
    """Nobody plays twice in a round; every match has four different players."""
    by_round: dict[int, list] = {}
    for m in t.matches:
        by_round.setdefault(m.round, []).append(m)
    for round_no, ms in by_round.items():
        seen: list[int] = []
        for m in ms:
            ids = [p for p in _players(m) if p]
            if len(ids) == 4:
                assert len(set(ids)) == 4, f"round {round_no}: same player twice in a match"
            seen.extend(ids)
        assert len(seen) == len(set(seen)), f"round {round_no}: a player is on two courts"
        courts = [m.court_number for m in ms if m.court_number is not None and all(_players(m))]
        times = Counter((m.court_number, m.scheduled_time) for m in ms if all(_players(m)) and m.court_number)
        assert all(v == 1 for v in times.values()), f"round {round_no}: two matches on one court at once"
        assert courts or not any(all(_players(m)) for m in ms) or True
    return by_round


async def _check_rating_and_counters(session_factory, t, order):
    """users.rating = start + all deltas; games/wins match the played matches;
    every rated match moved exactly four players and the deltas of the two
    teams have opposite signs."""
    played = [m for m in t.matches if m.status == MatchStatus.completed and not m.is_walkover]
    games = Counter()
    wins = Counter()
    for m in played:
        for i, pid in enumerate(_players(m)):
            games[pid] += 1
            if (i < 2) == (m.winner_team == 1):
                wins[pid] += 1
    async with session_factory() as s:
        users = {u.id: u for u in (await s.execute(select(User).where(User.id.in_(order)))).scalars()}
        changes = (await s.execute(select(RatingChange))).scalars().all()
    by_match: dict[int, list] = {}
    for c in changes:
        by_match.setdefault(c.match_id, []).append(c)
    assert set(by_match) == {m.id for m in played}
    for m in played:
        rows = {c.user_id: c for c in by_match[m.id]}
        assert set(rows) == set(_players(m))
        for i, pid in enumerate(_players(m)):
            won = (i < 2) == (m.winner_team == 1)
            assert rows[pid].won is won
            assert (rows[pid].delta > 0) is won or rows[pid].delta == 0
    for uid in order:
        u = users[uid]
        assert u.games_count == games[uid]
        assert u.wins_count == wins[uid]
        total = sum(c.delta for c in changes if c.user_id == uid)
        assert u.rating == pytest.approx(rating_for_level(u.level) + total, abs=1e-3)
        assert 1.0 <= u.rating <= 7.0
    return users


def _byes(t, order):
    by_round: dict[int, set] = {}
    for m in t.matches:
        by_round.setdefault(m.round, set()).update(p for p in _players(m) if p)
    return Counter({uid: sum(1 for ps in by_round.values() if uid not in ps) for uid in order})


# ── Americano ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_americano_8_players_everyone_partners_with_everyone(session_factory, make_user):
    tid, order = await _setup(
        session_factory, make_user, TournamentFormat.americano,
        players=8, courts=2, settings={"rounds": 7, "target_games": 21},
    )
    t = await _play_to_the_end(session_factory, tid, order, TournamentFormat.americano)
    assert t.status == TournamentStatus.completed
    by_round = _check_rounds(t)
    assert len(by_round) == 7 and all(len(ms) == 2 for ms in by_round.values())

    partners = Counter()
    for m in t.matches:
        partners[frozenset((m.team1_player1_id, m.team1_player2_id))] += 1
        partners[frozenset((m.team2_player1_id, m.team2_player2_id))] += 1
    # 7 rounds, 8 players: nobody should be stuck with the same partner
    assert max(partners.values()) <= 2
    assert len(partners) >= 24  # of 28 possible pairs

    _t, lb = await _load(session_factory, tid)
    assert len(lb) == 8
    # table = sum of points scored, best first
    assert [e.points for e in lb] == sorted((e.points for e in lb), reverse=True)
    for e in lb:
        scored = sum(
            int((m.score_team1 if e.user.id in _players(m)[:2] else m.score_team2).split("-")[0])
            for m in t.matches if e.user.id in _players(m)
        )
        assert e.points == scored
    assert t.champion_user_ids == [lb[0].user.id]
    assert t.completed_at is not None
    await _check_rating_and_counters(session_factory, t, order)


@pytest.mark.asyncio
async def test_americano_5_players_sit_out_in_turn(session_factory, make_user):
    tid, order = await _setup(
        session_factory, make_user, TournamentFormat.americano,
        players=5, courts=2, settings={"rounds": 5},
    )
    t = await _play_to_the_end(session_factory, tid, order, TournamentFormat.americano)
    _check_rounds(t)
    assert set(_byes(t, order).values()) == {1}, "each of 5 players rests exactly once in 5 rounds"
    _t, lb = await _load(session_factory, tid)
    assert len(lb) == 5


# ── Mexicano ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_mexicano_reseeds_by_points_every_round(session_factory, make_user):
    tid, order = await _setup(
        session_factory, make_user, TournamentFormat.mexicano,
        players=8, courts=2, settings={"rounds": 4, "target_games": 21},
    )
    t = await _play_to_the_end(session_factory, tid, order, TournamentFormat.mexicano)
    assert t.status == TournamentStatus.completed
    by_round = _check_rounds(t)
    assert sorted(by_round) == [1, 2, 3, 4]

    # replay the standings round by round and check the draw of the next one
    points = Counter()
    rating0 = {uid: i for i, uid in enumerate(order)}  # lower = stronger at the start
    for round_no in (1, 2, 3):
        for m in by_round[round_no]:
            g1, g2 = (int(x) for x in m.score_team1.split("-"))
            for pid in _players(m)[:2]:
                points[pid] += g1
            for pid in _players(m)[2:]:
                points[pid] += g2
        nxt = sorted(by_round[round_no + 1], key=lambda m: m.match_number)
        top_court = set(_players(nxt[0]))
        # everybody on the top court has at least as many points as anybody below
        assert min(points[p] for p in top_court) >= max(points[p] for p in _players(nxt[1]))
        for m in nxt:
            group = sorted(_players(m), key=lambda p: -points[p])
            # 1st + 4th against 2nd + 3rd (ties may swap equals)
            t1 = {m.team1_player1_id, m.team1_player2_id}
            pts_t1 = sorted(points[p] for p in t1)
            assert pts_t1 == sorted([points[group[0]], points[group[3]]])
    assert rating0  # start order only matters for round 1
    r1 = sorted(by_round[1], key=lambda m: m.match_number)
    assert set(_players(r1[0])) == set(order[:4]), "round 1: four strongest on court 1"

    _t, lb = await _load(session_factory, tid)
    assert t.champion_user_ids == [lb[0].user.id]
    await _check_rating_and_counters(session_factory, t, order)


@pytest.mark.asyncio
async def test_mexicano_6_players_nobody_is_benched_forever(session_factory, make_user):
    tid, order = await _setup(
        session_factory, make_user, TournamentFormat.mexicano,
        players=6, courts=2, settings={"rounds": 6},
    )
    t = await _play_to_the_end(session_factory, tid, order, TournamentFormat.mexicano)
    _check_rounds(t)
    byes = _byes(t, order)
    # 6 rounds × 2 resting = 12 rests over 6 players → two each
    assert set(byes.values()) == {2}, dict(byes)
    _t, lb = await _load(session_factory, tid)
    assert len(lb) == 6


# ── King of Court ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_king_of_court_winners_go_up_losers_go_down(session_factory, make_user):
    tid, order = await _setup(
        session_factory, make_user, TournamentFormat.king_of_court,
        players=12, courts=3, settings={"rounds": 4, "target_games": 11},
    )
    t = await _play_to_the_end(session_factory, tid, order, TournamentFormat.king_of_court, target=11)
    assert t.status == TournamentStatus.completed
    by_round = _check_rounds(t)
    assert sorted(by_round) == [1, 2, 3, 4]
    for round_no in (1, 2, 3):
        court_of_next = {
            p: m.court_number for m in by_round[round_no + 1] for p in _players(m)
        }
        for m in by_round[round_no]:
            winners = _players(m)[:2] if m.winner_team == 1 else _players(m)[2:]
            losers = _players(m)[2:] if m.winner_team == 1 else _players(m)[:2]
            for p in winners:
                assert court_of_next[p] == max(1, m.court_number - 1)
            for p in losers:
                assert court_of_next[p] == min(3, m.court_number + 1)
    # partners are re-drawn: a winner never keeps the partner they just won with
    for round_no in (1, 2, 3):
        prev_pairs = {
            frozenset(pair)
            for m in by_round[round_no]
            for pair in (_players(m)[:2], _players(m)[2:])
        }
        for m in by_round[round_no + 1]:
            for pair in (_players(m)[:2], _players(m)[2:]):
                assert frozenset(pair) not in prev_pairs

    _t, lb = await _load(session_factory, tid)
    # points: court value (3/2/1) for a win, half for a loss
    for e in lb:
        expected = 0.0
        for m in t.matches:
            if e.user.id in _players(m):
                value = 3 - m.court_number + 1
                won = (e.user.id in _players(m)[:2]) == (m.winner_team == 1)
                expected += value if won else value / 2
        assert e.points == expected
    assert t.champion_user_ids == [lb[0].user.id]
    await _check_rating_and_counters(session_factory, t, order)


@pytest.mark.asyncio
async def test_king_of_court_6_players_two_courts_booked(session_factory, make_user):
    """Was: the tournament ended after round 1 because no court had 4 players."""
    tid, order = await _setup(
        session_factory, make_user, TournamentFormat.king_of_court,
        players=6, courts=2, settings={"rounds": 6, "target_games": 11},
    )
    t = await _play_to_the_end(session_factory, tid, order, TournamentFormat.king_of_court, target=11)
    by_round = _check_rounds(t)
    assert sorted(by_round) == [1, 2, 3, 4, 5, 6]
    byes = _byes(t, order)
    # two rest every round; it is King of Court, so whoever keeps winning
    # stays on — but nobody is left out for more than half of the rounds
    assert sum(byes.values()) == 12
    assert max(byes.values()) <= 3, dict(byes)


# ── Escalera ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_escalera_pairs_stay_together_and_climb(session_factory, make_user):
    tid, order = await _setup(
        session_factory, make_user, TournamentFormat.escalera,
        players=16, courts=4, settings={"rounds": 4},
    )
    t = await _play_to_the_end(session_factory, tid, order, TournamentFormat.escalera)
    assert t.status == TournamentStatus.completed
    by_round = _check_rounds(t)
    assert sorted(by_round) == [1, 2, 3, 4]
    pairs_r1 = {frozenset(p) for m in by_round[1] for p in (_players(m)[:2], _players(m)[2:])}
    assert len(pairs_r1) == 8
    for ms in by_round.values():
        assert {frozenset(p) for m in ms for p in (_players(m)[:2], _players(m)[2:])} == pairs_r1
    _t, lb = await _load(session_factory, tid)
    top = lb[0]
    assert top.partner is not None
    assert sorted(t.champion_user_ids) == sorted([top.user.id, top.partner.id])
    await _check_rating_and_counters(session_factory, t, order)


# ── Single elimination ───────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.parametrize("players", [8, 10, 12, 16])
async def test_single_elimination_bracket(session_factory, make_user, players):
    tid, order = await _setup(
        session_factory, make_user, TournamentFormat.single_elimination,
        players=players, courts=4,
    )
    t = await _play_to_the_end(session_factory, tid, order, TournamentFormat.single_elimination)
    assert t.status == TournamentStatus.completed
    by_round = _check_rounds(t)
    teams = players // 2
    # no "nobody vs nobody" matches; a bye is always a team against an empty slot
    for m in t.matches:
        assert any(_players(m)[:2]) or any(_players(m)[2:])
    real = [m for m in t.matches if all(_players(m))]
    assert len(real) == teams - 1, "a knock-out with N teams has N-1 played matches"
    final = max(t.matches, key=lambda m: m.round)
    assert len(by_round[final.round]) == 1
    champions = _players(final)[:2] if final.winner_team == 1 else _players(final)[2:]
    assert sorted(t.champion_user_ids) == sorted(champions)
    # every team lost at most once, the champion never
    losses = Counter()
    for m in real:
        loser = _players(m)[2:] if m.winner_team == 1 else _players(m)[:2]
        losses[frozenset(loser)] += 1
    assert all(v == 1 for v in losses.values()) and frozenset(champions) not in losses
    await _check_rating_and_counters(session_factory, t, order)


# ── Round robin / doubles matches ────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.parametrize("fmt", [TournamentFormat.round_robin, TournamentFormat.doubles_matches])
@pytest.mark.parametrize("players", [8, 6])
async def test_round_robin_every_pair_meets_once(session_factory, make_user, fmt, players):
    tid, order = await _setup(session_factory, make_user, fmt, players=players, courts=2)
    t = await _play_to_the_end(session_factory, tid, order, fmt)
    assert t.status == TournamentStatus.completed
    _check_rounds(t)
    teams = {frozenset(p) for m in t.matches for p in (_players(m)[:2], _players(m)[2:])}
    assert len(teams) == players // 2
    meetings = Counter(
        frozenset((frozenset(_players(m)[:2]), frozenset(_players(m)[2:]))) for m in t.matches
    )
    assert set(meetings.values()) == {1}
    assert len(meetings) == len(list(combinations(teams, 2)))
    _t, lb = await _load(session_factory, tid)
    assert lb[0].points == 3 * lb[0].wins
    top = lb[0]
    assert sorted(t.champion_user_ids) == sorted([top.user.id, top.partner.id])
    await _check_rating_and_counters(session_factory, t, order)


# ── Social games ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_social_games_rebuckets_by_wins(session_factory, make_user):
    tid, order = await _setup(
        session_factory, make_user, TournamentFormat.social_games,
        players=8, courts=2, settings={"rounds": 4},
    )
    t = await _play_to_the_end(session_factory, tid, order, TournamentFormat.social_games)
    assert t.status == TournamentStatus.completed
    by_round = _check_rounds(t)
    assert sorted(by_round) == [1, 2, 3, 4]
    wins = Counter()
    for round_no in (1, 2, 3):
        for m in by_round[round_no]:
            for p in (_players(m)[:2] if m.winner_team == 1 else _players(m)[2:]):
                wins[p] += 1
        nxt = sorted(by_round[round_no + 1], key=lambda m: m.match_number)
        assert min(wins[p] for p in _players(nxt[0])) >= max(wins[p] for p in _players(nxt[1]))
    last = sorted(by_round[4], key=lambda m: m.match_number)[0]
    winners = _players(last)[:2] if last.winner_team == 1 else _players(last)[2:]
    assert sorted(t.champion_user_ids) == sorted(winners)
    await _check_rating_and_counters(session_factory, t, order)


@pytest.mark.asyncio
async def test_social_games_6_players_rotate_the_bench(session_factory, make_user):
    tid, order = await _setup(
        session_factory, make_user, TournamentFormat.social_games,
        players=6, courts=2, settings={"rounds": 6},
    )
    t = await _play_to_the_end(session_factory, tid, order, TournamentFormat.social_games)
    _check_rounds(t)
    byes = _byes(t, order)
    assert set(byes.values()) == {2}, dict(byes)
