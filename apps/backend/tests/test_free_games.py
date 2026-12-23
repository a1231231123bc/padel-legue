"""Free games: only admins give them, one covers a whole entry fee, the books stay right."""

import asyncio
from datetime import date, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.dependencies import get_current_user
from app.domains.accounting.auth import accounting_user
from app.domains.accounting.service import load_tournament
from app.main import app
from app.models.outbox import Outbox
from app.models.tournament import Tournament, TournamentParticipant, TournamentStatus
from app.services.game_reminder import _remind

from .test_accounting import A, _fee, api, world  # noqa: F811, F401 — fixtures

DAY = date.today() + timedelta(days=10)


@pytest.fixture(autouse=True)
def no_telegram(monkeypatch):
    async def _none(*_a, **_k):
        return None

    monkeypatch.setattr("app.domains.payments.routers.payments.edit_tournament_pay_dm_to_paid", _none)


@pytest.fixture
async def upcoming(db, world):  # noqa: F811
    world.t.status = TournamentStatus.registration
    world.t.date = DAY.isoformat()
    await db.commit()
    return world


async def _give(api, player, games=4, until=DAY, request_id=None):  # noqa: F811
    return await api.post(f"{A}/free-games/{player.id}", json={
        "games": games, "valid_until": until and until.isoformat(),
        "request_id": request_id or str(uuid4()),
    })


async def _use(api, t, player):  # noqa: F811
    app.dependency_overrides[get_current_user] = lambda: player
    return await api.post("/payments/free-game", json={"tournament_id": t.id})


async def _left(api, player):  # noqa: F811
    app.dependency_overrides[get_current_user] = lambda: player
    return sum(g["left"] for g in (await api.get("/payments/free-games")).json()["grants"])


async def test_player_covers_the_fee(api, db, upcoming):  # noqa: F811
    p = upcoming.players[0]
    assert (await _use(api, upcoming.t, p)).status_code == 409  # nothing given yet
    key = str(uuid4())
    for _ in range(2):  # a double tap gives them once
        assert (await _give(api, p, request_id=key)).status_code == 200
    messages = (await db.scalars(select(Outbox))).all()
    assert len(messages) == 1 and ": 4." in messages[0].payload["text"]

    done = await asyncio.gather(*(_use(api, upcoming.t, p) for _ in range(4)))
    assert sorted(r.status_code for r in done) == [200, 409, 409, 409]
    assert await _left(api, p) == 3
    d = (await api.get(upcoming.url)).json()
    row = next(r for r in d["roster"] if r["id"] == p.id)
    assert (row["due"], row["fees"][0]["free_game"], row["free_games"]) == (0, True, 3)
    assert (d["fees_received"], d["cash"]) == (0, 0)
    detail = (await api.get(f"/tournaments/{upcoming.t.id}")).json()
    assert [x["paid"] for x in detail["participants"] if x["user"]["id"] == p.id] == [True]
    assert (await _fee(api, upcoming, 0)).status_code == 409  # not in cash too
    assert "бесплатная игра" in (await api.get(f"{A}/export.csv")).text


async def test_books_of_a_played_game_agree(api, world):  # noqa: F811
    """Three pay 250, one plays for free: no debt, no income for the fourth."""
    p = world.players[0]
    await _give(api, p)
    url = f"{world.url}/fees/{p.id}/free-game"
    fee = (await api.post(url)).json()
    assert (await api.post(url)).status_code == 409
    for i in (1, 2, 3):
        await _fee(api, world, i)
    d = (await api.get(world.url)).json()
    assert (d["income"], d["debt"], d["cash"], d["settled"]) == (75_000, 0, 75_000, True)
    # Undone by an admin, the free game is back and the player owes again.
    assert (await api.delete(f"{A}/entries/{fee['id']}")).status_code == 200
    assert (await api.get(world.url)).json()["debt"] == 25_000
    assert await _left(api, p) == 4


async def test_leaving_in_time_returns_it_and_too_late_does_not(api, db, upcoming):  # noqa: F811
    p, late = upcoming.players[:2]
    await _give(api, p, 1)
    await _give(api, late, 1)
    assert (await _use(api, upcoming.t, p)).status_code == 200
    assert (await api.post(f"/tournaments/{upcoming.t.id}/leave")).status_code == 200
    assert await _left(api, p) == 1
    assert (await _use(api, upcoming.t, p)).status_code == 409  # no place any more

    assert (await _use(api, upcoming.t, late)).status_code == 200
    upcoming.t.format_settings = {"participation_price_aed": 250, "refund_deadline_hours": 10**5}
    await db.commit()
    assert (await api.post(f"/tournaments/{upcoming.t.id}/leave")).status_code == 200
    assert await _left(api, late) == 0
    row = next(r for r in (await api.get(upcoming.url)).json()["roster"] if r["id"] == late.id)
    assert row["due"] == 0


@pytest.mark.parametrize("how", ["kick", "cancel", "delete"])
async def test_organizer_returns_it(api, upcoming, how):  # noqa: F811
    p = upcoming.players[0]
    await _give(api, p, 1)
    assert (await _use(api, upcoming.t, p)).status_code == 200
    app.dependency_overrides[get_current_user] = lambda: upcoming.maria
    url = f"/tournaments/{upcoming.t.id}"
    if how == "kick":
        r = await api.post(f"{url}/participants/{p.id}/kick")
    elif how == "cancel":
        r = await api.post(f"{url}/cancel")
    else:
        r = await api.delete(url)
    assert r.status_code in (200, 204), r.text
    assert await _left(api, p) == 1


async def test_term_is_the_day_of_the_game(api, upcoming):  # noqa: F811
    p = upcoming.players[0]
    await _give(api, p, until=DAY - timedelta(days=1))
    assert (await _use(api, upcoming.t, p)).status_code == 409
    await _give(api, p, 1, until=DAY)
    assert (await _use(api, upcoming.t, p)).status_code == 200
    assert (await _give(api, p, until=date.today() - timedelta(days=2))).status_code == 400


async def test_last_one_is_not_used_for_two_games(api, db, upcoming):  # noqa: F811
    p = upcoming.players[0]
    second = Tournament(
        title="Второй", organizer_id=upcoming.maria.id, format=upcoming.t.format,
        status=TournamentStatus.registration, date=DAY.isoformat(), start_time="18:00:00",
        format_settings={"participation_price_aed": 100}, max_participants=4,
    )
    db.add(second)
    await db.flush()
    db.add(TournamentParticipant(tournament_id=second.id, user_id=p.id, status="confirmed"))
    await db.commit()
    await _give(api, p, 1, until=None)
    done = await asyncio.gather(_use(api, upcoming.t, p), _use(api, second, p))
    assert sorted(r.status_code for r in done) == [200, 409]


async def test_part_paid_fee_is_not_covered(api, upcoming):  # noqa: F811
    await _give(api, upcoming.players[0])
    await _fee(api, upcoming, 0, amount=10_000)
    assert (await _use(api, upcoming.t, upcoming.players[0])).status_code == 409


async def test_taken_back(api, upcoming):  # noqa: F811
    p = upcoming.players[0]
    await _give(api, p)
    await _use(api, upcoming.t, p)
    grant = (await api.get(f"{A}/free-games/{p.id}")).json()[0]
    assert (grant["used"], grant["left"]) == (1, 3)
    url = f"{A}/free-games/grants/{grant['id']}"
    assert (await api.delete(url)).status_code == 200
    assert (await api.delete(url)).status_code == 404
    assert await _left(api, p) == 0
    grant = (await api.get(f"{A}/free-games/{p.id}")).json()[0]
    assert (grant["used"], grant["left"], grant["revoked"]) == (1, 0, True)


async def test_only_admins_give_them(api, db, upcoming, make_user):  # noqa: F811
    p = upcoming.players[0]
    organizer = await make_user(first_name="Орг", role="organizer")
    await db.commit()
    app.dependency_overrides.pop(accounting_user)
    body = {"games": 4, "request_id": str(uuid4())}
    answers = [(await api.post(f"{A}/free-games/{p.id}", json=body)).status_code]
    for user in (p, organizer, upcoming.maria):
        headers = {"X-Init-Data": f"dev:{user.telegram_id}"}
        r = await api.post(f"{A}/free-games/{p.id}", json=body, headers=headers)
        answers.append(r.status_code)
    assert answers == [401, 403, 403, 200]


async def test_reminder_mentions_the_free_game(api, db, upcoming):  # noqa: F811
    await _give(api, upcoming.players[0])
    t = await load_tournament(db, upcoming.t.id)
    await _remind(db, t)
    texts = [m.payload["text"] for m in await db.scalars(select(Outbox).order_by(Outbox.id))][1:]
    assert ["бесплатная игра" in text for text in texts] == [True, False, False, False]
