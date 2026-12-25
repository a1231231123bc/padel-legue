"""Accounting: fees, expenses, cash, web login."""

from datetime import date, timedelta

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.config import settings
from app.database import get_db
from app.domains.accounting.auth import accounting_user
from app.main import app
from app.models.outbox import Outbox
from app.models.tournament import (
    Tournament,
    TournamentFormat,
    TournamentParticipant,
    TournamentStatus,
)

A = "/accounting"


@pytest_asyncio.fixture
async def api(session_factory):
    async def _db():
        async with session_factory() as s:
            try:
                yield s
                await s.commit()
            except Exception:
                await s.rollback()
                raise

    transport = ASGITransport(app=app)
    app.dependency_overrides[get_db] = _db
    # https: the session cookie is Secure
    async with AsyncClient(transport=transport, base_url="https://t/api/v1") as c:
        yield c
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def world(db, make_user, api):
    """An admin and a finished 4-player tournament at 250 AED."""
    maria = await make_user(first_name="Мария", role="admin")
    players = [await make_user(first_name=f"P{i}") for i in range(4)]
    t = Tournament(
        title="Кубок", organizer_id=maria.id, format=TournamentFormat.americano,
        status=TournamentStatus.completed, date=str(date.today() - timedelta(days=2)),
        start_time="18:00:00", format_settings={"participation_price_aed": 250},
        max_participants=4,
    )
    db.add(t)
    await db.flush()
    for p in players:
        db.add(TournamentParticipant(tournament_id=t.id, user_id=p.id, status="confirmed"))
    await db.commit()
    app.dependency_overrides[accounting_user] = lambda: maria

    class W:
        pass

    w = W()
    w.maria, w.players, w.t = maria, players, t
    w.url = f"{A}/tournaments/{t.id}"
    return w


async def _fee(api, w, i, **body):
    return await api.put(f"{w.url}/fees/{w.players[i].id}", json=body)


async def _expense(api, w, amount, **extra):
    return await api.post(f"{A}/entries", json={
        "kind": "expense", "tournament_id": w.t.id, "category": "courts", "title": "Корты",
        "amount": amount, **extra,
    })


async def test_fees_debts_and_profit(api, world):
    d = (await api.get(world.url)).json()
    assert (d["income"], d["debt"], d["debtors"], d["cash"]) == (100_000, 100_000, 4, 0)
    assert (await _fee(api, world, 0)).status_code == 200
    assert (await _fee(api, world, 0)).status_code == 409  # double tap
    await _fee(api, world, 1, amount=0)  # waived
    await _expense(api, world, 40_000)
    d = (await api.get(world.url)).json()
    assert (d["income"], d["debt"], d["expenses"], d["profit"]) == (75_000, 50_000, 40_000, 35_000)
    o = (await api.get(f"{A}/overview")).json()
    assert (o["profit"], o["cash"], o["by_category"]) == (35_000, -15_000, {"courts": 40_000})


async def test_fee_can_be_undone_and_marked_again(api, world):
    fee = (await _fee(api, world, 0)).json()
    assert (await api.delete(f"{A}/entries/{fee['id']}")).status_code == 200
    assert (await api.delete(f"{A}/entries/{fee['id']}")).status_code == 404
    assert (await _fee(api, world, 0)).status_code == 200


async def test_paid_player_who_left_keeps_the_fee(api, world, db):
    await _fee(api, world, 0)
    p = await db.scalar(select(TournamentParticipant).where(
        TournamentParticipant.user_id == world.players[0].id))
    await db.delete(p)
    await db.commit()
    d = (await api.get(world.url)).json()
    assert d["fees_received"] == 25_000 and d["debtors"] == 3
    assert [r["name"] for r in d["roster"] if r.get("left")] == ["P0"]


async def test_close_needs_everything_paid(api, world):
    for i in range(3):
        await _fee(api, world, i)
    await _expense(api, world, 40_000)
    later = (await _expense(api, world, 10_000, is_paid=False)).json()
    d = (await api.get(world.url)).json()
    assert (d["cash"], d["unpaid"], d["expenses"]) == (35_000, 10_000, 50_000)
    assert (await api.post(f"{world.url}/close")).status_code == 409
    await _fee(api, world, 3)
    pay = f"{A}/entries/{later['id']}/pay"
    assert (await api.post(pay)).status_code == 200
    assert (await api.post(pay)).status_code == 409
    d = (await api.get(world.url)).json()
    assert d["cash"] == d["profit"] == 50_000

    assert (await api.post(f"{world.url}/close")).status_code == 200
    assert (await _expense(api, world, 100)).status_code == 409
    assert (await api.delete(f"{A}/entries/{later['id']}")).status_code == 409
    assert (await api.post(f"{world.url}/reopen")).status_code == 200
    assert (await _expense(api, world, 100)).status_code == 201


async def test_common_cash_box(api, world):
    await _fee(api, world, 0)
    await _expense(api, world, 5_000, is_paid=False)
    general = {"kind": "income", "title": "Спонсор", "amount": 70_000}
    assert (await api.post(f"{A}/entries", json=general)).status_code == 201
    general = {"kind": "expense", "title": "Мячи на сезон", "amount": 20_000, "category": "balls"}
    assert (await api.post(f"{A}/entries", json=general)).status_code == 201
    cash = (await api.get(f"{A}/cash")).json()
    assert (cash["total"], cash["to_receive"], cash["to_pay"]) == (75_000, 75_000, 5_000)
    assert [m["balance"] for m in cash["moves"]] == [75_000, 95_000, 25_000]
    assert cash["moves"][0]["author"] == "Мария"
    assert [p["amount"] for p in cash["pending"]] == [5_000]
    assert (await api.post(f"{A}/entries", json={**general, "title": " "})).status_code == 422
    assert (await api.post(f"{A}/entries", json={**general, "amount": 0})).status_code == 422


async def test_edit_entry(api, world):
    e = (await _expense(api, world, 100)).json()
    body = {"kind": "expense", "title": "Лёд", "amount": 700, "category": "food"}
    r = await api.put(f"{A}/entries/{e['id']}", json=body)
    assert (r.json()["amount"], r.json()["tournament_id"]) == (700, None)
    assert (await api.get(world.url)).json()["expenses"] == 0
    fee = (await _fee(api, world, 0)).json()
    assert (await api.put(f"{A}/entries/{fee['id']}", json=body)).status_code == 409


async def test_upcoming_tournament_has_no_debts(api, world, db):
    world.t.status = TournamentStatus.registration
    world.t.date = str(date.today() + timedelta(days=9))
    db.add(world.t)
    await db.commit()
    d = (await api.get(world.url)).json()
    assert (d["debt"], d["started"]) == (0, False)
    plan = {"price": 25_000, "players": 4, "courts": 1, "hours": 2, "court_rate": 20_000}
    assert (await api.put(f"{world.url}/plan", json=plan)).status_code == 200
    assert (await api.get(world.url)).json()["plan"]["court_rate"] == 20_000


async def test_reminder_goes_to_debtors_once(api, world, db):
    await _fee(api, world, 0)
    world.players[1].telegram_id = -5  # a test bot
    db.add(world.players[1])
    await db.commit()
    assert (await api.post(f"{world.url}/remind")).json() == {"sent": 2, "unreachable": 1}
    assert (await api.post(f"{world.url}/remind")).status_code == 409
    assert len((await db.scalars(select(Outbox))).all()) == 2


async def test_export(api, world):
    await _expense(api, world, 12_345, title="=1+1")
    r = await api.get(f"{A}/export.csv")
    assert "123,45" in r.text and "'=1+1" in r.text and r.text.startswith("\ufeff")


# ── Login ────────────────────────────────────────────────────────────────────


async def _start(api):
    r = (await api.post(f"{A}/auth/start")).json()
    return r["url"].split("login_")[1], r["code"]


async def _answer(api, token, code, telegram_id):
    return await api.post(
        "/internal/web-login/answer",
        json={"token": token, "code": code, "telegram_id": telegram_id, "first_name": "Ann"},
        headers={"X-Bot-Secret": settings.bot_secret},
    )


async def test_login_through_the_bot(api, make_user):
    admin = await make_user(role="admin", first_name="Мария")
    assert (await api.get(f"{A}/me")).status_code == 401
    token, code = await _start(api)
    assert (await api.get(f"{A}/me")).status_code == 401  # not confirmed yet
    r = await api.post("/internal/web-login/options", json={"token": token},
                       headers={"X-Bot-Secret": settings.bot_secret})
    assert code in r.json()["options"] and len(r.json()["options"]) == 3
    assert (await _answer(api, token, code, admin.telegram_id)).json() == {"status": "approved"}
    assert (await api.get(f"{A}/auth/status")).json() == {"status": "approved"}
    assert (await api.get(f"{A}/me")).json()["name"] == "Мария"
    assert (await _answer(api, token, code, admin.telegram_id)).status_code == 404  # used
    await api.post(f"{A}/auth/logout")
    assert (await api.get(f"{A}/me")).status_code == 401


async def test_login_wrong_number_or_not_admin(api, make_user):
    admin, player = await make_user(role="admin"), await make_user()
    token, code = await _start(api)
    wrong = "10" if code != "10" else "11"
    assert (await _answer(api, token, wrong, admin.telegram_id)).json() == {"status": "denied"}
    assert (await _answer(api, token, code, admin.telegram_id)).status_code == 404
    token, code = await _start(api)
    assert (await _answer(api, token, code, player.telegram_id)).json() == {"status": "forbidden"}
    assert (await api.get(f"{A}/me")).status_code == 401


async def test_admin_loses_access_with_the_role(api, make_user, db):
    admin = await make_user(role="admin")
    token, code = await _start(api)
    await _answer(api, token, code, admin.telegram_id)
    assert (await api.get(f"{A}/me")).status_code == 200
    admin.role = "user"
    db.add(admin)
    await db.commit()
    assert (await api.get(f"{A}/me")).status_code == 403


async def test_bot_endpoints_need_the_secret(api):
    token, code = await _start(api)
    r = await api.post("/internal/web-login/answer",
                       json={"token": token, "code": code, "telegram_id": 1})
    assert r.status_code == 401


# ── Creating games ───────────────────────────────────────────────────────────


def _games(*days, **extra):
    return {
        "title": " Игра недели ", "dates": [str(date.today() + timedelta(days=d)) for d in days],
        "start_time": "19:00", "venue_name": "Padel Club", "courts_count": 3, "price_aed": 120,
        **extra,
    }


async def test_create_a_series_of_games(api, world, db):
    r = await api.post(f"{A}/games", json=_games(*range(2, 12), mixed_pairs=True))
    assert r.status_code == 201 and len(r.json()["ids"]) == 10
    games = (await db.scalars(select(Tournament).where(Tournament.id.in_(r.json()["ids"])))).all()
    assert {g.status for g in games} == {TournamentStatus.draft}
    g = games[0]
    assert (g.title, g.max_participants, g.organizer_id) == ("Игра недели", 12, world.maria.id)
    assert g.format_settings["participation_price_aed"] == 120 and g.format_settings["rounds"]
    rows = (await api.get(f"{A}/overview")).json()["tournaments"]
    assert [t["status"] for t in rows].count("draft") == 10
    last = (await api.get(f"{A}/games/last")).json()
    assert (last["venue_name"], last["price_aed"], last["mixed_pairs"]) == ("Padel Club", 120, True)


async def test_create_open_game_and_drafts(api, world, db):
    [opened] = (await api.post(f"{A}/games", json=_games(3, open_registration=True))).json()["ids"]
    d = (await api.get(f"{A}/tournaments/{opened}")).json()
    assert d["status"] == "registration" and "tournament_" in d["link"]
    assert (await api.delete(f"{A}/games/{opened}")).status_code == 409

    ids = (await api.post(f"{A}/games", json=_games(4, 5, 5))).json()["ids"]
    assert len(ids) == 2  # the same day twice is one game
    assert (await api.post(f"{A}/games/{ids[0]}/open")).status_code == 200
    assert (await api.post(f"{A}/games/{ids[0]}/open")).status_code == 409
    e = (await _expense(api, world, 100, tournament_id=ids[1])).json()
    assert (await api.delete(f"{A}/games/{ids[1]}")).status_code == 409
    await api.delete(f"{A}/entries/{e['id']}")
    assert (await api.delete(f"{A}/games/{ids[1]}")).status_code == 200
    assert (await api.get(f"{A}/tournaments/{ids[1]}")).status_code == 404


async def test_create_games_validation(api, world):
    for bad, code in [
        (_games(-1), 400), (_games(500), 400), (_games(1, price_aed=0), 422),
        (_games(1, min_level="C", max_level="D"), 400), (_games(1, title="  "), 422),
        (_games(1, start_time="25:00"), 422), (_games(*range(1, 33)), 422),
    ]:
        assert (await api.post(f"{A}/games", json=bad)).status_code == code, bad
    assert len((await api.get(f"{A}/tournaments")).json()) == 1


async def test_overview_counts_only_the_chosen_week(api, world):
    """Games by their day, money without a game by its own; both ends are included."""
    game_day = date.fromisoformat(world.t.date)
    await _expense(api, world, 40_000)
    for shift, amount in ((-1, 100), (0, 1_000), (6, 2_000), (7, 10_000)):
        r = await api.post(f"{A}/entries", json={
            "kind": "expense", "tournament_id": None, "category": "other", "title": "Разное",
            "amount": amount, "occurred_on": str(game_day + timedelta(days=shift)),
        })
        assert r.status_code < 300, r.text

    async def week(start):
        return (await api.get(f"{A}/overview", params={
            "from": str(start), "to": str(start + timedelta(days=6))})).json()

    o = await week(game_day)
    assert (o["income"], o["expenses"], o["general_expenses"]) == (100_000, 43_000, 3_000)
    assert [t["id"] for t in o["tournaments"]] == [world.t.id]
    o = await week(game_day - timedelta(days=6))  # the game is on the last day
    assert (o["income"], o["expenses"]) == (100_000, 41_100)
    o = await week(game_day - timedelta(days=7))
    assert (o["income"], o["expenses"], o["tournaments"]) == (0, 100, [])
    o = await week(game_day + timedelta(days=1))
    assert (o["income"], o["expenses"], o["tournaments"]) == (0, 12_000, [])
    assert o["cash"] == -53_100  # the cash box is always as of now
